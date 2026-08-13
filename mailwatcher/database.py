"""SQLite-backed case database for MailWatcher.

The database *is* the forensic case file: it stores the catalogue of
ingested PST sources (with hashes), the reconstructed folder tree, every
message and its recipients/attachments, an FTS5 full-text index for fast
search, and the investigator's findings/evidence log.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from typing import Any, Dict, Iterable, List, Optional

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    filename TEXT NOT NULL,
    sha256 TEXT,
    size INTEGER,
    encryption TEXT,
    store_name TEXT,
    added_at TEXT,
    message_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    pff_identifier INTEGER,
    parent_path TEXT,
    name TEXT,
    path TEXT,
    indices TEXT,          -- JSON array of sub-folder indices from root
    message_count INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_folders_source ON folders(source_id);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    folder_id INTEGER REFERENCES folders(id) ON DELETE CASCADE,
    folder_indices TEXT,
    msg_index INTEGER,     -- index within the folder (for re-fetching attachments)
    pff_identifier INTEGER,
    subject TEXT,
    sender_name TEXT,
    sender_email TEXT,
    sender_smtp TEXT,
    display_to TEXT,
    display_cc TEXT,
    display_bcc TEXT,
    submit_time TEXT,
    delivery_time TEXT,
    sort_time TEXT,        -- best available date, used for ordering
    creation_time TEXT,
    modification_time TEXT,
    message_class TEXT,
    importance INTEGER,
    is_read INTEGER,
    has_attachments INTEGER,
    num_attachments INTEGER,
    size INTEGER,
    internet_message_id TEXT,
    conversation_topic TEXT,
    headers TEXT,
    body_plain TEXT,
    body_html TEXT,
    mapi_props TEXT        -- JSON dict
);
CREATE INDEX IF NOT EXISTS idx_messages_folder ON messages(folder_id);
CREATE INDEX IF NOT EXISTS idx_messages_source ON messages(source_id);
CREATE INDEX IF NOT EXISTS idx_messages_sort ON messages(sort_time);
CREATE INDEX IF NOT EXISTS idx_messages_sender ON messages(sender_smtp);

CREATE TABLE IF NOT EXISTS recipients (
    id INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    kind TEXT,
    name TEXT,
    email TEXT
);
CREATE INDEX IF NOT EXISTS idx_recipients_message ON recipients(message_id);
CREATE INDEX IF NOT EXISTS idx_recipients_email ON recipients(email);

CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    att_index INTEGER,
    name TEXT,
    size INTEGER,
    mime TEXT,
    extension TEXT,
    sha256 TEXT,
    stored_path TEXT,
    content_id TEXT,
    text_content TEXT       -- extracted searchable text (docx/xlsx/pdf/...)
);
CREATE INDEX IF NOT EXISTS idx_attachments_message ON attachments(message_id);
CREATE INDEX IF NOT EXISTS idx_attachments_ext ON attachments(extension);

CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY,
    message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    attachment_id INTEGER REFERENCES attachments(id) ON DELETE SET NULL,
    title TEXT,
    note TEXT,
    tags TEXT,
    severity TEXT,
    author TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_findings_message ON findings(message_id);

CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    subject, body, participants, attach_text,
    content='',
    tokenize='unicode61'
);
"""

FTS_COLUMNS = ("subject", "body", "participants", "attach_text")


class CaseDB:
    """Thread-safe wrapper over a single SQLite connection."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            # WAL + relaxed sync: much faster bulk inserts, still crash-safe.
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA cache_size=-16000")  # ~16 MB page cache
            self._conn.commit()
        self.migrate()
        if self.get_meta("created_at") is None:
            self.set_meta("created_at", _now())
            self.set_meta("case_name", os.path.splitext(os.path.basename(path))[0])
            self.set_meta("investigator", "")

    # -- schema migration --------------------------------------------------
    def migrate(self):
        """Bring an older case database up to the current schema in place."""
        with self._lock:
            cols = [r["name"] for r in self._conn.execute("PRAGMA table_info(attachments)")]
            if "text_content" not in cols:
                self._conn.execute("ALTER TABLE attachments ADD COLUMN text_content TEXT")
                self._conn.commit()
            fts_cols = [r["name"] for r in self._conn.execute("PRAGMA table_info(messages_fts)")]
        if "attach_text" not in fts_cols:
            # Older FTS lacked the attachment-text column: rebuild it.
            self.rebuild_fts()

    def rebuild_fts(self):
        """Drop and repopulate the full-text index from the current tables."""
        with self._lock:
            self._conn.execute("DROP TABLE IF EXISTS messages_fts")
            self._conn.execute(
                "CREATE VIRTUAL TABLE messages_fts USING fts5("
                "subject, body, participants, attach_text, content='', tokenize='unicode61')"
            )
            self._conn.execute(
                """INSERT INTO messages_fts(rowid, subject, body, participants, attach_text)
                   SELECT m.id,
                     COALESCE(m.subject,''),
                     COALESCE(m.body_plain,''),
                     TRIM(COALESCE(m.sender_name,'')||' '||COALESCE(m.sender_smtp,'')||' '||
                          COALESCE(m.sender_email,'')||' '||COALESCE(m.display_to,'')||' '||
                          COALESCE(m.display_cc,'')||' '||
                          COALESCE((SELECT group_concat(COALESCE(r.name,'')||' '||COALESCE(r.email,''),' ')
                                    FROM recipients r WHERE r.message_id=m.id),'')),
                     COALESCE((SELECT group_concat(a.text_content,' ')
                               FROM attachments a
                               WHERE a.message_id=m.id AND a.text_content IS NOT NULL AND a.text_content!=''),'')
                   FROM messages m"""
            )
            self._conn.commit()

    # -- meta --------------------------------------------------------------
    def get_meta(self, key: str) -> Optional[str]:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row["value"] if row else None

    def set_meta(self, key: str, value: str):
        with self._lock:
            self._conn.execute(
                "INSERT INTO meta(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self._conn.commit()

    def all_meta(self) -> Dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key,value FROM meta").fetchall()
        return {r["key"]: r["value"] for r in rows}

    # -- sources -----------------------------------------------------------
    def add_source(self, **kw) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO sources(path,filename,sha256,size,encryption,store_name,added_at,status) "
                "VALUES(:path,:filename,:sha256,:size,:encryption,:store_name,:added_at,:status)",
                {
                    "path": kw["path"],
                    "filename": kw["filename"],
                    "sha256": kw.get("sha256"),
                    "size": kw.get("size"),
                    "encryption": kw.get("encryption"),
                    "store_name": kw.get("store_name"),
                    "added_at": _now(),
                    "status": kw.get("status", "indexing"),
                },
            )
            self._conn.commit()
            return cur.lastrowid

    def source_by_hash(self, sha: str) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute("SELECT * FROM sources WHERE sha256=?", (sha,)).fetchone()

    def update_source(self, source_id: int, **kw):
        if not kw:
            return
        cols = ", ".join(f"{k}=?" for k in kw)
        with self._lock:
            self._conn.execute(f"UPDATE sources SET {cols} WHERE id=?", (*kw.values(), source_id))
            self._conn.commit()

    def list_sources(self) -> List[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def delete_source(self, source_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM sources WHERE id=?", (source_id,))
            self._conn.commit()

    # -- folders -----------------------------------------------------------
    def add_folder(self, **kw) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO folders(source_id,pff_identifier,parent_path,name,path,indices,message_count) "
                "VALUES(:source_id,:pff_identifier,:parent_path,:name,:path,:indices,:message_count)",
                kw,
            )
            self._conn.commit()
            return cur.lastrowid

    def folders_for_source(self, source_id: int) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT f.*, "
                "(SELECT COUNT(*) FROM messages m WHERE m.folder_id=f.id) AS actual_count "
                "FROM folders f WHERE source_id=? ORDER BY path",
                (source_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # -- messages ----------------------------------------------------------
    def add_message(self, msg: dict, recipients: Iterable[dict], attachments: Iterable[dict]) -> int:
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO messages(
                    source_id, folder_id, folder_indices, msg_index, pff_identifier,
                    subject, sender_name, sender_email, sender_smtp,
                    display_to, display_cc, display_bcc,
                    submit_time, delivery_time, sort_time, creation_time, modification_time,
                    message_class, importance, is_read, has_attachments, num_attachments,
                    size, internet_message_id, conversation_topic, headers,
                    body_plain, body_html, mapi_props
                ) VALUES(
                    :source_id, :folder_id, :folder_indices, :msg_index, :pff_identifier,
                    :subject, :sender_name, :sender_email, :sender_smtp,
                    :display_to, :display_cc, :display_bcc,
                    :submit_time, :delivery_time, :sort_time, :creation_time, :modification_time,
                    :message_class, :importance, :is_read, :has_attachments, :num_attachments,
                    :size, :internet_message_id, :conversation_topic, :headers,
                    :body_plain, :body_html, :mapi_props
                )""",
                msg,
            )
            mid = cur.lastrowid
            rec_rows = [(mid, r.get("kind"), r.get("name"), r.get("email")) for r in recipients]
            if rec_rows:
                self._conn.executemany(
                    "INSERT INTO recipients(message_id,kind,name,email) VALUES(?,?,?,?)", rec_rows
                )
            attachments = list(attachments)
            att_rows = [
                (
                    mid, a.get("att_index"), a.get("name"), a.get("size"), a.get("mime"),
                    a.get("extension"), a.get("sha256"), a.get("stored_path"), a.get("content_id"),
                    a.get("text_content"),
                )
                for a in attachments
            ]
            if att_rows:
                self._conn.executemany(
                    "INSERT INTO attachments(message_id,att_index,name,size,mime,extension,sha256,stored_path,content_id,text_content) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    att_rows,
                )
            # FTS row (rowid tied to message id).
            participants = " ".join(
                filter(None, [
                    msg.get("sender_name"), msg.get("sender_smtp"), msg.get("sender_email"),
                    msg.get("display_to"), msg.get("display_cc"),
                    " ".join(filter(None, [r.get("email") or r.get("name") for r in recipients])),
                ])
            )
            attach_text = " ".join(a.get("text_content") or "" for a in attachments).strip()
            self._conn.execute(
                "INSERT INTO messages_fts(rowid, subject, body, participants, attach_text) VALUES(?,?,?,?,?)",
                (mid, msg.get("subject") or "", msg.get("body_plain") or "", participants, attach_text),
            )
            return mid

    def commit(self):
        with self._lock:
            self._conn.commit()

    # -- querying ----------------------------------------------------------
    def search_messages(self, filters: dict, limit: int = 200, offset: int = 0,
                        order: str = "sort_time", direction: str = "desc") -> Dict[str, Any]:
        where, params, joins = self._build_where(filters)
        order_col = {
            "sort_time": "m.sort_time", "subject": "m.subject",
            "sender": "m.sender_name", "size": "m.size",
        }.get(order, "m.sort_time")
        direction = "ASC" if str(direction).lower() == "asc" else "DESC"
        base = f"FROM messages m {joins} WHERE {where}"
        with self._lock:
            total = self._conn.execute(f"SELECT COUNT(DISTINCT m.id) AS c {base}", params).fetchone()["c"]
            rows = self._conn.execute(
                f"SELECT DISTINCT m.id, m.subject, m.sender_name, m.sender_smtp, m.sender_email, "
                f"m.display_to, m.sort_time, m.submit_time, m.delivery_time, m.size, m.is_read, "
                f"m.has_attachments, m.num_attachments, m.message_class, m.importance, "
                f"m.folder_id, m.source_id, "
                f"(SELECT COUNT(*) FROM findings fx WHERE fx.message_id=m.id) AS finding_count "
                f"{base} ORDER BY {order_col} {direction}, m.id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
        return {"total": total, "messages": [dict(r) for r in rows]}

    def _build_where(self, f: dict):
        clauses = ["1=1"]
        params: List[Any] = []
        joins = ""
        if f.get("source_id"):
            clauses.append("m.source_id=?")
            params.append(int(f["source_id"]))
        if f.get("folder_id"):
            clauses.append("m.folder_id=?")
            params.append(int(f["folder_id"]))
        # -- text search: exact vs approximate, include-all / include-any / exclude
        exact = f.get("exact") in (True, "true", 1, "1")
        inc_text = ((f.get("q") or "") + " " + (f.get("text_all") or "")).strip()
        all_exprs, all_literals = _include_build(inc_text, exact)
        any_exprs, _ = _collect_exprs(f.get("text_any"), exact)
        none_exprs, _ = _collect_exprs(f.get("text_none"), exact)
        match_parts = list(all_exprs)
        if any_exprs:
            match_parts.append("(" + " OR ".join(any_exprs) + ")")
        if match_parts:
            joins += " JOIN messages_fts fts ON fts.rowid=m.id"
            clauses.append("messages_fts MATCH ?")
            params.append(" ".join(match_parts))
        if none_exprs:  # exclude via an independent NOT-IN subquery (works standalone)
            clauses.append("m.id NOT IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)")
            params.append(" OR ".join(none_exprs))
        # Literal verification for punctuated tokens (e.g. "90.123") so the exact
        # separator is required, not just adjacency. The FTS phrase above already
        # narrows to candidates via the index, so this LIKE only scans few rows.
        for lit in all_literals:
            esc = lit.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{esc}%"
            clauses.append(
                "(m.subject LIKE ? ESCAPE '\\' OR m.body_plain LIKE ? ESCAPE '\\' "
                "OR EXISTS(SELECT 1 FROM attachments ax WHERE ax.message_id=m.id "
                "AND ax.text_content LIKE ? ESCAPE '\\'))")
            params += [like, like, like]
        # -- sender domain filter (is / is not)
        domain = (f.get("domain") or "").strip().lower().lstrip("@")
        if domain:
            addr = "lower(COALESCE(m.sender_smtp, m.sender_email, ''))"
            cond = f"({addr} LIKE '%@' || ? OR {addr} LIKE '%.' || ?)"
            if (f.get("domain_mode") or "is") == "is_not":
                clauses.append("NOT " + cond)
            else:
                clauses.append(cond)
            params += [domain, domain]
        if f.get("sender"):
            clauses.append("(m.sender_name LIKE ? OR m.sender_smtp LIKE ? OR m.sender_email LIKE ?)")
            like = f"%{f['sender']}%"
            params += [like, like, like]
        if f.get("recipient"):
            joins += " JOIN recipients r ON r.message_id=m.id"
            clauses.append("(r.name LIKE ? OR r.email LIKE ?)")
            like = f"%{f['recipient']}%"
            params += [like, like]
        if f.get("date_from"):
            clauses.append("m.sort_time >= ?")
            params.append(f["date_from"])
        if f.get("date_to"):
            clauses.append("m.sort_time <= ?")
            params.append(f["date_to"] + "T23:59:59" if len(f["date_to"]) == 10 else f["date_to"])
        if f.get("has_attachments") in (True, "true", 1, "1"):
            clauses.append("m.has_attachments=1")
        if f.get("unread_only") in (True, "true", 1, "1"):
            clauses.append("m.is_read=0")
        if f.get("message_class"):
            clauses.append("m.message_class LIKE ?")
            params.append(f"%{f['message_class']}%")
        if f.get("size_min"):
            clauses.append("m.size >= ?")
            params.append(int(f["size_min"]))
        if f.get("size_max"):
            clauses.append("m.size <= ?")
            params.append(int(f["size_max"]))
        if f.get("attachment_ext"):
            joins += " JOIN attachments a ON a.message_id=m.id"
            clauses.append("a.extension = ?")
            ext = f["attachment_ext"].lower()
            params.append(ext if ext.startswith(".") else "." + ext)
        if f.get("flagged_only") in (True, "true", 1, "1"):
            clauses.append("EXISTS(SELECT 1 FROM findings fx WHERE fx.message_id=m.id)")
        return " AND ".join(clauses), params, joins

    def get_message(self, message_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM messages WHERE id=?", (message_id,)).fetchone()
            if not row:
                return None
            msg = dict(row)
            msg["recipients"] = [dict(r) for r in self._conn.execute(
                "SELECT kind,name,email FROM recipients WHERE message_id=? ORDER BY id", (message_id,)
            ).fetchall()]
            msg["attachments"] = [dict(r) for r in self._conn.execute(
                "SELECT id,att_index,name,size,mime,extension,sha256,stored_path,content_id, "
                "(text_content IS NOT NULL AND text_content!='') AS has_text "
                "FROM attachments WHERE message_id=? ORDER BY att_index", (message_id,)
            ).fetchall()]
            msg["findings"] = [dict(r) for r in self._conn.execute(
                "SELECT * FROM findings WHERE message_id=? ORDER BY id DESC", (message_id,)
            ).fetchall()]
            src = self._conn.execute("SELECT filename,path,sha256 FROM sources WHERE id=?",
                                     (msg["source_id"],)).fetchone()
            msg["source"] = dict(src) if src else {}
        if msg.get("mapi_props"):
            try:
                msg["mapi_props"] = json.loads(msg["mapi_props"])
            except Exception:
                msg["mapi_props"] = {}
        return msg

    def get_attachment(self, attachment_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT a.*, m.folder_indices, m.msg_index, m.source_id, m.subject "
                "FROM attachments a JOIN messages m ON m.id=a.message_id WHERE a.id=?",
                (attachment_id,),
            ).fetchone()
        return dict(row) if row else None

    # -- repair / re-decode helpers ---------------------------------------
    def messages_for_source(self, source_id: int) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, folder_indices, msg_index FROM messages WHERE source_id=? ORDER BY id",
                (source_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_message_fields(self, message_id: int, fields: dict):
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._lock:
            self._conn.execute(f"UPDATE messages SET {cols} WHERE id=?",
                               (*fields.values(), message_id))

    def replace_recipients(self, message_id: int, recipients):
        with self._lock:
            self._conn.execute("DELETE FROM recipients WHERE message_id=?", (message_id,))
            rows = [(message_id, r.get("kind"), r.get("name"), r.get("email")) for r in recipients]
            if rows:
                self._conn.executemany(
                    "INSERT INTO recipients(message_id,kind,name,email) VALUES(?,?,?,?)", rows)

    def attachments_missing_text(self) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, stored_path, extension FROM attachments "
                "WHERE stored_path IS NOT NULL AND (text_content IS NULL OR text_content='')"
            ).fetchall()
        return [dict(r) for r in rows]

    def set_attachment_text(self, attachment_id: int, text: str):
        with self._lock:
            self._conn.execute("UPDATE attachments SET text_content=? WHERE id=?",
                               (text, attachment_id))

    def wal_checkpoint(self):
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass

    # -- findings ----------------------------------------------------------
    def add_finding(self, **kw) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO findings(message_id,attachment_id,title,note,tags,severity,author,created_at) "
                "VALUES(:message_id,:attachment_id,:title,:note,:tags,:severity,:author,:created_at)",
                {
                    "message_id": kw.get("message_id"),
                    "attachment_id": kw.get("attachment_id"),
                    "title": kw.get("title"),
                    "note": kw.get("note"),
                    "tags": kw.get("tags"),
                    "severity": kw.get("severity", "info"),
                    "author": kw.get("author", ""),
                    "created_at": _now(),
                },
            )
            self._conn.commit()
            return cur.lastrowid

    def list_findings(self) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT fnd.*, m.subject, m.sender_name, m.sender_smtp, m.sort_time, "
                "s.filename AS source_file "
                "FROM findings fnd "
                "LEFT JOIN messages m ON m.id=fnd.message_id "
                "LEFT JOIN sources s ON s.id=m.source_id "
                "ORDER BY fnd.id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_finding(self, finding_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM findings WHERE id=?", (finding_id,))
            self._conn.commit()

    # -- stats -------------------------------------------------------------
    def stats(self) -> Dict[str, Any]:
        with self._lock:
            c = self._conn.execute
            total_msgs = c("SELECT COUNT(*) AS n FROM messages").fetchone()["n"]
            total_att = c("SELECT COUNT(*) AS n FROM attachments").fetchone()["n"]
            total_findings = c("SELECT COUNT(*) AS n FROM findings").fetchone()["n"]
            with_att = c("SELECT COUNT(*) AS n FROM messages WHERE has_attachments=1").fetchone()["n"]
            date_span = c("SELECT MIN(sort_time) AS lo, MAX(sort_time) AS hi FROM messages "
                          "WHERE sort_time IS NOT NULL AND sort_time!=''").fetchone()
            top_senders = [dict(r) for r in c(
                "SELECT COALESCE(NULLIF(sender_smtp,''), sender_name) AS who, COUNT(*) AS n "
                "FROM messages WHERE who IS NOT NULL AND who!='' "
                "GROUP BY who ORDER BY n DESC LIMIT 10").fetchall()]
            classes = [dict(r) for r in c(
                "SELECT message_class AS cls, COUNT(*) AS n FROM messages "
                "GROUP BY message_class ORDER BY n DESC LIMIT 10").fetchall()]
            ext = [dict(r) for r in c(
                "SELECT extension AS ext, COUNT(*) AS n FROM attachments "
                "WHERE extension IS NOT NULL GROUP BY extension ORDER BY n DESC LIMIT 12").fetchall()]
        return {
            "total_messages": total_msgs,
            "total_attachments": total_att,
            "messages_with_attachments": with_att,
            "total_findings": total_findings,
            "date_from": date_span["lo"] if date_span else None,
            "date_to": date_span["hi"] if date_span else None,
            "top_senders": top_senders,
            "message_classes": classes,
            "attachment_types": ext,
        }

    def close(self):
        with self._lock:
            self._conn.close()


def _terms(q) -> List[str]:
    """Alphanumeric search terms from user text (numbers included, punctuation
    treated as a separator to match how content is tokenized)."""
    return re.findall(r"[^\W_]+", (q or ""), flags=re.UNICODE)


def _fts_token_expr(word: str, exact: bool):
    """Turn one whitespace-delimited token into an FTS5 expression.

    A token that contains inner punctuation (e.g. a number like ``20.912`` or
    ``300-555-1234``) is split by the tokenizer into several parts; to match it
    *exactly* we search those parts as an adjacent PHRASE ("20 912"), which is
    how the content was indexed. A plain single token is matched whole (exact)
    or as a prefix (approximate).
    """
    subs = re.findall(r"[^\W_]+", word, flags=re.UNICODE)
    if not subs:
        return None
    if len(subs) == 1:
        return subs[0] if exact else subs[0] + "*"
    return '"' + " ".join(subs) + '"'   # exact adjacency phrase


def _fts_exprs(text, exact: bool) -> List[str]:
    out = []
    for word in (text or "").split():
        e = _fts_token_expr(word, exact)
        if e:
            out.append(e)
    return out


def _collect_exprs(text, exact: bool):
    """Return (fts_expressions, literal_tokens).

    ``literal_tokens`` are the whitespace tokens that contained inner
    punctuation (e.g. ``90.123``); those are verified literally against the
    stored text so the exact separator (the dot) is required.
    """
    exprs, literals = [], []
    for word in (text or "").split():
        subs = re.findall(r"[^\W_]+", word, flags=re.UNICODE)
        if not subs:
            continue
        if len(subs) == 1:
            exprs.append(subs[0] if exact else subs[0] + "*")
        else:
            exprs.append('"' + " ".join(subs) + '"')
            literals.append(word)
    return exprs, literals


def _include_build(text: str, exact: bool):
    """Build the FTS expressions and literal checks for the include text.

    Exact mode matches the WHOLE query as one literal string -- spaces and
    punctuation included (e.g. ``Hi, how are you doing?`` matches only that
    exact text). A single FTS phrase of the query's tokens narrows candidates
    via the index, then a literal LIKE enforces the exact separators/spacing.
    Approximate mode keeps per-token prefix matching (with punctuated numbers
    still verified literally so ``90.123`` needs its dot).
    """
    text = (text or "").strip()
    if not text:
        return [], []
    if exact:
        subs = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
        exprs = ['"' + " ".join(subs) + '"'] if subs else []
        return exprs, [text]
    return _collect_exprs(text, False)


def _fts_query(q: str) -> str:
    """Turn user text into a safe FTS5 MATCH query (prefix match per term).

    Only alphanumeric runs are used as terms; punctuation such as '.', '-'
    and ',' (common in numbers like ``1.000.000`` or ``300-555-1234``) is
    treated as a separator -- exactly how the unicode61 tokenizer indexes the
    content -- so numbers are searchable and no FTS5 operator (e.g. a leading
    '-' meaning NOT) can leak in and cause a syntax error.
    """
    terms = [run + "*" for run in re.findall(r"[^\W_]+", q or "", flags=re.UNICODE)]
    return " ".join(terms)  # empty string means "no text constraint"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
