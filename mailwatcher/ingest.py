"""Ingest PST files -- and .zip archives containing PST files -- into the case.

Design goals:
* Never modify the user's original files. Zips are only *read*; the PSTs they
  contain are streamed out to the case's own extract folder, and libpff opens
  every PST read-only.
* Never crash under load. All work runs through a SINGLE background worker
  thread fed by a queue, so uploading dozens of zips can never spawn dozens of
  concurrent parsers fighting over memory and the database.
* Degrade gracefully: corrupt zips, password-protected members, oversized
  files and bad messages are skipped with a recorded note, not a crash.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import queue
import re
import threading
import time
import zipfile
from typing import Dict, List, Optional

from . import pst_engine
from .database import CaseDB

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")

# Safety limits (tunable) to keep memory bounded and avoid zip-bomb blow-ups.
MAX_EXTRACT_BYTES = 12 * 1024 ** 3      # skip a single PST larger than 12 GB
MAX_ATTACH_BYTES = 512 * 1024 ** 2      # keep metadata but don't buffer >512 MB
CHUNK = 1 << 20                          # 1 MiB streaming chunk


class IngestManager:
    """Serialized ingest pipeline with progress tracking for the UI."""

    def __init__(self, db: CaseDB, case_dir: str):
        self.db = db
        self.attachments_dir = os.path.join(case_dir, "attachments")
        self.extract_dir = os.path.join(case_dir, "extracted")
        os.makedirs(self.attachments_dir, exist_ok=True)
        os.makedirs(self.extract_dir, exist_ok=True)
        self._jobs: Dict[str, dict] = {}
        self._lock = threading.Lock()
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

    # -- job bookkeeping ---------------------------------------------------
    def _set(self, job_id: str, **kw):
        with self._lock:
            self._jobs.setdefault(job_id, {"job_id": job_id})
            self._jobs[job_id].update(kw)

    def status(self, job_id: str) -> Optional[dict]:
        with self._lock:
            return dict(self._jobs[job_id]) if job_id in self._jobs else None

    def all_status(self) -> List[dict]:
        with self._lock:
            # Newest first; keeps the status bar showing current activity.
            return [dict(v) for v in self._jobs.values()][::-1]

    def queue_depth(self) -> int:
        return self._queue.qsize()

    # -- submission --------------------------------------------------------
    def submit(self, path: str) -> str:
        """Queue a .pst/.ost or .zip file for processing. Returns a job id."""
        kind = "zip" if path.lower().endswith(".zip") else "pst"
        try:
            sig = f"{path}:{os.path.getsize(path)}:{os.path.getmtime(path)}"
        except OSError:
            sig = f"{path}:{time.time()}"
        job_id = hashlib.sha1(sig.encode("utf-8", "replace")).hexdigest()[:12]
        self._set(job_id, path=path, filename=os.path.basename(path), kind=kind,
                  state="queued", processed=0, total=0, error=None,
                  source_id=None, note=None)
        self._queue.put(job_id)
        return job_id

    # -- worker ------------------------------------------------------------
    def _worker_loop(self):
        while True:
            job_id = self._queue.get()
            try:
                job = self.status(job_id) or {}
                if job.get("kind") == "zip":
                    self._process_zip(job_id, job["path"])
                else:
                    self._ingest_pst(job_id, job["path"])
            except Exception as exc:  # never let the worker die
                self._set(job_id, state="error", error=str(exc))
            finally:
                self._queue.task_done()

    # -- zip handling ------------------------------------------------------
    def _process_zip(self, job_id: str, path: str):
        self._set(job_id, state="scanning")
        if not zipfile.is_zipfile(path):
            self._set(job_id, state="error", error="not a valid .zip archive")
            return
        target = os.path.join(self.extract_dir, _SAFE.sub("_", os.path.basename(path))[:60])
        os.makedirs(target, exist_ok=True)
        children: List[str] = []
        found = 0
        try:
            with zipfile.ZipFile(path) as zf:
                members = [m for m in zf.infolist()
                           if not m.is_dir() and m.filename.lower().endswith((".pst", ".ost"))]
                self._set(job_id, total=len(members), state="extracting")
                for m in members:
                    dest = self._safe_dest(target, m.filename)
                    try:
                        self._stream_member(zf, m, dest)
                    except Exception as exc:
                        self._set(job_id, note=f"skipped {os.path.basename(m.filename)}: {exc}")
                        continue
                    found += 1
                    self._set(job_id, processed=found)
                    children.append(self.submit(dest))  # queue each PST for ingest
        except zipfile.BadZipFile as exc:
            self._set(job_id, state="error", error=f"corrupt zip: {exc}")
            return
        if found == 0:
            self._set(job_id, state="done", note="no .pst/.ost found in archive")
        else:
            self._set(job_id, state="done", note=f"extracted {found} PST(s)", children=children)

    def _safe_dest(self, target: str, member_name: str) -> str:
        """Flatten the member name to a basename (defeats zip-slip) and keep it unique."""
        base = os.path.basename(member_name.replace("\\", "/")) or "archive.pst"
        base = _SAFE.sub("_", base)
        dest = os.path.join(target, base)
        stem, ext = os.path.splitext(dest)
        i = 1
        while os.path.exists(dest):
            dest = f"{stem}_{i}{ext}"
            i += 1
        return dest

    def _stream_member(self, zf: zipfile.ZipFile, member: zipfile.ZipInfo, dest: str):
        if member.file_size > MAX_EXTRACT_BYTES:
            raise ValueError("file exceeds size limit")
        written = 0
        with zf.open(member, "r") as src, open(dest, "wb") as out:
            while True:
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_EXTRACT_BYTES:
                    out.close()
                    os.remove(dest)
                    raise ValueError("file exceeds size limit")
                out.write(chunk)

    # -- PST ingest --------------------------------------------------------
    def _ingest_pst(self, job_id: str, path: str):
        self._set(job_id, state="hashing")
        sha = pst_engine.sha256_file(path)
        existing = self.db.source_by_hash(sha)
        if existing:
            self._set(job_id, state="done", source_id=existing["id"], duplicate=True,
                      processed=existing["message_count"], total=existing["message_count"],
                      note="already in case (skipped duplicate)")
            return

        self._set(job_id, state="opening")
        with pst_engine.PstFile(path) as pst:
            info = pst.info()
            codepage = info.get("ascii_codepage") or "cp1252"
            source_id = self.db.add_source(
                path=path, filename=os.path.basename(path), sha256=sha,
                size=info["size"], encryption=info["encryption"],
                store_name=info["store_name"], status="indexing",
            )
            self._set(job_id, source_id=source_id, state="counting")

            folders = list(pst.walk_folders())
            total_msgs = sum(f.message_count for f in folders)
            self._set(job_id, total=total_msgs, state="indexing")

            processed = 0
            for fctx in folders:
                folder_id = self.db.add_folder(
                    source_id=source_id, pff_identifier=fctx.pff_identifier,
                    parent_path=os.path.dirname(fctx.path), name=fctx.name,
                    path=fctx.path, indices=json.dumps(fctx.indices),
                    message_count=fctx.message_count,
                )
                for msg_index, message in fctx.messages():
                    try:
                        self._store_message(source_id, folder_id, fctx.indices, msg_index, message, codepage)
                    except Exception as exc:
                        self._set(job_id, note=f"msg {msg_index}: {exc}")
                    processed += 1
                    if processed % 50 == 0:
                        self.db.commit()
                        self._set(job_id, processed=processed)
            self.db.commit()
            self.db.update_source(source_id, message_count=processed, status="ready")
            self._set(job_id, processed=processed, state="done")

    def _store_message(self, source_id, folder_id, folder_indices, msg_index, message, codepage="cp1252"):
        pm = pst_engine.parse_message(message, codepage)
        sort_time = pm.delivery_time or pm.submit_time or pm.creation_time or ""

        att_rows = []
        for att in pm.attachments:
            stored_path, sha, text_content = None, None, None
            try:
                if 0 < att.size <= MAX_ATTACH_BYTES or att.size == 0:
                    data = pst_engine.read_attachment_bytes(message, att.index)
                    if data:
                        sha = hashlib.sha256(data).hexdigest()
                        safe_name = _SAFE.sub("_", (att.name or f"att_{att.index}"))[:80]
                        fname = f"{sha[:16]}_{safe_name}"
                        ext = att.extension or ""
                        if ext and not fname.lower().endswith(ext.lower()):
                            fname += ext
                        dest = os.path.join(self.attachments_dir, fname)
                        if not os.path.exists(dest):
                            with open(dest, "wb") as fh:
                                fh.write(data)
                        stored_path = dest
                        # Index searchable text from readable documents.
                        try:
                            from . import textextract
                            text_content = textextract.extract_text(dest, att.extension) or None
                        except Exception:
                            text_content = None
            except Exception:
                pass
            att_rows.append({
                "att_index": att.index, "name": att.name, "size": att.size,
                "mime": att.mime, "extension": att.extension, "sha256": sha,
                "stored_path": stored_path, "content_id": att.content_id,
                "text_content": text_content,
            })

        msg_row = {
            "source_id": source_id, "folder_id": folder_id,
            "folder_indices": json.dumps(folder_indices), "msg_index": msg_index,
            "pff_identifier": pm.pff_identifier, "subject": pm.subject,
            "sender_name": pm.sender_name, "sender_email": pm.sender_email,
            "sender_smtp": pm.sender_smtp, "display_to": pm.display_to,
            "display_cc": pm.display_cc, "display_bcc": pm.display_bcc,
            "submit_time": pm.submit_time, "delivery_time": pm.delivery_time,
            "sort_time": sort_time, "creation_time": pm.creation_time,
            "modification_time": pm.modification_time, "message_class": pm.message_class,
            "importance": pm.importance, "is_read": 1 if pm.is_read else 0,
            "has_attachments": 1 if pm.has_attachments else 0,
            "num_attachments": pm.num_attachments, "size": pm.size,
            "internet_message_id": pm.internet_message_id,
            "conversation_topic": pm.conversation_topic, "headers": pm.headers,
            "body_plain": pm.body_plain, "body_html": pm.body_html,
            "mapi_props": json.dumps(pm.mapi_props, ensure_ascii=False),
        }
        recipients = [dataclasses.asdict(r) for r in pm.recipients]
        self.db.add_message(msg_row, recipients, att_rows)
