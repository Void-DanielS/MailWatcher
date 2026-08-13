"""Native Windows file-open dialog via ctypes (comdlg32.GetOpenFileNameW).

pywebview's own file dialog is marshaled through the WebView2/pythonnet UI
thread and is unreliable when invoked from the JS-API worker thread. The
classic comdlg32 dialog runs its own modal message loop, works from any
thread, and needs no extra dependencies -- so it is a far more robust way to
let the investigator pick PST/OST files and ZIP archives.
"""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from typing import List

# OPENFILENAMEW flags
OFN_HIDEREADONLY = 0x00000004
OFN_NOCHANGEDIR = 0x00000008
OFN_ALLOWMULTISELECT = 0x00000200
OFN_PATHMUSTEXIST = 0x00000800
OFN_FILEMUSTEXIST = 0x00001000
OFN_EXPLORER = 0x00080000

_BUFFER_CHARS = 1 << 16  # 64K wide chars -> room for many selected paths


class _OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", wintypes.LPWSTR),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM),
        ("lpfnHook", wintypes.LPVOID),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", wintypes.LPVOID),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    ]


def _build_filter(pairs) -> ctypes.Array:
    # Each pair is (label, pattern); the whole thing is double-null terminated.
    s = ""
    for label, pattern in pairs:
        s += label + "\x00" + pattern + "\x00"
    return ctypes.create_unicode_buffer(s)  # adds the final terminating null


OFN_OVERWRITEPROMPT = 0x00000002


def save_file(default_name: str = "", title: str = "Save as",
              filters=None) -> str | None:
    """Show a native Save-As dialog; returns the chosen path or None."""
    buf = ctypes.create_unicode_buffer(_BUFFER_CHARS)
    if default_name:
        buf.value = default_name
    flt = _build_filter(filters or [("All files (*.*)", "*.*")])
    ofn = _OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(_OPENFILENAMEW)
    ofn.hwndOwner = None
    ofn.lpstrFilter = ctypes.cast(flt, wintypes.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = _BUFFER_CHARS
    ofn.lpstrTitle = title
    ofn.Flags = OFN_OVERWRITEPROMPT | OFN_NOCHANGEDIR | OFN_HIDEREADONLY
    ok = ctypes.windll.comdlg32.GetSaveFileNameW(ctypes.byref(ofn))
    if not ok:
        return None
    return buf.value or None


class _BROWSEINFOW(ctypes.Structure):
    _fields_ = [
        ("hwndOwner", wintypes.HWND),
        ("pidlRoot", ctypes.c_void_p),
        ("pszDisplayName", wintypes.LPWSTR),
        ("lpszTitle", wintypes.LPCWSTR),
        ("ulFlags", wintypes.UINT),
        ("lpfn", ctypes.c_void_p),
        ("lParam", wintypes.LPARAM),
        ("iImage", ctypes.c_int),
    ]


BIF_RETURNONLYFSDIRS = 0x00000001


def pick_folder(title: str = "Select a folder") -> str | None:
    """Show the classic 'browse for folder' dialog; returns a path or None.

    Uses the classic (non-COM) style so it works from any worker thread
    without needing CoInitialize on that thread.
    """
    disp = ctypes.create_unicode_buffer(260)
    bi = _BROWSEINFOW()
    bi.hwndOwner = None
    bi.pszDisplayName = ctypes.cast(disp, wintypes.LPWSTR)
    bi.lpszTitle = title
    bi.ulFlags = BIF_RETURNONLYFSDIRS
    pidl = ctypes.windll.shell32.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return None
    path = ctypes.create_unicode_buffer(260)
    ok = ctypes.windll.shell32.SHGetPathFromIDListW(pidl, path)
    try:
        ctypes.windll.ole32.CoTaskMemFree(pidl)
    except Exception:
        pass
    return path.value if ok else None


def open_files(title: str = "Select PST / OST / DB files or ZIP archives") -> List[str]:
    """Show a multi-select open dialog. Returns a list of full paths (possibly empty)."""
    buf = ctypes.create_unicode_buffer(_BUFFER_CHARS)
    flt = _build_filter([
        ("Mail files, cases and archives (*.pst;*.ost;*.zip;*.db)", "*.pst;*.ost;*.zip;*.db"),
        ("Outlook data files (*.pst;*.ost)", "*.pst;*.ost"),
        ("Case databases (*.db)", "*.db"),
        ("Zip archives (*.zip)", "*.zip"),
        ("All files (*.*)", "*.*"),
    ])

    ofn = _OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(_OPENFILENAMEW)
    ofn.hwndOwner = None
    ofn.lpstrFilter = ctypes.cast(flt, wintypes.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = _BUFFER_CHARS
    ofn.lpstrTitle = title
    ofn.Flags = (OFN_EXPLORER | OFN_ALLOWMULTISELECT | OFN_FILEMUSTEXIST
                 | OFN_PATHMUSTEXIST | OFN_HIDEREADONLY | OFN_NOCHANGEDIR)

    ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn))
    if not ok:
        return []  # user cancelled or error
    return parse_selection(buf[:])


def parse_selection(raw: str) -> List[str]:
    """Parse the OFN result buffer into a list of absolute paths.

    Single selection -> one full path. Multi-selection -> the directory
    followed by null-separated file names, all before the double-null.
    """
    parts: List[str] = []
    for seg in raw.split("\x00"):
        if seg == "":
            break
        parts.append(seg)
    if not parts:
        return []
    if len(parts) == 1:
        return [parts[0]]
    directory = parts[0]
    return [os.path.join(directory, p) for p in parts[1:]]
