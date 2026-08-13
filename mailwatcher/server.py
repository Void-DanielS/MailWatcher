"""Flask API + static server for MailWatcher."""
from __future__ import annotations

import mimetypes
import os
import re
import shutil
import sqlite3
import sys
from typing import Optional

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

from . import report
from .database import CaseDB
from .ingest import IngestManager


def resource_dir(name: str) -> str:
    """Locate bundled resources whether running from source or PyInstaller."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, name)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), name)


def default_workspace() -> str:
    env = os.environ.get("MAILWATCHER_HOME")
    if env:
        return env
    home = os.path.expanduser("~")
    return os.path.join(home, "MailWatcher")


def _setup_logging(workspace: str):
    import logging
    log = logging.getLogger("mailwatcher")
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    try:
        os.makedirs(workspace, exist_ok=True)
        h = logging.FileHandler(os.path.join(workspace, "mailwatcher.log"), encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
    except Exception:
        pass


def _is_case_db(path: str) -> bool:
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        return {"sources", "messages"} <= tabs
    except Exception:
        return False


class AppState:
    """Holds the currently open case. No case is opened automatically -- the
    investigator must explicitly open an existing .db or create a new one, so
    launching the app never exposes previously loaded evidence."""

    def __init__(self, workspace: Optional[str] = None):
        self.workspace = workspace or default_workspace()
        os.makedirs(self.workspace, exist_ok=True)
        _setup_logging(self.workspace)
        self.db: Optional[CaseDB] = None
        self.current_db: Optional[str] = None
        self.case_dir: Optional[str] = None
        self.attachments_dir: Optional[str] = None
        self.ingest: Optional[IngestManager] = None
        from .pst_filter import TriageManager
        self.triage = TriageManager(os.path.join(self.workspace, "triage_work"))

    @property
    def is_open(self) -> bool:
        return self.db is not None

    def ingest_jobs(self):
        return self.ingest.all_status() if self.ingest else []

    def _bind(self, db_path: str, create: bool):
        db_path = os.path.abspath(db_path)
        case_dir = os.path.dirname(db_path)
        os.makedirs(case_dir, exist_ok=True)
        if not create:
            if not os.path.isfile(db_path):
                raise FileNotFoundError(db_path)
            if not _is_case_db(db_path):
                raise ValueError("not a MailWatcher case database")
        old = self.db
        self.case_dir = case_dir
        self.attachments_dir = os.path.join(case_dir, "attachments")
        os.makedirs(self.attachments_dir, exist_ok=True)
        self.db = CaseDB(db_path)
        self.ingest = IngestManager(self.db, self.case_dir)
        self.current_db = db_path
        if old is not None:
            try:
                old.close()
            except Exception:
                pass

    def open_case(self, db_path: str):
        self._bind(db_path, create=False)

    def new_case(self, db_path: str):
        if not db_path.lower().endswith(".db"):
            db_path += ".db"
        self._bind(db_path, create=True)

    def close_case(self):
        old = self.db
        self.db = None
        self.current_db = None
        self.ingest = None
        self.case_dir = None
        self.attachments_dir = None
        if old is not None:
            try:
                old.close()
            except Exception:
                pass


def create_app(state: Optional[AppState] = None) -> Flask:
    state = state or AppState()
    web = resource_dir("web")
    app = Flask(__name__, static_folder=None)
    app.state = state  # type: ignore[attr-defined]

    # ---- static frontend -------------------------------------------------
    @app.get("/")
    def index():
        return send_from_directory(web, "index.html")

    @app.get("/<path:fname>")
    def assets(fname):
        full = os.path.join(web, fname)
        if os.path.isfile(full):
            return send_from_directory(web, fname)
        return send_from_directory(web, "index.html")

    # ---- case / meta -----------------------------------------------------
    @app.get("/api/case")
    def get_case():
        if not state.is_open:
            return jsonify({"is_open": False, "workspace": state.workspace,
                            "current_db": None, "sources": [], "jobs": state.ingest_jobs()})
        return jsonify({
            "is_open": True,
            "meta": state.db.all_meta(),
            "workspace": state.workspace,
            "current_db": state.current_db,
            "sources": state.db.list_sources(),
            "stats": state.db.stats(),
            "jobs": state.ingest.all_status(),
        })

    @app.post("/api/case")
    def update_case():
        if not state.is_open:
            return jsonify({"ok": False, "error": "no case open"}), 400
        data = request.get_json(force=True) or {}
        for key in ("case_name", "investigator"):
            if key in data:
                state.db.set_meta(key, str(data[key]))
        return jsonify({"ok": True, "meta": state.db.all_meta()})

    @app.post("/api/case/open")
    def open_case():
        data = request.get_json(force=True) or {}
        path = (data.get("path") or "").strip().strip('"')
        try:
            state.open_case(path)
            return jsonify({"ok": True, "current_db": state.current_db})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @app.post("/api/case/new")
    def new_case():
        """Ask for a location and create a fresh, empty case database."""
        from . import win_dialog
        dest = win_dialog.save_file(default_name="case.db", title="Create new case database",
                                    filters=[("Case database (*.db)", "*.db"), ("All files (*.*)", "*.*")])
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            state.new_case(dest)
            return jsonify({"ok": True, "current_db": state.current_db})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @app.post("/api/case/close")
    def close_case():
        state.close_case()
        return jsonify({"ok": True})

    @app.post("/api/case/export")
    def export_case():
        if not state.is_open:
            return jsonify({"ok": False, "error": "no case open"}), 400
        from . import win_dialog
        state.db.wal_checkpoint()
        default = (state.db.get_meta("case_name") or "case") + ".db"
        dest = win_dialog.save_file(default_name=_safe_name(default), title="Export case database",
                                    filters=[("Case database (*.db)", "*.db"), ("All files (*.*)", "*.*")])
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            shutil.copy2(state.current_db, dest)
            return jsonify({"ok": True, "path": dest})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    # ---- native file picker (server-side, no JS bridge needed) -----------
    @app.post("/api/pick")
    def pick():
        import logging
        log = logging.getLogger("mailwatcher")
        try:
            from . import win_dialog
        except Exception as exc:
            log.warning("pick: win_dialog import failed: %r", exc)
            return jsonify({"paths": [], "error": f"dialog unavailable: {exc}"}), 200
        try:
            paths = win_dialog.open_files()
            return jsonify({"paths": paths})
        except Exception as exc:
            log.warning("pick: dialog error: %r", exc)
            return jsonify({"paths": [], "error": str(exc)}), 200

    # ---- PST triage / filtering -----------------------------------------
    @app.post("/api/triage/pick")
    def triage_pick():
        data = request.get_json(force=True) or {}
        from . import win_dialog
        try:
            if data.get("mode") == "folder":
                p = win_dialog.pick_folder("Select a folder containing PSTs")
                return jsonify({"paths": [p] if p else []})
            return jsonify({"paths": win_dialog.open_files("Select PST / OST files or ZIP archives")})
        except Exception as exc:
            return jsonify({"paths": [], "error": str(exc)}), 200

    @app.post("/api/triage/inventory")
    def triage_inventory():
        data = request.get_json(force=True) or {}
        inputs = data.get("inputs") or []
        if not inputs:
            return jsonify({"error": "no inputs"}), 400
        return jsonify({"job_id": state.triage.start_inventory(inputs)})

    @app.get("/api/triage/job/<jid>")
    def triage_job(jid):
        st = state.triage.status(jid)
        if not st:
            return jsonify({"error": "not found"}), 404
        return jsonify(st)

    @app.post("/api/triage/save_inventory")
    def triage_save_inventory():
        data = request.get_json(force=True) or {}
        jid = data.get("job_id")
        if not state.triage.status(jid):
            return jsonify({"ok": False, "error": "job not found"}), 404
        from . import win_dialog
        dest = win_dialog.save_file(default_name="pst_inventory.csv", title="Save inventory CSV",
                                    filters=[("CSV (*.csv)", "*.csv"), ("All files (*.*)", "*.*")])
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            state.triage.save_inventory_csv(jid, dest)
            return jsonify({"ok": True, "path": dest})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.post("/api/triage/run")
    def triage_run():
        data = request.get_json(force=True) or {}
        inv = data.get("job_id")
        criteria = data.get("criteria") or {}
        sets = data.get("sets") or ["FILTERED", "UNFILTERED", "REVIEW"]
        from . import win_dialog
        out_dir = win_dialog.pick_folder("Choose an output folder for the filtered results")
        if not out_dir:
            return jsonify({"ok": False, "cancelled": True})
        try:
            rid = state.triage.start_run(inv, criteria, out_dir, sets)
            return jsonify({"ok": True, "job_id": rid, "out_dir": out_dir})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    # ---- ingest ----------------------------------------------------------
    @app.post("/api/ingest")
    def ingest():
        if not state.is_open:
            return jsonify({"jobs": [], "errors": [{"path": "", "error": "no case open"}]}), 400
        data = request.get_json(force=True) or {}
        paths = data.get("paths") or ([data["path"]] if data.get("path") else [])
        jobs, errors = [], []
        for p in paths:
            p = (p or "").strip().strip('"')
            if not p:
                continue
            if not os.path.isfile(p):
                errors.append({"path": p, "error": "file not found"})
                continue
            if not p.lower().endswith((".pst", ".ost", ".zip")):
                errors.append({"path": p, "error": "not a .pst/.ost/.zip file"})
                continue
            jobs.append(state.ingest.submit(p))
        return jsonify({"jobs": jobs, "errors": errors})

    @app.get("/api/jobs")
    def jobs():
        return jsonify(state.ingest_jobs())

    @app.get("/api/sources")
    def sources():
        return jsonify(state.db.list_sources() if state.is_open else [])

    @app.delete("/api/sources/<int:sid>")
    def del_source(sid):
        if state.is_open:
            state.db.delete_source(sid)
        return jsonify({"ok": True})

    # ---- folders / messages ---------------------------------------------
    @app.get("/api/folders")
    def folders():
        if not state.is_open:
            return jsonify({})
        sid = request.args.get("source_id")
        result = {}
        src_ids = [int(sid)] if sid else [s["id"] for s in state.db.list_sources()]
        for s in state.db.list_sources():
            if s["id"] in src_ids:
                result[s["id"]] = {"source": s, "folders": state.db.folders_for_source(s["id"])}
        return jsonify(result)

    @app.get("/api/messages")
    def messages():
        if not state.is_open:
            return jsonify({"total": 0, "messages": []})
        a = request.args
        filters = {
            "source_id": a.get("source_id"), "folder_id": a.get("folder_id"),
            "q": a.get("q"), "sender": a.get("sender"), "recipient": a.get("recipient"),
            "date_from": a.get("date_from"), "date_to": a.get("date_to"),
            "has_attachments": a.get("has_attachments"), "unread_only": a.get("unread_only"),
            "message_class": a.get("message_class"), "size_min": a.get("size_min"),
            "size_max": a.get("size_max"), "attachment_ext": a.get("attachment_ext"),
            "flagged_only": a.get("flagged_only"),
            "exact": a.get("exact"), "text_all": a.get("text_all"),
            "text_any": a.get("text_any"), "text_none": a.get("text_none"),
            "domain": a.get("domain"), "domain_mode": a.get("domain_mode"),
        }
        limit = min(int(a.get("limit", 200)), 1000)
        offset = int(a.get("offset", 0))
        order = a.get("order", "sort_time")
        direction = a.get("direction", "desc")
        try:
            return jsonify(state.db.search_messages(filters, limit, offset, order, direction))
        except Exception as exc:
            # Never let a malformed search break the UI.
            return jsonify({"total": 0, "messages": [], "error": str(exc)})

    @app.get("/api/message/<int:mid>")
    def message(mid):
        if not state.is_open:
            return jsonify({"error": "no case open"}), 404
        m = state.db.get_message(mid)
        if not m:
            return jsonify({"error": "not found"}), 404
        if m.get("body_html"):
            m["body_html"] = _prepare_html(m["body_html"], m.get("attachments", []))
        return jsonify(m)

    @app.get("/api/message/<int:mid>/eml")
    def message_eml(mid):
        m = state.db.get_message(mid)
        if not m:
            return jsonify({"error": "not found"}), 404
        data = report.build_eml(m)
        name = _safe_name(m.get("subject") or f"message_{mid}") + ".eml"
        return Response(data, mimetype="message/rfc822",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/message/<int:mid>/save_eml")
    def save_eml(mid):
        m = state.db.get_message(mid)
        if not m:
            return jsonify({"ok": False, "error": "not found"}), 404
        from . import win_dialog
        dest = win_dialog.save_file(default_name=_safe_name(m.get("subject") or f"message_{mid}") + ".eml",
                                    title="Save email (.eml)",
                                    filters=[("Email (*.eml)", "*.eml"), ("All files (*.*)", "*.*")])
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            with open(dest, "wb") as fh:
                fh.write(report.build_eml(m))
            return jsonify({"ok": True, "path": dest})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.get("/api/attachment/<int:aid>/download")
    def attachment(aid):
        if not state.is_open:
            return jsonify({"error": "no case open"}), 404
        a = state.db.get_attachment(aid)
        if not a or not a.get("stored_path") or not os.path.isfile(a["stored_path"]):
            return jsonify({"error": "attachment data not available"}), 404
        mime = a.get("mime") or mimetypes.guess_type(a.get("name") or "")[0] or "application/octet-stream"
        inline = request.args.get("inline") == "1"
        return send_file(
            a["stored_path"], mimetype=mime, as_attachment=not inline,
            download_name=_safe_name(a.get("name") or f"attachment_{aid}"), conditional=True,
        )

    @app.post("/api/attachment/<int:aid>/save")
    def save_attachment(aid):
        a = state.db.get_attachment(aid)
        if not a or not a.get("stored_path") or not os.path.isfile(a["stored_path"]):
            return jsonify({"ok": False, "error": "attachment data not available"}), 404
        from . import win_dialog
        dest = win_dialog.save_file(default_name=_safe_name(a.get("name") or f"attachment_{aid}"),
                                    title="Save attachment")
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            shutil.copy2(a["stored_path"], dest)
            return jsonify({"ok": True, "path": dest})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.get("/api/attachment/<int:aid>/text")
    def attachment_text(aid):
        a = state.db.get_attachment(aid)
        if not a:
            return jsonify({"error": "not found"}), 404
        return jsonify({
            "name": a.get("name"), "extension": a.get("extension"), "mime": a.get("mime"),
            "size": a.get("size"), "text": a.get("text_content") or "",
            "downloadable": bool(a.get("stored_path") and os.path.isfile(a["stored_path"])),
        })

    # ---- stats -----------------------------------------------------------
    @app.get("/api/stats")
    def stats():
        if not state.is_open:
            return jsonify({"total_messages": 0, "total_attachments": 0, "messages_with_attachments": 0,
                            "total_findings": 0, "date_from": None, "date_to": None,
                            "top_senders": [], "message_classes": [], "attachment_types": []})
        return jsonify(state.db.stats())

    # ---- findings --------------------------------------------------------
    @app.get("/api/findings")
    def get_findings():
        return jsonify(state.db.list_findings() if state.is_open else [])

    @app.post("/api/findings")
    def add_finding():
        if not state.is_open:
            return jsonify({"ok": False, "error": "no case open"}), 400
        data = request.get_json(force=True) or {}
        fid = state.db.add_finding(
            message_id=data.get("message_id"), attachment_id=data.get("attachment_id"),
            title=data.get("title") or "Finding", note=data.get("note") or "",
            tags=data.get("tags") or "", severity=data.get("severity") or "info",
            author=data.get("author") or state.db.get_meta("investigator") or "",
        )
        return jsonify({"ok": True, "id": fid})

    @app.delete("/api/findings/<int:fid>")
    def del_finding(fid):
        if state.is_open:
            state.db.delete_finding(fid)
        return jsonify({"ok": True})

    # ---- report ----------------------------------------------------------
    @app.get("/api/report")
    def get_report():
        if not state.is_open:
            return Response("<h1>No case open</h1>", mimetype="text/html")
        fmt = request.args.get("fmt", "html")
        if fmt == "json":
            return Response(report.findings_json(state.db), mimetype="application/json",
                            headers=_dl("mailwatcher_report.json"))
        if fmt == "csv":
            return Response(report.findings_csv(state.db), mimetype="text/csv",
                            headers=_dl("mailwatcher_findings.csv"))
        if request.args.get("download") == "1":
            return Response(report.case_report_html(state.db), mimetype="text/html",
                            headers=_dl("mailwatcher_report.html"))
        return Response(report.case_report_html(state.db), mimetype="text/html")

    @app.post("/api/report/save")
    def save_report():
        if not state.is_open:
            return jsonify({"ok": False, "error": "no case open"}), 400
        fmt = request.args.get("fmt", "html")
        from . import win_dialog
        if fmt == "json":
            content, default = report.findings_json(state.db), "mailwatcher_report.json"
            flt = [("JSON (*.json)", "*.json")]
        elif fmt == "csv":
            content, default = report.findings_csv(state.db), "mailwatcher_findings.csv"
            flt = [("CSV (*.csv)", "*.csv")]
        else:
            content, default = report.case_report_html(state.db), "mailwatcher_report.html"
            flt = [("HTML (*.html)", "*.html")]
        dest = win_dialog.save_file(default_name=default, title="Save report",
                                    filters=flt + [("All files (*.*)", "*.*")])
        if not dest:
            return jsonify({"ok": False, "cancelled": True})
        try:
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(content)
            return jsonify({"ok": True, "path": dest})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    return app


_REMOTE_IMG_RE = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*["\'])(https?:)', re.IGNORECASE)


def _prepare_html(html: str, attachments) -> str:
    """Make an email HTML body safe and previewable: resolve cid: images to
    local attachments; block remote images (tracking pixels)."""
    if not html:
        return html
    for a in attachments:
        cid = (a.get("content_id") or "").strip().strip("<>")
        if cid and a.get("stored_path"):
            url = f"/api/attachment/{a['id']}/download?inline=1"
            html = html.replace(f"cid:{cid}", url).replace(f"cid:%3C{cid}%3E", url)
    html = _REMOTE_IMG_RE.sub(r'\1#blocked-remote-image" data-blocked-src="\2', html)
    return html


def _dl(name):
    return {"Content-Disposition": f'attachment; filename="{name}"'}


def _safe_name(s: str) -> str:
    keep = "".join(c if c.isalnum() or c in " ._-" else "_" for c in (s or "file"))
    return keep.strip()[:120] or "file"
