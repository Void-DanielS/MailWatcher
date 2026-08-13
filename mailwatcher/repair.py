"""In-place repair/upgrade of an existing case database.

Re-processes an already-ingested case WITHOUT re-importing it, so message
IDs (and therefore the investigator's findings) are preserved. It:

1. backs up the .db,
2. re-decodes every message from its source PST using the strong decoder
   (fixing the "Chinese characters" mojibake),
3. extracts searchable text from document attachments already on disk,
4. rebuilds the full-text index (so search covers bodies + attachment text).

Run with the app closed. Usage: ``MailWatcher.exe --repair``.
"""
from __future__ import annotations

import dataclasses
import json
import os
import shutil
import time
from typing import Callable, Dict, List, Optional

from . import pst_engine, textextract
from .database import CaseDB

Progress = Callable[[str], None]


def _find_source_pst(src: dict, case_dir: str) -> Optional[str]:
    """Locate a source PST: its recorded path, else an extracted copy."""
    path = src.get("path")
    if path and os.path.isfile(path):
        return path
    basename = os.path.basename(path or src.get("filename") or "")
    if not basename:
        return None
    extracted = os.path.join(case_dir, "extracted")
    for root, _dirs, files in os.walk(extracted):
        if basename in files:
            return os.path.join(root, basename)
    return None


def repair_case(workspace: str, progress: Optional[Progress] = None) -> Dict:
    log = progress or (lambda m: None)
    case_dir = os.path.join(workspace, "case")
    db_path = os.path.join(case_dir, "mailwatcher.db")
    if not os.path.isfile(db_path):
        raise FileNotFoundError(db_path)

    stats = {"messages_redecoded": 0, "sources_done": 0, "sources_missing": 0,
             "attachments_texted": 0, "backup": None}

    # 1) Checkpoint WAL and back up the database file.
    tmp = CaseDB(db_path)
    tmp.wal_checkpoint()
    tmp.close()
    backup = db_path + time.strftime(".bak-%Y%m%d-%H%M%S")
    shutil.copy2(db_path, backup)
    stats["backup"] = backup
    log(f"Backed up database -> {os.path.basename(backup)}")

    db = CaseDB(db_path)  # migrate() adds text_content column if missing
    try:
        # 2) Re-decode messages from each source PST.
        for src in db.list_sources():
            pst_path = _find_source_pst(src, case_dir)
            if not pst_path:
                stats["sources_missing"] += 1
                log(f"! source PST not found for '{src.get('filename')}' - skipping re-decode")
                continue
            log(f"Re-decoding '{src.get('filename')}' …")
            try:
                with pst_engine.PstFile(pst_path) as pst:
                    codepage = pst.codepage()
                    rows = db.messages_for_source(src["id"])
                    n = 0
                    for row in rows:
                        try:
                            indices = json.loads(row["folder_indices"] or "[]")
                            folder = pst.get_folder_by_indices(indices)
                            message = folder.get_sub_message(row["msg_index"])
                            pm = pst_engine.parse_message(message, codepage)
                            db.update_message_fields(row["id"], {
                                "subject": pm.subject, "sender_name": pm.sender_name,
                                "sender_email": pm.sender_email, "sender_smtp": pm.sender_smtp,
                                "display_to": pm.display_to, "display_cc": pm.display_cc,
                                "display_bcc": pm.display_bcc, "message_class": pm.message_class,
                                "conversation_topic": pm.conversation_topic,
                                "headers": pm.headers, "body_plain": pm.body_plain,
                                "body_html": pm.body_html,
                                "mapi_props": json.dumps(pm.mapi_props, ensure_ascii=False),
                            })
                            db.replace_recipients(row["id"], [dataclasses.asdict(r) for r in pm.recipients])
                            n += 1
                            if n % 200 == 0:
                                db.commit()
                                log(f"  … {n}/{len(rows)} messages")
                        except Exception:
                            continue
                    db.commit()
                    stats["messages_redecoded"] += n
                    stats["sources_done"] += 1
                    log(f"  re-decoded {n} messages")
            except Exception as exc:
                log(f"! failed to open '{pst_path}': {exc}")

        # 3) Extract searchable text from document attachments on disk.
        pending = db.attachments_missing_text()
        total_pending = len(pending)
        log(f"Scanning {total_pending} attachment(s) for readable text …")
        done = 0
        for i, a in enumerate(pending, 1):
            text = textextract.extract_text(a.get("stored_path"), a.get("extension"))
            if text:
                db.set_attachment_text(a["id"], text)
                done += 1
                if done % 100 == 0:
                    db.commit()
            if i % 5000 == 0:
                db.commit()
                log(f"  … scanned {i}/{total_pending} ({done} documents indexed)")
        db.commit()
        stats["attachments_texted"] = done
        log(f"  indexed text from {done} document(s)")

        # 4) Rebuild the full-text index over the corrected data.
        log("Rebuilding search index …")
        db.rebuild_fts()
        db.wal_checkpoint()
        log("Done.")
    finally:
        db.close()
    return stats
