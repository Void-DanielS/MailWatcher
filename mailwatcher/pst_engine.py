"""PST reading engine built on libpff (pypff).

Opens a PST/OST file, validates it, walks the full folder hierarchy and
turns every message into a rich, JSON-friendly dict including recipients,
attachments and raw MAPI properties -- everything an investigator needs to
reconstruct the mailbox exactly as it was.
"""
from __future__ import annotations

import datetime as _dt
import email.utils
import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional

import pypff

from . import mapi

ENCRYPTION_NAMES = {0: "none", 1: "compressible", 2: "high"}


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _iso(value: Any) -> Optional[str]:
    if isinstance(value, _dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=_dt.timezone.utc)
        return value.astimezone(_dt.timezone.utc).isoformat()
    return None


def _safe(getter):
    try:
        return getter()
    except Exception:
        return None


@dataclass
class Recipient:
    kind: str  # to / cc / bcc / from
    name: Optional[str] = None
    email: Optional[str] = None


@dataclass
class AttachmentMeta:
    index: int
    name: Optional[str]
    size: int
    mime: Optional[str]
    extension: Optional[str]
    content_id: Optional[str] = None


@dataclass
class ParsedMessage:
    pff_identifier: int
    subject: Optional[str]
    sender_name: Optional[str]
    sender_email: Optional[str]
    sender_smtp: Optional[str]
    display_to: Optional[str]
    display_cc: Optional[str]
    display_bcc: Optional[str]
    submit_time: Optional[str]
    delivery_time: Optional[str]
    creation_time: Optional[str]
    modification_time: Optional[str]
    message_class: Optional[str]
    importance: Optional[int]
    is_read: bool
    has_attachments: bool
    num_attachments: int
    size: int
    internet_message_id: Optional[str]
    conversation_topic: Optional[str]
    headers: Optional[str]
    body_plain: Optional[str]
    body_html: Optional[str]
    recipients: List[Recipient] = field(default_factory=list)
    attachments: List[AttachmentMeta] = field(default_factory=list)
    mapi_props: Dict[str, str] = field(default_factory=dict)


_ADDR_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _split_display_names(value: Optional[str]) -> List[str]:
    if not value:
        return []
    parts = re.split(r"[;,]", value)
    return [p.strip() for p in parts if p.strip()]


def _valid_addr(addr: Optional[str]) -> bool:
    """True for a real SMTP address or an internal X.500/EX address."""
    if not addr:
        return False
    return "@" in addr or addr.lower().startswith(("/o=", "/cn="))


def _parse_header_addresses(headers: Optional[str], kind: str, field_name: str) -> List[Recipient]:
    """Parse a header field (To/Cc/Bcc) into sanitised name/email pairs."""
    if not headers:
        return []
    out: List[Recipient] = []
    pattern = re.compile(rf"^{field_name}:(.*(?:\n[ \t].*)*)", re.IGNORECASE | re.MULTILINE)
    for m in pattern.finditer(headers):
        raw = m.group(1).replace("\r", " ").replace("\n", " ").strip()
        for name, addr in email.utils.getaddresses([raw]):
            if not _valid_addr(addr):
                # Not a real address (malformed EDRM header) -> treat as name text.
                name = (f"{name} {addr}".strip()) if (name or addr) else ""
                addr = ""
            if not name and not addr:
                continue
            out.append(Recipient(kind=kind, name=name or None, email=addr or None))
    return out


def _resolve_recipients(kind: str, display_value: Optional[str], headers: Optional[str],
                        field_name: str) -> List[Recipient]:
    """Combine clean MAPI display names with header-derived email addresses.

    The MAPI PidTagDisplay* properties give reliable display names; the
    transport headers give real addresses. We prefer the names and attach an
    address when we can confidently match one, so malformed source headers
    can never inject bogus "emails".
    """
    names = _split_display_names(display_value)
    header_recs = _parse_header_addresses(headers, kind, field_name)
    valid = [r for r in header_recs if r.email and _valid_addr(r.email)]

    if names:
        if valid and len(valid) == len(names):
            return [Recipient(kind, nm, r.email) for nm, r in zip(names, valid)]
        out = []
        for nm in names:
            match = next((r.email for r in valid if r.name and r.name.lower() in nm.lower()), None)
            out.append(Recipient(kind, nm, match))
        return out
    # No display names: fall back to whatever the header gave us.
    return [r for r in header_recs if r.name or r.email]


class PstFile:
    """Context-managed wrapper around a pypff.file."""

    def __init__(self, path: str):
        self.path = path
        self._pff: Optional[pypff.file] = None

    def __enter__(self) -> "PstFile":
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()

    def open(self):
        if not os.path.isfile(self.path):
            raise FileNotFoundError(self.path)
        pff = pypff.file()
        # libpff builds a \\?\ extended-length path on Windows, which requires
        # a normalized absolute path using OS-native separators only.
        native = os.path.normpath(os.path.abspath(self.path))
        pff.open(native)  # raises on invalid / corrupt PST
        self._pff = pff

    def close(self):
        if self._pff is not None:
            try:
                self._pff.close()
            finally:
                self._pff = None

    # -- top level metadata ------------------------------------------------
    def info(self) -> Dict[str, Any]:
        pff = self._require()
        enc = _safe(pff.get_encryption_type)
        codepage = self.codepage()
        store_name = None
        try:
            store = pff.get_message_store()
            props = mapi.read_item_properties(store)
            store_name = mapi.as_text(props.get(mapi.PR_DISPLAY_NAME), codepage)
        except Exception:
            store_name = None
        return {
            "path": self.path,
            "size": _safe(pff.get_size) or os.path.getsize(self.path),
            "encryption": ENCRYPTION_NAMES.get(enc, str(enc)),
            "ascii_codepage": codepage,
            "store_name": store_name,
        }

    def codepage(self) -> str:
        """Return the mailbox ANSI codepage as a Python codec name (e.g. cp1252)."""
        raw = _safe(self._require().get_ascii_codepage)
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("ascii", "ignore")
        if isinstance(raw, int):
            return f"cp{raw}"
        raw = (raw or "").strip().lower()
        if not raw:
            return "cp1252"
        if raw.isdigit():
            return f"cp{raw}"
        return raw

    def _require(self) -> pypff.file:
        if self._pff is None:
            raise RuntimeError("PST file is not open")
        return self._pff

    # -- folder tree -------------------------------------------------------
    def walk_folders(self) -> Iterator["FolderContext"]:
        pff = self._require()
        root = pff.get_root_folder()
        yield from self._walk(root, path="", indices=[])

    def _walk(self, folder, path: str, indices: List[int]) -> Iterator["FolderContext"]:
        name = _safe(folder.get_name)
        # The root folder has no name; give it a synthetic label.
        display = name if name else ("Top of Mailbox" if not indices else "(unnamed)")
        cur_path = f"{path}/{display}" if path else display
        yield FolderContext(
            folder=folder,
            name=display,
            path=cur_path,
            indices=list(indices),
            pff_identifier=_safe(folder.get_identifier) or 0,
            message_count=_safe(folder.get_number_of_sub_messages) or 0,
        )
        n_sub = _safe(folder.get_number_of_sub_folders) or 0
        for i in range(n_sub):
            try:
                sub = folder.get_sub_folder(i)
            except Exception:
                continue
            yield from self._walk(sub, cur_path, indices + [i])

    def get_folder_by_indices(self, indices: List[int]):
        pff = self._require()
        folder = pff.get_root_folder()
        for idx in indices:
            folder = folder.get_sub_folder(idx)
        return folder


@dataclass
class FolderContext:
    folder: Any
    name: str
    path: str
    indices: List[int]
    pff_identifier: int
    message_count: int

    def messages(self) -> Iterator[Any]:
        n = _safe(self.folder.get_number_of_sub_messages) or 0
        for i in range(n):
            try:
                yield i, self.folder.get_sub_message(i)
            except Exception:
                continue


def parse_message(message, codepage: str = "cp1252") -> ParsedMessage:
    """Turn a pypff.message into a fully populated ParsedMessage."""
    props = mapi.read_item_properties(message)

    def p(tag):
        return props.get(tag)

    def ptext(tag):
        return mapi.as_text(props.get(tag), codepage)

    subject = _safe(message.get_subject) or ptext(mapi.PR_SUBJECT)
    sender_name = _safe(message.get_sender_name) or ptext(mapi.PR_SENDER_NAME)
    headers = _safe(message.get_transport_headers) or ptext(mapi.PR_TRANSPORT_HEADERS)

    sender_smtp = ptext(mapi.PR_SENDER_SMTP_ADDRESS) or ptext(mapi.PR_SENT_REPRESENTING_SMTP)
    sender_email = ptext(mapi.PR_SENDER_EMAIL_ADDRESS) or ptext(mapi.PR_SENT_REPRESENTING_EMAIL)
    # If the "email" is an X.500/EX address, prefer the SMTP form.
    if sender_email and sender_email.startswith("/") and sender_smtp:
        sender_email = sender_smtp
    if not sender_smtp and sender_email and "@" in sender_email:
        sender_smtp = sender_email

    flags = p(mapi.PR_MESSAGE_FLAGS) or 0
    try:
        is_read = bool(int(flags) & mapi.MSGFLAG_READ)
    except Exception:
        is_read = False

    num_att = _safe(message.get_number_of_attachments) or 0

    # Times: prefer typed getters, fall back to props.
    submit = _iso(_safe(message.get_client_submit_time)) or ptext(mapi.PR_CLIENT_SUBMIT_TIME)
    delivery = _iso(_safe(message.get_delivery_time)) or ptext(mapi.PR_MESSAGE_DELIVERY_TIME)
    creation = _iso(_safe(message.get_creation_time)) or ptext(mapi.PR_CREATION_TIME)
    modif = _iso(_safe(message.get_modification_time)) or ptext(mapi.PR_LAST_MODIFICATION_TIME)

    # Plain body: prefer the record-set string (libpff already decoded it
    # using the correct MAPI value-type/codepage); fall back to raw bytes.
    body_plain = p(mapi.PR_BODY)
    if not isinstance(body_plain, str):
        body_plain = _decode_body(_safe(message.get_plain_text_body), codepage)
    # HTML body is stored as bytes; honour its declared <meta charset>.
    body_html = _decode_html(_safe(message.get_html_body), codepage)

    # Recipients: clean MAPI display names, enriched with header addresses.
    recipients: List[Recipient] = []
    recipients += _resolve_recipients("to", ptext(mapi.PR_DISPLAY_TO), headers, "To")
    recipients += _resolve_recipients("cc", ptext(mapi.PR_DISPLAY_CC), headers, "Cc")
    recipients += _resolve_recipients("bcc", ptext(mapi.PR_DISPLAY_BCC), headers, "Bcc")

    # Attachments metadata.
    attachments: List[AttachmentMeta] = []
    for ai in range(num_att):
        try:
            att = message.get_attachment(ai)
        except Exception:
            continue
        aprops = mapi.read_item_properties(att)
        name = (
            mapi.as_text(aprops.get(mapi.PR_ATTACH_LONG_FILENAME))
            or mapi.as_text(aprops.get(mapi.PR_ATTACH_FILENAME))
            or mapi.as_text(aprops.get(mapi.PR_ATTACH_DISPLAY_NAME))
        )
        size = _safe(att.get_size) or aprops.get(mapi.PR_ATTACH_SIZE) or 0
        try:
            size = int(size)
        except Exception:
            size = 0
        ext = mapi.as_text(aprops.get(mapi.PR_ATTACH_EXTENSION))
        if not ext and name and "." in name:
            ext = "." + name.rsplit(".", 1)[-1]
        attachments.append(
            AttachmentMeta(
                index=ai,
                name=name or f"attachment_{ai}",
                size=size,
                mime=mapi.as_text(aprops.get(mapi.PR_ATTACH_MIME_TAG)),
                extension=(ext or "").lower() or None,
                content_id=mapi.as_text(aprops.get(mapi.PR_ATTACH_CONTENT_ID)),
            )
        )

    # Human-readable MAPI property dump for the inspector.
    mapi_props: Dict[str, str] = {}
    for tag, value in props.items():
        name = mapi.TAG_NAMES.get(tag, f"0x{tag:04X}")
        text = mapi.as_text(value, codepage)
        if text is not None and len(text) > 2000:
            text = text[:2000] + " ...[truncated]"
        mapi_props[f"0x{tag:04X} {name}"] = text if text is not None else ""

    return ParsedMessage(
        pff_identifier=_safe(message.get_identifier) or 0,
        subject=subject,
        sender_name=sender_name,
        sender_email=sender_email,
        sender_smtp=sender_smtp,
        display_to=ptext(mapi.PR_DISPLAY_TO),
        display_cc=ptext(mapi.PR_DISPLAY_CC),
        display_bcc=ptext(mapi.PR_DISPLAY_BCC),
        submit_time=submit,
        delivery_time=delivery,
        creation_time=creation,
        modification_time=modif,
        message_class=ptext(mapi.PR_MESSAGE_CLASS) or "IPM.Note",
        importance=_as_int(p(mapi.PR_IMPORTANCE)),
        is_read=is_read,
        has_attachments=num_att > 0,
        num_attachments=num_att,
        size=_as_int(p(mapi.PR_MESSAGE_SIZE)) or 0,
        internet_message_id=ptext(mapi.PR_INTERNET_MESSAGE_ID),
        conversation_topic=_safe(message.get_conversation_topic) or ptext(mapi.PR_CONVERSATION_TOPIC),
        headers=headers,
        body_plain=body_plain,
        body_html=body_html,
        recipients=recipients,
        attachments=attachments,
        mapi_props=mapi_props,
    )


def read_attachment_bytes(message, index: int) -> bytes:
    """Read the raw bytes of the attachment at ``index`` on a message."""
    att = message.get_attachment(index)
    size = _safe(att.get_size) or 0
    try:
        att.seek_offset(0, os.SEEK_SET)
    except Exception:
        pass
    data = att.read_buffer(size) if size else b""
    return data or b""


def _decode_body(value, codepage: str = "cp1252") -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return mapi.decode_bytes(value, codepage)
    return str(value)


_META_CHARSET_RE = re.compile(rb'charset\s*=\s*["\']?\s*([A-Za-z0-9_\-]+)', re.IGNORECASE)


def _decode_html(value, codepage: str = "cp1252") -> Optional[str]:
    """Decode an HTML body, preferring its own declared <meta charset>."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    data = bytes(value)
    m = _META_CHARSET_RE.search(data[:4096])
    if m:
        enc = m.group(1).decode("ascii", "ignore").lower()
        enc = {"utf8": "utf-8", "latin1": "latin-1", "us-ascii": "ascii"}.get(enc, enc)
        try:
            return data.decode(enc)
        except Exception:
            pass
    return mapi.decode_bytes(data, codepage)


def _as_int(value) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except Exception:
        return None
