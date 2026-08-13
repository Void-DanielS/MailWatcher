# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for MailWatcher (single-file Windows executable)."""
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [("web", "web")]
binaries = []
hiddenimports = [
    "waitress", "pypff", "flask", "jinja2", "click",
    "webview", "clr_loader", "clr",
    "mailwatcher.textextract", "mailwatcher.repair", "mailwatcher.win_dialog",
    "mailwatcher.pst_filter",
    "pdfminer", "pdfminer.high_level", "charset_normalizer",
]

# Bundle the native/managed pieces pywebview needs for the Edge WebView2 backend,
# plus pdfminer's data files (character maps) for PDF text extraction.
for pkg in ("webview", "clr_loader", "pythonnet", "proxy_tools", "pdfminer"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

hiddenimports += collect_submodules("webview.platforms")

a = Analysis(
    ["MailWatcher.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "PyQt5", "PyQt6", "PySide2", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MailWatcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # windowed app (no console)
    disable_windowed_traceback=False,
    icon="assets/MailWatcher.ico",
)
