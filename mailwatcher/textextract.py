"""Extract searchable text from document attachments.

Supports the common "readable" formats an investigator needs to search
inside: Office Open XML (.docx/.xlsx/.pptx via stdlib zip+xml), PDF (pdfminer,
optional), and plain-text families. Everything is best-effort and never
raises -- unreadable/binary formats simply yield no text.
"""
from __future__ import annotations

import io
import os
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional

MAX_TEXT_CHARS = 2_000_000  # cap indexed text per attachment

_TEXT_EXTS = {
    ".txt", ".text", ".log", ".csv", ".tsv", ".md", ".rst", ".json", ".xml",
    ".htm", ".html", ".rtf", ".eml", ".ini", ".cfg", ".yaml", ".yml", ".srt",
}


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_text(data: bytes, wanted_tags) -> str:
    """Collect the text of every element whose local name is in wanted_tags."""
    out = []
    try:
        root = ET.fromstring(data)
    except Exception:
        return ""
    for el in root.iter():
        if _localname(el.tag) in wanted_tags and el.text:
            out.append(el.text)
    return " ".join(out)


def _from_docx(zf: zipfile.ZipFile) -> str:
    parts = []
    for name in zf.namelist():
        # main body, headers, footers, footnotes, endnotes, comments
        if name.startswith("word/") and name.endswith(".xml") and (
            name == "word/document.xml" or "header" in name or "footer" in name
            or "footnote" in name or "endnote" in name or "comment" in name
        ):
            parts.append(_xml_text(zf.read(name), {"t"}))
    return "\n".join(p for p in parts if p)


def _from_pptx(zf: zipfile.ZipFile) -> str:
    parts = []
    for name in zf.namelist():
        if name.startswith("ppt/slides/") and name.endswith(".xml"):
            parts.append(_xml_text(zf.read(name), {"t"}))
        elif name.startswith("ppt/notesSlides/") and name.endswith(".xml"):
            parts.append(_xml_text(zf.read(name), {"t"}))
    return "\n".join(p for p in parts if p)


def _from_xlsx(zf: zipfile.ZipFile) -> str:
    parts = []
    # Shared strings hold most cell text.
    if "xl/sharedStrings.xml" in zf.namelist():
        parts.append(_xml_text(zf.read("xl/sharedStrings.xml"), {"t"}))
    # Sheet cells: <v> holds numbers and shared-string indices; <t> inline text.
    for name in zf.namelist():
        if name.startswith("xl/worksheets/") and name.endswith(".xml"):
            parts.append(_xml_text(zf.read(name), {"v", "t"}))
    return " ".join(p for p in parts if p)


def _from_ooxml(path: str, ext: str) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if ext == ".docx" or "word/document.xml" in names:
                return _from_docx(zf)
            if ext == ".xlsx" or "xl/workbook.xml" in names:
                return _from_xlsx(zf)
            if ext == ".pptx" or any(n.startswith("ppt/slides/") for n in names):
                return _from_pptx(zf)
    except Exception:
        return ""
    return ""


MAX_PDF_BYTES = 40 * 1024 * 1024  # skip very large PDFs to bound extraction time


def _from_pdf(path: str) -> str:
    try:
        if os.path.getsize(path) > MAX_PDF_BYTES:
            return ""
    except OSError:
        return ""
    try:
        from pdfminer.high_level import extract_text  # optional dependency
    except Exception:
        return ""
    try:
        return extract_text(path) or ""
    except Exception:
        return ""


def _from_text(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_TEXT_CHARS * 2)
    except Exception:
        return ""
    from .mapi import decode_bytes
    return decode_bytes(data) or ""


def extract_text(path: str, ext: Optional[str] = None) -> str:
    """Return searchable text for a file, or '' if it isn't a readable doc."""
    if not path or not os.path.isfile(path):
        return ""
    if ext is None:
        ext = os.path.splitext(path)[1]
    ext = (ext or "").lower()
    try:
        if ext in (".docx", ".xlsx", ".pptx", ".docm", ".xlsm", ".pptm"):
            text = _from_ooxml(path, ext.replace("m", "x"))
        elif ext == ".pdf":
            text = _from_pdf(path)
        elif ext in _TEXT_EXTS:
            text = _from_text(path)
        else:
            # Unknown extension: sniff for a zip-based OOXML container.
            if zipfile.is_zipfile(path):
                text = _from_ooxml(path, "")
            else:
                text = ""
    except Exception:
        text = ""
    if text and len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    return text or ""
