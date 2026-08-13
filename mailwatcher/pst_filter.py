"""PST triage / culling for forensic investigations.

Given a set of inputs (folders, .zip archives and/or individual PST files):

1. Enumerate every PST/OST (extracting the ones inside zips to a work area).
2. Produce an **inventory** (path, size, message count, date range, status) so
   the investigator can gauge the volume before filtering.
3. Optionally **filter at the PST-file level**: a PST is *responsive* (kept in
   the FILTERED set) if AT LEAST ONE of its messages meets the criteria. A PST
   goes to UNFILTERED only if every message was read and none matched. If a PST
   cannot be read, or matching cannot be fully verified (parse errors, or a
   date criterion on messages with unknown dates), it goes to REVIEW rather
   than being silently excluded.

Both the filtered and unfiltered sets — plus REVIEW — are preserved, because a
forensic process must retain the complete population, not just the hits.
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import os
import shutil
import threading
import time
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import pst_engine

_CHUNK = 1 << 20
MAX_EXTRACT_BYTES = 12 * 1024 ** 3


@dataclass
class PstItem:
    open_path: str                 # the actual file libpff opens
    origin: str                    # where it came from (folder path or zip::member)
    filename: str
    size: int
    from_zip: bool = False
    # inventory results, filled later
    message_count: Optional[int] = None
    date_min: Optional[str] = None
    date_max: Optional[str] = None
    readable: Optional[bool] = None
    error: Optional[str] = None


def _iter_pst_in_dir(folder: str):
    for root, _dirs, files in os.walk(folder):
        for f in files:
            if f.lower().endswith((".pst", ".ost")):
                yield os.path.join(root, f)


def _extract_zip_psts(zip_path: str, workdir: str) -> List[PstItem]:
    out: List[PstItem] = []
    if not zipfile.is_zipfile(zip_path):
        return out
    target = os.path.join(workdir, hashlib.sha1(zip_path.encode("utf-8", "replace")).hexdigest()[:12])
    os.makedirs(target, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for m in zf.infolist():
                if m.is_dir() or not m.filename.lower().endswith((".pst", ".ost")):
                    continue
                base = os.path.basename(m.filename.replace("\\", "/")) or "archive.pst"
                dest = os.path.join(target, base)
                stem, ext = os.path.splitext(dest)
                i = 1
                while os.path.exists(dest):
                    dest = f"{stem}_{i}{ext}"; i += 1
                try:
                    if m.file_size > MAX_EXTRACT_BYTES:
                        continue
                    with zf.open(m) as src, open(dest, "wb") as fh:
                        while True:
                            chunk = src.read(_CHUNK)
                            if not chunk:
                                break
                            fh.write(chunk)
                except Exception:
                    continue
                out.append(PstItem(open_path=dest, origin=f"{zip_path}::{m.filename}",
                                   filename=base, size=m.file_size, from_zip=True))
    except zipfile.BadZipFile:
        pass
    return out


def enumerate_psts(inputs: List[str], workdir: str) -> List[PstItem]:
    os.makedirs(workdir, exist_ok=True)
    items: List[PstItem] = []
    seen = set()
    for raw in inputs:
        p = (raw or "").strip().strip('"')
        if not p:
            continue
        if os.path.isdir(p):
            for fp in _iter_pst_in_dir(p):
                if fp.lower() in seen:
                    continue
                seen.add(fp.lower())
                items.append(PstItem(open_path=fp, origin=fp, filename=os.path.basename(fp),
                                     size=_safe_size(fp)))
        elif p.lower().endswith(".zip"):
            for it in _extract_zip_psts(p, workdir):
                items.append(it)
        elif p.lower().endswith((".pst", ".ost")) and os.path.isfile(p):
            if p.lower() in seen:
                continue
            seen.add(p.lower())
            items.append(PstItem(open_path=p, origin=p, filename=os.path.basename(p), size=_safe_size(p)))
    return items


def _safe_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def inventory_item(item: PstItem) -> PstItem:
    """Open a PST and record message count + date span (best effort)."""
    try:
        with pst_engine.PstFile(item.open_path) as pst:
            count = 0
            dmin = dmax = None
            for fctx in pst.walk_folders():
                for _idx, message in fctx.messages():
                    count += 1
                    d = (pst_engine._iso(pst_engine._safe(message.get_delivery_time))
                         or pst_engine._iso(pst_engine._safe(message.get_client_submit_time)))
                    if d:
                        if dmin is None or d < dmin:
                            dmin = d
                        if dmax is None or d > dmax:
                            dmax = d
            item.message_count = count
            item.date_min = dmin
            item.date_max = dmax
            item.readable = True
    except Exception as exc:
        item.readable = False
        item.error = str(exc)
    return item


# --- criteria matching -----------------------------------------------------
def _parse_date(s: Optional[str]):
    if not s:
        return None
    try:
        return _dt.datetime.fromisoformat(s).date()
    except Exception:
        try:
            return _dt.date.fromisoformat(s[:10])
        except Exception:
            return None


def _msg_matches(pm, crit) -> Optional[bool]:
    """Return True/False, or None when the date criterion is indeterminate."""
    # Non-date criteria are definite: any failure -> not a match.
    if crit.get("sender"):
        s = crit["sender"].lower()
        hay = " ".join(filter(None, [pm.sender_name, pm.sender_smtp, pm.sender_email])).lower()
        if s not in hay:
            return False
    if crit.get("recipient"):
        s = crit["recipient"].lower()
        hay = " ".join(filter(None, [(r.name or "") + " " + (r.email or "") for r in pm.recipients])).lower()
        hay += " " + " ".join(filter(None, [pm.display_to, pm.display_cc, pm.display_bcc])).lower()
        if s not in hay:
            return False
    if crit.get("keyword"):
        s = crit["keyword"].lower()
        hay = ((pm.subject or "") + " " + (pm.body_plain or "")).lower()
        if s not in hay:
            return False
    if crit.get("message_class"):
        if crit["message_class"].lower() not in (pm.message_class or "").lower():
            return False
    if crit.get("has_attachments"):
        if not pm.has_attachments:
            return False
    # Date criterion last: may be indeterminate.
    df, dt_ = crit.get("date_from"), crit.get("date_to")
    if df or dt_:
        d = _parse_date(pm.delivery_time) or _parse_date(pm.submit_time) or _parse_date(pm.creation_time)
        if d is None:
            return None  # cannot verify -> indeterminate
        if df and d < _parse_date(df):
            return False
        if dt_ and d > _parse_date(dt_):
            return False
    return True


def classify(item: PstItem, crit) -> Dict:
    """Classify a PST as FILTERED / UNFILTERED / REVIEW against the criteria."""
    result = {"category": "REVIEW", "reason": "", "matched": 0, "scanned": 0}
    try:
        with pst_engine.PstFile(item.open_path) as pst:
            codepage = pst.codepage()
            matched = False
            indeterminate = False
            errored = False
            scanned = 0
            for fctx in pst.walk_folders():
                for _idx, message in fctx.messages():
                    scanned += 1
                    try:
                        pm = pst_engine.parse_message(message, codepage)
                    except Exception:
                        errored = True
                        continue
                    verdict = _msg_matches(pm, crit)
                    if verdict is True:
                        matched = True
                        break
                    if verdict is None:
                        indeterminate = True
                if matched:
                    break
            result["scanned"] = scanned
            if matched:
                result["category"] = "FILTERED"
                result["reason"] = "at least one message meets the criteria"
            elif indeterminate or errored:
                result["category"] = "REVIEW"
                result["reason"] = ("some messages had unverifiable dates" if indeterminate
                                    else "some messages could not be parsed")
            else:
                result["category"] = "UNFILTERED"
                result["reason"] = "no message meets the criteria"
    except Exception as exc:
        result["category"] = "REVIEW"
        result["reason"] = f"PST could not be opened: {exc}"
    return result


# --- job manager -----------------------------------------------------------
class TriageManager:
    def __init__(self, workroot: str):
        self.workroot = workroot
        os.makedirs(workroot, exist_ok=True)
        self._jobs: Dict[str, dict] = {}
        self._items: Dict[str, List[PstItem]] = {}
        self._lock = threading.Lock()

    def _set(self, jid, **kw):
        with self._lock:
            self._jobs.setdefault(jid, {"job_id": jid})
            self._jobs[jid].update(kw)

    def status(self, jid) -> Optional[dict]:
        with self._lock:
            return dict(self._jobs[jid]) if jid in self._jobs else None

    def _new_id(self, tag):
        return tag + "-" + hashlib.sha1(f"{tag}{time.time()}".encode()).hexdigest()[:10]

    # -- inventory ---------------------------------------------------------
    def start_inventory(self, inputs: List[str]) -> str:
        jid = self._new_id("inv")
        self._set(jid, kind="inventory", state="queued", processed=0, total=0, rows=[], total_size=0)
        threading.Thread(target=self._inventory, args=(jid, inputs), daemon=True).start()
        return jid

    def _inventory(self, jid, inputs):
        try:
            self._set(jid, state="enumerating")
            workdir = os.path.join(self.workroot, jid)
            items = enumerate_psts(inputs, workdir)
            self._items[jid] = items
            self._set(jid, total=len(items), state="reading",
                      total_size=sum(i.size for i in items))
            for n, it in enumerate(items, 1):
                inventory_item(it)
                self._set(jid, processed=n, rows=[_row(i) for i in items],
                          total_size=sum(i.size for i in items))
            self._set(jid, state="done", rows=[_row(i) for i in items])
        except Exception as exc:
            self._set(jid, state="error", error=str(exc))

    def save_inventory_csv(self, jid, dest: str):
        items = self._items.get(jid, [])
        _write_inventory_csv(dest, items)

    # -- run ---------------------------------------------------------------
    def start_run(self, inv_jid: str, criteria: dict, out_dir: str, sets: List[str]) -> str:
        items = self._items.get(inv_jid)
        if items is None:
            raise ValueError("inventory not found; run inventory first")
        jid = self._new_id("run")
        self._set(jid, kind="run", state="queued", processed=0, total=len(items),
                  counts={"FILTERED": 0, "UNFILTERED": 0, "REVIEW": 0}, out_dir=out_dir)
        threading.Thread(target=self._run, args=(jid, items, criteria, out_dir, sets), daemon=True).start()
        return jid

    def _run(self, jid, items, criteria, out_dir, sets):
        try:
            self._set(jid, state="filtering")
            dirs = {c: os.path.join(out_dir, c.capitalize()) for c in ("FILTERED", "UNFILTERED", "REVIEW")}
            for c, d in dirs.items():
                if c in sets:
                    os.makedirs(d, exist_ok=True)
            counts = {"FILTERED": 0, "UNFILTERED": 0, "REVIEW": 0}
            manifest = []
            for n, it in enumerate(items, 1):
                res = classify(it, criteria)
                cat = res["category"]
                counts[cat] += 1
                copied_to = ""
                if cat in sets:
                    copied_to = _copy_unique(it.open_path, dirs[cat])
                manifest.append({
                    "category": cat, "filename": it.filename, "origin": it.origin,
                    "size": it.size, "message_count": it.message_count,
                    "matched_reason": res["reason"], "copied_to": copied_to,
                })
                self._set(jid, processed=n, counts=dict(counts))
            # Manifests: full inventory + per-category + a criteria/summary file.
            _write_inventory_csv(os.path.join(out_dir, "00_inventory.csv"), items)
            _write_manifest_csv(os.path.join(out_dir, "01_triage_manifest.csv"), manifest)
            _write_summary(os.path.join(out_dir, "02_summary.txt"), criteria, counts, sets, len(items))
            self._set(jid, state="done", counts=dict(counts), out_dir=out_dir)
        except Exception as exc:
            self._set(jid, state="error", error=str(exc))


def _row(it: PstItem) -> dict:
    return {
        "filename": it.filename, "origin": it.origin, "size": it.size,
        "message_count": it.message_count, "date_min": it.date_min,
        "date_max": it.date_max, "status": ("readable" if it.readable else
                                            ("unreadable" if it.readable is False else "pending")),
        "error": it.error or "",
    }


def _copy_unique(src: str, dest_dir: str) -> str:
    base = os.path.basename(src)
    dest = os.path.join(dest_dir, base)
    stem, ext = os.path.splitext(dest)
    i = 1
    while os.path.exists(dest):
        dest = f"{stem}_{i}{ext}"; i += 1
    shutil.copy2(src, dest)
    return dest


def _write_inventory_csv(dest: str, items: List[PstItem]):
    with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Filename", "Origin", "Size (bytes)", "Size (MB)", "Messages",
                    "Date from", "Date to", "Status", "Error"])
        for it in items:
            w.writerow([it.filename, it.origin, it.size, round(it.size / 1048576, 2),
                        it.message_count if it.message_count is not None else "",
                        it.date_min or "", it.date_max or "",
                        "readable" if it.readable else ("unreadable" if it.readable is False else "pending"),
                        it.error or ""])
        total = sum(i.size for i in items)
        w.writerow([])
        w.writerow(["TOTAL", f"{len(items)} PST(s)", total, round(total / 1048576, 2),
                    sum((i.message_count or 0) for i in items), "", "", "", ""])


def _write_manifest_csv(dest: str, rows: List[dict]):
    with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Category", "Filename", "Origin", "Size (bytes)", "Messages", "Reason", "Copied to"])
        for r in rows:
            w.writerow([r["category"], r["filename"], r["origin"], r["size"],
                        r["message_count"] if r["message_count"] is not None else "",
                        r["matched_reason"], r["copied_to"]])


def _write_summary(dest: str, criteria: dict, counts: dict, sets: List[str], total: int):
    lines = ["MailWatcher — PST triage summary",
             "Generated: " + time.strftime("%Y-%m-%d %H:%M:%S"),
             "", "Criteria:"]
    if not any(criteria.values()):
        lines.append("  (none specified)")
    for k, v in criteria.items():
        if v:
            lines.append(f"  {k}: {v}")
    lines += ["", f"Total PSTs evaluated: {total}",
              f"  FILTERED  (responsive, >=1 matching message): {counts['FILTERED']}",
              f"  UNFILTERED(no matching message):              {counts['UNFILTERED']}",
              f"  REVIEW    (unreadable / not verifiable):      {counts['REVIEW']}",
              "", "Sets copied to this folder: " + (", ".join(sets) if sets else "none"),
              "", "Note: both filtered and unfiltered populations are retained for the",
              "forensic record. REVIEW items were not filtered and require manual attention."]
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
