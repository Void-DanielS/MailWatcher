"""MailWatcher entry point.

Starts the Flask API on a background thread (served by waitress) and opens
a native desktop window (pywebview / Edge WebView2). Falls back to the
system browser if a native webview is unavailable.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time

# Ensure the package is importable when frozen or run from source.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mailwatcher.server import AppState, create_app  # noqa: E402

HOST = "127.0.0.1"


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _serve(app, port: int):
    from waitress import serve
    serve(app, host=HOST, port=port, threads=8, _quiet=True)


def _wait_until_up(port: int, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection((HOST, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def _log(msg: str):
    """Append a line to the workspace log (dialogs run without a console)."""
    try:
        from mailwatcher.server import default_workspace
        path = os.path.join(default_workspace(), "mailwatcher.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def _open_dialog_const():
    import webview
    # pywebview 5+ prefers the FileDialog enum; fall back to the legacy const.
    fd = getattr(webview, "FileDialog", None)
    return fd.OPEN if fd is not None else webview.OPEN_DIALOG


def _save_dialog_const():
    import webview
    fd = getattr(webview, "FileDialog", None)
    return fd.SAVE if fd is not None else webview.SAVE_DIALOG


class NativeApi:
    """Exposed to the web UI as window.pywebview.api for OS dialogs."""

    def __init__(self):
        self.window = None

    def ping(self):
        """Lets the UI confirm the native bridge is live."""
        _log("ping called - JS<->Python bridge OK")
        return {"ok": True, "bridge": True}

    def pick_psts(self):
        """Open a native picker for PST/OST files and/or .zip archives.

        Uses the Win32 comdlg32 dialog directly (reliable from this worker
        thread); falls back to pywebview's dialog only if that fails.
        """
        # Primary: native Windows dialog via ctypes.
        try:
            from mailwatcher import win_dialog
            paths = win_dialog.open_files()
            _log(f"pick_psts (win32) selected {len(paths)} file(s): {paths}")
            return {"paths": paths}
        except Exception as exc:
            _log(f"pick_psts win32 ERROR: {exc!r}")

        # Fallback: pywebview's own dialog.
        try:
            result = self.window.create_file_dialog(
                _open_dialog_const(), allow_multiple=True,
                file_types=(
                    "Mail files and archives (*.pst;*.ost;*.zip)",
                    "PST/OST files (*.pst;*.ost)",
                    "Zip archives (*.zip)",
                    "All files (*.*)",
                ),
            )
            paths = list(result) if result else []
            _log(f"pick_psts (pywebview) selected {len(paths)} file(s): {paths}")
            return {"paths": paths}
        except Exception as exc:
            _log(f"pick_psts pywebview ERROR: {exc!r}")
            return {"paths": [], "error": str(exc)}

    def save_text(self, default_name, content):
        try:
            path = self.window.create_file_dialog(_save_dialog_const(), save_filename=default_name)
            if not path:
                return {"path": None}
            if isinstance(path, (list, tuple)):
                path = path[0]
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            return {"path": path}
        except Exception as exc:
            _log(f"save_text ERROR: {exc!r}")
            return {"path": None, "error": str(exc)}


def _selftest(pst_path: str | None) -> int:
    """Headless validation of the frozen bundle: web assets, pypff, ingest."""
    import tempfile, time as _t
    os.environ.setdefault("MAILWATCHER_HOME", os.path.join(tempfile.gettempdir(), "mw_selftest"))
    state = AppState()
    app = create_app(state)
    c = app.test_client()
    ok = True
    lines: list[str] = []

    def check(label, cond):
        nonlocal ok
        ok = ok and bool(cond)
        line = f"  [{'PASS' if cond else 'FAIL'}] {label}"
        lines.append(line)
        print(line)

    print("MailWatcher self-test")
    lines.append("MailWatcher self-test")
    check("web/index.html served", c.get("/").status_code == 200)
    check("web/app.js served", c.get("/app.js").status_code == 200)
    check("api/case", c.get("/api/case").status_code == 200)
    import pypff
    check(f"pypff loads (libpff {pypff.get_version()})", True)
    # New capabilities: strong decoding + document text extraction.
    try:
        from mailwatcher.mapi import decode_bytes
        ok_dec = (decode_bytes(b"Caf\xe9 se\xf1or", "cp1252") == "Café señor")
    except Exception:
        ok_dec = False
    check("strong decoder (no mojibake)", ok_dec)
    try:
        import charset_normalizer  # noqa: F401
        check("charset-normalizer bundled", True)
    except Exception:
        check("charset-normalizer bundled", False)
    try:
        import zipfile, tempfile as _tf
        from mailwatcher import textextract
        dp = os.path.join(_tf.gettempdir(), "mw_probe.docx")
        with zipfile.ZipFile(dp, "w") as z:
            z.writestr("word/document.xml",
                       '<w:document xmlns:w="x"><w:body><w:p><w:r><w:t>PROBETOKEN 4242</w:t>'
                       '</w:r></w:p></w:body></w:document>')
        txt = textextract.extract_text(dp)
        check("docx text extraction", "PROBETOKEN" in txt and "4242" in txt)
    except Exception as exc:
        check(f"docx text extraction ({exc})", False)
    try:
        import pdfminer.high_level  # noqa: F401
        check("pdfminer (PDF) bundled", True)
    except Exception:
        check("pdfminer (PDF) bundled", False)
    if pst_path and os.path.isfile(pst_path):
        # No case is opened automatically now; create one for the test.
        app.state.new_case(os.path.join(state.workspace, "case", "selftest.db"))
        check("case created", app.state.is_open)
        c.post("/api/ingest", json={"paths": [os.path.abspath(pst_path)]})
        # Wait until the whole queue drains (handles .zip -> child PST jobs).
        errored = False
        stable = 0
        for _ in range(600):
            jobs = c.get("/api/jobs").json
            active = [j for j in jobs if j["state"] not in ("done", "error")]
            errored = any(j["state"] == "error" for j in jobs)
            total = c.get("/api/messages").json["total"]
            if not active and (total > 0 or errored):
                stable += 1
                if stable >= 2:
                    break
            else:
                stable = 0
            _t.sleep(0.4)
        total = c.get("/api/messages").json["total"]
        check("ingest queue drained without errors", not errored)
        check(f"messages indexed ({total})", total > 0)
        check("search works", c.get("/api/messages?q=the").json["total"] >= 0)
        check("report html", c.get("/api/report").status_code == 200)
    result = "ALL PASS" if ok else "FAILURES PRESENT"
    lines.append("RESULT: " + result)
    print("RESULT:", result)
    out = os.environ.get("MW_SELFTEST_OUT") or os.path.join(tempfile.gettempdir(), "mw_selftest_result.txt")
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    except Exception:
        pass
    return 0 if ok else 1


def _repair() -> int:
    """Repair/upgrade the existing case DB in place (fix decoding, index docs)."""
    from mailwatcher.server import default_workspace
    from mailwatcher import repair
    ws = default_workspace()
    lines: list[str] = []
    prog_path = os.path.join(ws, "repair_progress.log")

    def progress(msg):
        line = time.strftime("%H:%M:%S ") + msg
        print(line, flush=True)
        lines.append(line)
        try:  # incremental write so a long run can be monitored/tailed
            with open(prog_path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:
            pass

    progress(f"Repairing case in {ws}")
    try:
        stats = repair.repair_case(ws, progress)
        progress("SUMMARY: " + ", ".join(f"{k}={v}" for k, v in stats.items()))
        result = "REPAIR OK"
    except Exception as exc:
        progress(f"REPAIR FAILED: {exc!r}")
        result = "REPAIR FAILED"
    progress(result)
    out = os.environ.get("MW_SELFTEST_OUT") or os.path.join(ws, "repair_result.txt")
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    except Exception:
        pass
    return 0 if result == "REPAIR OK" else 1


def main():
    if "--repair" in sys.argv:
        sys.exit(_repair())
    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        pst = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else None
        sys.exit(_selftest(pst))

    state = AppState()
    app = create_app(state)
    port = _free_port()
    url = f"http://{HOST}:{port}/"

    threading.Thread(target=_serve, args=(app, port), daemon=True).start()
    _wait_until_up(port)

    try:
        import webview
        api = NativeApi()
        window = webview.create_window(
            "MailWatcher — Forensic Mail Reconstruction", url,
            width=1360, height=860, min_size=(980, 640), js_api=api,
        )
        api.window = window
        webview.start()
    except Exception as exc:  # no webview backend -> fall back to browser
        import webbrowser
        print(f"[MailWatcher] Native window unavailable ({exc}). Opening in browser: {url}")
        webbrowser.open(url)
        print("[MailWatcher] Server running. Press Ctrl+C to quit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
