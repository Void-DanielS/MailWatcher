"""MAPI property tags and helpers for reading pypff record sets.

pypff exposes message/attachment metadata only partially through named
properties (subject, sender_name, ...). Everything else -- recipients,
SMTP addresses, message flags, internet message-id, etc. -- lives in the
underlying MAPI property table, reachable via record_sets/record_entry.

This module centralises the property-tag constants and a robust reader
that turns a pypff item's record set into a plain ``{tag: value}`` dict.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Dict

# --- MAPI property tag IDs (the 16-bit property identifier) -----------------
PR_SUBJECT = 0x0037
PR_NORMALIZED_SUBJECT = 0x0E1D
PR_MESSAGE_CLASS = 0x001A
PR_IMPORTANCE = 0x0017
PR_PRIORITY = 0x0026
PR_SENSITIVITY = 0x0036
PR_MESSAGE_FLAGS = 0x0E07
PR_MESSAGE_SIZE = 0x0E08

PR_SENDER_NAME = 0x0C1A
PR_SENDER_EMAIL_ADDRESS = 0x0C1F
PR_SENDER_SMTP_ADDRESS = 0x5D01
PR_SENDER_ADDRTYPE = 0x0C1E
PR_SENT_REPRESENTING_NAME = 0x0042
PR_SENT_REPRESENTING_EMAIL = 0x0065
PR_SENT_REPRESENTING_SMTP = 0x5D02

PR_DISPLAY_TO = 0x0E04
PR_DISPLAY_CC = 0x0E03
PR_DISPLAY_BCC = 0x0E02

PR_CLIENT_SUBMIT_TIME = 0x0039
PR_MESSAGE_DELIVERY_TIME = 0x0E06
PR_CREATION_TIME = 0x3007
PR_LAST_MODIFICATION_TIME = 0x3008

PR_BODY = 0x1000
PR_HTML = 0x1013
PR_RTF_COMPRESSED = 0x1009

PR_INTERNET_MESSAGE_ID = 0x1035
PR_IN_REPLY_TO_ID = 0x1042
PR_CONVERSATION_TOPIC = 0x0070
PR_CONVERSATION_INDEX = 0x0071
PR_TRANSPORT_HEADERS = 0x007D

PR_HASATTACH = 0x0E1B

# Recipient-table properties (found on recipient sub record sets)
PR_RECIPIENT_TYPE = 0x0C15  # 1=To 2=Cc 3=Bcc
PR_DISPLAY_NAME = 0x3001
PR_EMAIL_ADDRESS = 0x3003
PR_SMTP_ADDRESS = 0x39FE
PR_ADDRTYPE = 0x3002

# Attachment properties
PR_ATTACH_LONG_FILENAME = 0x3707
PR_ATTACH_FILENAME = 0x3704
PR_ATTACH_DISPLAY_NAME = 0x3001
PR_ATTACH_MIME_TAG = 0x370E
PR_ATTACH_SIZE = 0x0E20
PR_ATTACH_EXTENSION = 0x3703
PR_ATTACH_METHOD = 0x3705
PR_ATTACH_CONTENT_ID = 0x3712

# Human-readable names for the property inspector in the UI.
TAG_NAMES = {
    PR_SUBJECT: "PidTagSubject",
    PR_NORMALIZED_SUBJECT: "PidTagNormalizedSubject",
    PR_MESSAGE_CLASS: "PidTagMessageClass",
    PR_IMPORTANCE: "PidTagImportance",
    PR_PRIORITY: "PidTagPriority",
    PR_SENSITIVITY: "PidTagSensitivity",
    PR_MESSAGE_FLAGS: "PidTagMessageFlags",
    PR_MESSAGE_SIZE: "PidTagMessageSize",
    PR_SENDER_NAME: "PidTagSenderName",
    PR_SENDER_EMAIL_ADDRESS: "PidTagSenderEmailAddress",
    PR_SENDER_SMTP_ADDRESS: "PidTagSenderSmtpAddress",
    PR_SENDER_ADDRTYPE: "PidTagSenderAddressType",
    PR_SENT_REPRESENTING_NAME: "PidTagSentRepresentingName",
    PR_SENT_REPRESENTING_EMAIL: "PidTagSentRepresentingEmailAddress",
    PR_SENT_REPRESENTING_SMTP: "PidTagSentRepresentingSmtpAddress",
    PR_DISPLAY_TO: "PidTagDisplayTo",
    PR_DISPLAY_CC: "PidTagDisplayCc",
    PR_DISPLAY_BCC: "PidTagDisplayBcc",
    PR_CLIENT_SUBMIT_TIME: "PidTagClientSubmitTime",
    PR_MESSAGE_DELIVERY_TIME: "PidTagMessageDeliveryTime",
    PR_CREATION_TIME: "PidTagCreationTime",
    PR_LAST_MODIFICATION_TIME: "PidTagLastModificationTime",
    PR_BODY: "PidTagBody",
    PR_HTML: "PidTagHtml",
    PR_INTERNET_MESSAGE_ID: "PidTagInternetMessageId",
    PR_IN_REPLY_TO_ID: "PidTagInReplyToId",
    PR_CONVERSATION_TOPIC: "PidTagConversationTopic",
    PR_CONVERSATION_INDEX: "PidTagConversationIndex",
    PR_TRANSPORT_HEADERS: "PidTagTransportMessageHeaders",
    PR_HASATTACH: "PidTagHasAttachments",
    PR_RECIPIENT_TYPE: "PidTagRecipientType",
    PR_DISPLAY_NAME: "PidTagDisplayName",
    PR_EMAIL_ADDRESS: "PidTagEmailAddress",
    PR_SMTP_ADDRESS: "PidTagSmtpAddress",
    PR_ADDRTYPE: "PidTagAddressType",
    PR_ATTACH_LONG_FILENAME: "PidTagAttachLongFilename",
    PR_ATTACH_FILENAME: "PidTagAttachFilename",
    PR_ATTACH_MIME_TAG: "PidTagAttachMimeTag",
    PR_ATTACH_SIZE: "PidTagAttachSize",
    PR_ATTACH_EXTENSION: "PidTagAttachExtension",
    PR_ATTACH_CONTENT_ID: "PidTagAttachContentId",
}

# MAPI value-type identifiers
VT_SHORT = 0x0002
VT_LONG = 0x0003
VT_FLOAT = 0x0004
VT_DOUBLE = 0x0005
VT_BOOLEAN = 0x000B
VT_LONGLONG = 0x0014
VT_STRING_A = 0x001E
VT_STRING_W = 0x001F
VT_FILETIME = 0x0040
VT_BINARY = 0x0102

MSGFLAG_READ = 0x0001
MSGFLAG_UNSENT = 0x0008
MSGFLAG_HASATTACH = 0x0010


def decode_bytes(data: Any, codepage: str = "cp1252") -> Any:
    """Robustly decode a byte string to text, avoiding UTF-16 mojibake.

    The classic bug is decoding single-byte (Windows-1252) text as UTF-16,
    which turns ordinary Western text into Chinese-looking glyphs -- because
    UTF-16LE almost never raises. So we only use UTF-16 when the data really
    looks like it (BOM, or a high proportion of NUL bytes), and otherwise
    prefer UTF-8, then the mailbox's ANSI codepage, then Latin-1.
    """
    if not isinstance(data, (bytes, bytearray)):
        return data
    data = bytes(data)
    if not data:
        return ""

    # 1. Explicit byte-order marks are authoritative.
    if data[:3] == b"\xef\xbb\xbf":
        try:
            return data[3:].decode("utf-8")
        except Exception:
            pass
    if data[:2] == b"\xff\xfe":
        try:
            return data[2:].decode("utf-16-le")
        except Exception:
            pass
    if data[:2] == b"\xfe\xff":
        try:
            return data[2:].decode("utf-16-be")
        except Exception:
            pass

    # 2. Strict UTF-8 (covers the vast majority of modern content) -- but
    #    reject a "successful" decode that is really UTF-16 in disguise
    #    (Cyrillic/Greek UTF-16 bytes are all < 0x80, so UTF-8 accepts them
    #    and yields control-character soup).
    try:
        text = data.decode("utf-8")
        if not _looks_binary(text):
            return text
    except Exception:
        pass

    # 3. Decide whether this is really UTF-16 (the ONLY case where we must not
    #    fall back to a single-byte codepage). Two signals:
    #      a) a strong NUL-byte pattern (Latin text in UTF-16), or
    #      b) a detector that positively identifies UTF-16.
    if len(data) >= 4 and len(data) % 2 == 0:
        zeros = data.count(0)
        if zeros >= len(data) * 0.20:
            even_nul = data[0::2].count(0)
            odd_nul = data[1::2].count(0)
            enc = "utf-16-le" if odd_nul >= even_nul else "utf-16-be"
            try:
                return data.decode(enc)
            except Exception:
                pass
    # Detectors false-positive UTF-16 on short single-byte fragments (turning
    # Western text into CJK), so only accept a UTF-16 verdict for data long
    # enough to detect reliably.
    detected = _detect_encoding(data)
    if (detected and "utf" in detected.lower() and "16" in detected
            and len(data) >= 64 and len(data) % 2 == 0):
        try:
            return data.decode(detected)
        except Exception:
            pass

    # 4. Single-byte content: trust the mailbox's own ANSI codepage first
    #    (this is what stops Windows-1252 text turning into Chinese glyphs),
    #    then any non-UTF-16 codepage the detector suggests, then Latin-1.
    for enc in (codepage or "cp1252", "cp1252"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    if detected and "16" not in detected:
        try:
            return data.decode(detected)
        except Exception:
            pass
    return data.decode("latin-1", errors="replace")


def _looks_binary(text: str) -> bool:
    """True if text has a suspicious share of NUL/control chars (mis-decode)."""
    if not text:
        return False
    sample = text[:2000]
    ctrl = sum(1 for c in sample if c == "\x00" or (ord(c) < 32 and c not in "\t\n\r\f"))
    return ctrl > len(sample) * 0.05


def _detect_encoding(data: bytes) -> str | None:
    """Best-effort charset detection (samples large inputs for speed)."""
    try:
        from charset_normalizer import from_bytes
    except Exception:
        return None
    try:
        sample = data if len(data) <= 200_000 else data[:200_000]
        best = from_bytes(sample).best()
        return best.encoding if best is not None else None
    except Exception:
        return None


def _entry_value(entry) -> Any:
    """Best-effort conversion of a pypff record_entry to a Python value."""
    try:
        vtype = entry.get_value_type()
    except Exception:
        vtype = None

    try:
        if vtype in (VT_STRING_A, VT_STRING_W):
            return entry.get_data_as_string()
        if vtype in (VT_SHORT, VT_LONG, VT_LONGLONG):
            return entry.get_data_as_integer()
        if vtype == VT_BOOLEAN:
            return bool(entry.get_data_as_boolean())
        if vtype in (VT_FLOAT, VT_DOUBLE):
            return entry.get_data_as_floating_point()
        if vtype == VT_FILETIME:
            return entry.get_data_as_datetime()
        if vtype == VT_BINARY:
            return entry.get_data()  # raw bytes
    except Exception:
        pass

    # Fallbacks: try string, then integer, then raw bytes.
    for getter in (entry.get_data_as_string, entry.get_data_as_integer, entry.get_data):
        try:
            val = getter()
            if val is not None:
                return val
        except Exception:
            continue
    return None


def read_record_set(record_set) -> Dict[int, Any]:
    """Return a {property_tag_id: value} dict for one pypff record set."""
    out: Dict[int, Any] = {}
    try:
        n = record_set.get_number_of_entries()
    except Exception:
        return out
    for i in range(n):
        try:
            entry = record_set.get_entry(i)
            tag = entry.get_entry_type()
        except Exception:
            continue
        if tag in out:
            continue
        out[tag] = _entry_value(entry)
    return out


def read_item_properties(item) -> Dict[int, Any]:
    """Merge all record sets of a pypff item into a single property dict.

    The first record set holds the item's own MAPI properties; that is what
    we want for a message or attachment. Later record sets (recipients) are
    handled separately by :func:`iter_record_sets`.
    """
    props: Dict[int, Any] = {}
    try:
        count = item.get_number_of_record_sets()
    except Exception:
        return props
    if count:
        try:
            props = read_record_set(item.get_record_set(0))
        except Exception:
            props = {}
    return props


def iter_record_sets(item):
    """Yield ``(index, {tag: value})`` for every record set of an item."""
    try:
        count = item.get_number_of_record_sets()
    except Exception:
        return
    for i in range(count):
        try:
            yield i, read_record_set(item.get_record_set(i))
        except Exception:
            continue


def as_text(value: Any, codepage: str = "cp1252") -> str | None:
    """Coerce a property value to display text (decoding bytes robustly)."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        text = decode_bytes(value, codepage)
        if isinstance(text, str):
            return text.strip("\x00").strip()
        return bytes(value).hex()
    if isinstance(value, _dt.datetime):
        return value.isoformat()
    return str(value)
