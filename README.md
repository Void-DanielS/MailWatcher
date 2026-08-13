# MailWatcher

Forensic PST reconstruction and analysis tool. Load one or more Outlook
`.pst`/`.ost` files and browse them like the original mailbox, with an
Outlook‑style interface, deep search/filtering, document text search,
previews, evidence logging, and a PST triage/culling workflow.

**Reading engine:** [libpff](https://github.com/libyal/libpff) via `pypff`.
Everything is a single self‑contained Windows executable.

---

## Running it

Launch the executable — nothing to install:

```
dist\MailWatcher.exe
```

A desktop window opens (rendered with the built‑in Windows Edge WebView2).
**No case is opened automatically** — you choose what to load each session:

- **Open case (.db)** — open an existing MailWatcher case database.
- **New case from PST / ZIP** — pick where to save a new case `.db`, then load
  `.pst` / `.ost` files, or `.zip` archives that contain PSTs.
- **Filter / triage PSTs** — cull a set of PSTs by criteria (see below).

> Requires the Microsoft Edge WebView2 runtime, which ships with Windows 11.
> If a native window can't start, MailWatcher falls back to the default browser.

### Where case data lives
A case is a single **SQLite `.db`** you choose the location of, plus an
`attachments\` folder beside it. Nothing is written to a hidden default
location and nothing is opened on startup, so launching the app never exposes
previously loaded evidence.

---

## Features

**Loading** — `.pst` / `.ost` files, or `.zip` archives containing PSTs.
Archives are read‑only (never modified); PSTs inside are streamed out safely
(zip‑slip protected, size‑capped) and de‑duplicated by hash. Ingestion runs
through a single serialized worker queue to stay crash‑safe under load.

**Reconstruction** — full folder tree per PST, message list, and a reading
pane that renders the original HTML body, plain‑text body, recipients,
attachments, raw internet headers, and the complete MAPI property table.
Strong text decoding (UTF‑8 / UTF‑16 / code pages) avoids mojibake.

**Search & filter**
- Full‑text search across subject, body, participants **and document text**.
- **Exact vs approximate**: approximate is prefix matching; *Exact matches
  only* matches the whole query literally — spaces and punctuation included
  (e.g. `Hi, how are you doing?` or a number like `90.123` with the dot).
- **Include (all / any) / Exclude (none)** text filters.
- **Sender domain** filter with *from this domain* / *not from this domain*.
- Date range, attachment type, message class, size, has‑attachments,
  unread‑only, flagged‑only, per‑PST/folder.
- Matches are **highlighted** in message bodies and document previews, with
  next/previous match navigation.

**Document search & preview** — text inside `.docx / .xlsx / .pptx`, PDFs and
plain‑text files is indexed, so you can search words *and* numbers inside
attachments. Preview images inline, PDFs in the Edge viewer, and Office/text
documents as highlighted text.

**Forensics**
- Every ingested PST is SHA‑256 hashed and recorded (chain of custody).
- Every attachment is extracted and individually SHA‑256 hashed.
- Flag any message or attachment as a **finding** with severity, tags and
  analyst notes; export a **case report** (HTML) or findings as CSV / JSON.
- Export a message as `.eml`, save any attachment, or export the case `.db`.

**PST triage / culling** — point at folders, ZIPs and/or PSTs, generate an
**inventory CSV** (paths, sizes, message counts, date ranges) to gauge volume,
then filter at the file level by date/sender/recipient/keyword. A PST is
**Filtered** (responsive) if ≥1 message matches, **Unfiltered** only if every
message was read and none matched, and **Review** if unreadable or not fully
verifiable — never silently excluded. Both populations plus Review are kept,
with per‑category manifests.

**Dashboard** — message/attachment counts, date span, top correspondents,
attachment‑type and message‑class breakdowns.

**UI** — minimalist, icon‑based, light/dark themes, colorblind‑safe palette.

---

## Building from source

```
python -m venv .venv
.venv\Scripts\pip install libpff-python flask waitress pywebview pyinstaller ^
    pdfminer.six charset-normalizer pillow
.venv\Scripts\python make_logo.py                 # generate the app icon
.venv\Scripts\python -m PyInstaller --noconfirm --clean MailWatcher.spec
```

`libpff-python` compiles from source and needs the MSVC C++ build tools
(Visual Studio). The resulting `dist\MailWatcher.exe` is self‑contained.

Validate a build headlessly against any PST of your own:

```
dist\MailWatcher.exe --selftest path\to\your.pst
```

### Layout
```
MailWatcher.py        entry point (server thread + native window)
MailWatcher.spec      PyInstaller build spec
make_logo.py          generates assets/MailWatcher.ico
mailwatcher/          engine package
  mapi.py             MAPI property tags + robust decoding
  pst_engine.py       libpff/pypff walking + message parsing
  database.py         SQLite case DB + FTS5 search
  ingest.py           PST/ZIP -> database pipeline (hash + extract + index)
  textextract.py      docx/xlsx/pptx/pdf/text extraction
  pst_filter.py       PST triage / culling (inventory + classify)
  repair.py           in-place re-decode / re-index of an existing case
  report.py           .eml / findings / case-report generation
  win_dialog.py       native Windows file dialogs (open/save/folder)
  server.py           Flask API + static server
web/                  front-end (HTML/CSS/JS)
```

---

## Notes

- No user data or sample corpora are included in this repository. Bring your
  own PST files to test with.
- The executable bundles only the application code and web assets — never any
  case data.
