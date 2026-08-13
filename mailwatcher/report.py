"""Findings documentation, case reports and message export."""
from __future__ import annotations

import csv
import html
import io
import json
import time
from email.message import EmailMessage
from typing import List

from .database import CaseDB


def build_eml(msg: dict) -> bytes:
    """Reconstruct an RFC822 .eml from a stored message (best effort)."""
    em = EmailMessage()
    em["Subject"] = msg.get("subject") or ""
    frm = msg.get("sender_name") or ""
    smtp = msg.get("sender_smtp") or msg.get("sender_email") or ""
    em["From"] = f'"{frm}" <{smtp}>' if smtp else frm
    for kind, hdr in (("to", "To"), ("cc", "Cc"), ("bcc", "Bcc")):
        addrs = [r for r in msg.get("recipients", []) if r.get("kind") == kind]
        if addrs:
            em[hdr] = ", ".join(
                (f'"{r["name"]}" <{r["email"]}>' if r.get("name") and r.get("email")
                 else (r.get("email") or r.get("name") or "")) for r in addrs
            )
    if msg.get("delivery_time"):
        em["Date"] = msg["delivery_time"]
    if msg.get("internet_message_id"):
        em["Message-ID"] = msg["internet_message_id"]
    em["X-MailWatcher-Source"] = msg.get("source", {}).get("filename", "")
    em["X-MailWatcher-PST-SHA256"] = msg.get("source", {}).get("sha256", "")

    plain = msg.get("body_plain") or ""
    em.set_content(plain if plain else "(no plain text body)")
    if msg.get("body_html"):
        em.add_alternative(msg["body_html"], subtype="html")
    return em.as_bytes()


def findings_json(db: CaseDB) -> str:
    payload = {
        "case": db.all_meta(),
        "generated_at": _now(),
        "sources": db.list_sources(),
        "findings": db.list_findings(),
        "statistics": db.stats(),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def findings_csv(db: CaseDB) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Finding ID", "Severity", "Title", "Tags", "Author", "Created",
                "Message Subject", "Sender", "Message Date", "Source PST", "Note"])
    for f in db.list_findings():
        w.writerow([
            f.get("id"), f.get("severity"), f.get("title"), f.get("tags"),
            f.get("author"), f.get("created_at"), f.get("subject"),
            f.get("sender_smtp") or f.get("sender_name"), f.get("sort_time"),
            f.get("source_file"), (f.get("note") or "").replace("\n", " "),
        ])
    return buf.getvalue()


def case_report_html(db: CaseDB) -> str:
    meta = db.all_meta()
    stats = db.stats()
    sources = db.list_sources()
    findings = db.list_findings()

    def esc(x):
        return html.escape(str(x)) if x is not None else ""

    rows = []
    for f in findings:
        sev = (f.get("severity") or "info").lower()
        rows.append(f"""
        <div class="finding sev-{esc(sev)}">
          <div class="fhead">
            <span class="badge {esc(sev)}">{esc(sev.upper())}</span>
            <span class="ftitle">{esc(f.get('title') or '(untitled finding)')}</span>
            <span class="fmeta">#{esc(f.get('id'))} &middot; {esc(f.get('created_at'))} &middot; {esc(f.get('author') or 'investigator')}</span>
          </div>
          {('<div class="ftags">'+' '.join('<span class=tag>'+esc(t.strip())+'</span>' for t in (f.get('tags') or '').split(',') if t.strip())+'</div>') if f.get('tags') else ''}
          <div class="fnote">{esc(f.get('note') or '').replace(chr(10), '<br>')}</div>
          <table class="fref">
            <tr><td>Message</td><td>{esc(f.get('subject') or '—')}</td></tr>
            <tr><td>Sender</td><td>{esc(f.get('sender_smtp') or f.get('sender_name') or '—')}</td></tr>
            <tr><td>Date</td><td>{esc(f.get('sort_time') or '—')}</td></tr>
            <tr><td>Source PST</td><td>{esc(f.get('source_file') or '—')}</td></tr>
          </table>
        </div>""")

    src_rows = "".join(
        f"<tr><td>{esc(s['filename'])}</td><td class=mono>{esc(s.get('sha256'))}</td>"
        f"<td>{esc(s.get('message_count'))}</td><td>{esc(_fmt_size(s.get('size')))}</td>"
        f"<td>{esc(s.get('encryption'))}</td><td>{esc(s.get('added_at'))}</td></tr>"
        for s in sources
    )
    sender_rows = "".join(
        f"<tr><td>{esc(x['who'])}</td><td>{esc(x['n'])}</td></tr>" for x in stats["top_senders"]
    )

    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>MailWatcher Case Report — {esc(meta.get('case_name'))}</title>
<style>
 body{{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f6fb;color:#1b1f2a}}
 .wrap{{max-width:960px;margin:0 auto;padding:32px}}
 header{{background:#1f2a44;color:#fff;padding:28px 32px;border-radius:0 0 12px 12px}}
 h1{{margin:0;font-size:24px}} h2{{margin-top:34px;border-bottom:2px solid #dfe4ee;padding-bottom:6px}}
 .sub{{opacity:.8;margin-top:6px;font-size:14px}}
 .cards{{display:flex;gap:16px;flex-wrap:wrap;margin-top:20px}}
 .card{{background:#fff;border:1px solid #e2e6ef;border-radius:10px;padding:16px 20px;flex:1;min-width:150px}}
 .card .n{{font-size:26px;font-weight:700;color:#2b4a8b}} .card .l{{font-size:12px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em}}
 table{{border-collapse:collapse;width:100%;background:#fff;border-radius:8px;overflow:hidden}}
 th,td{{text-align:left;padding:8px 12px;border-bottom:1px solid #eef1f6;font-size:13px}}
 th{{background:#eef2f9}} .mono{{font-family:Consolas,monospace;font-size:11px;color:#555;word-break:break-all}}
 .finding{{background:#fff;border:1px solid #e2e6ef;border-left-width:5px;border-radius:8px;padding:14px 18px;margin:14px 0}}
 .finding.sev-critical{{border-left-color:#c0392b}} .finding.sev-high{{border-left-color:#e67e22}}
 .finding.sev-medium{{border-left-color:#f1c40f}} .finding.sev-info,.finding.sev-low{{border-left-color:#2980b9}}
 .fhead{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
 .ftitle{{font-weight:600;font-size:15px}} .fmeta{{color:#8a93a3;font-size:12px;margin-left:auto}}
 .badge{{font-size:11px;padding:2px 8px;border-radius:10px;color:#fff}}
 .badge.critical{{background:#c0392b}} .badge.high{{background:#e67e22}} .badge.medium{{background:#d4ac0d}}
 .badge.info,.badge.low{{background:#2980b9}}
 .ftags{{margin:8px 0}} .tag{{background:#eef2f9;border:1px solid #d6ddec;border-radius:10px;padding:1px 8px;font-size:11px;margin-right:5px}}
 .fnote{{margin:8px 0;font-size:14px;white-space:pre-wrap}}
 .fref td:first-child{{width:120px;color:#6b7280;font-size:12px}}
 footer{{text-align:center;color:#9aa3b2;font-size:12px;margin:40px 0}}
</style></head><body>
<header><div class="wrap" style="padding:0">
 <h1>&#128269; MailWatcher Case Report</h1>
 <div class="sub">Case: <b>{esc(meta.get('case_name') or 'Untitled')}</b> &middot;
   Investigator: {esc(meta.get('investigator') or '—')} &middot;
   Generated {esc(_now())} (UTC)</div>
</div></header>
<div class="wrap">
 <div class="cards">
   <div class="card"><div class="n">{stats['total_messages']}</div><div class="l">Messages</div></div>
   <div class="card"><div class="n">{stats['total_attachments']}</div><div class="l">Attachments</div></div>
   <div class="card"><div class="n">{len(sources)}</div><div class="l">PST Sources</div></div>
   <div class="card"><div class="n">{stats['total_findings']}</div><div class="l">Findings</div></div>
 </div>
 <p class="sub">Data range: {esc(stats.get('date_from') or '—')} → {esc(stats.get('date_to') or '—')}</p>

 <h2>Evidence sources (chain of custody)</h2>
 <table><tr><th>File</th><th>SHA-256</th><th>Messages</th><th>Size</th><th>Encryption</th><th>Ingested (UTC)</th></tr>{src_rows or '<tr><td colspan=6>None</td></tr>'}</table>

 <h2>Findings ({len(findings)})</h2>
 {''.join(rows) if rows else '<p>No findings recorded.</p>'}

 <h2>Top correspondents</h2>
 <table><tr><th>Address</th><th>Messages</th></tr>{sender_rows or '<tr><td colspan=2>—</td></tr>'}</table>

 <footer>Produced by MailWatcher — forensic PST reconstruction. Reading engine: libpff.</footer>
</div></body></html>"""


def _fmt_size(n):
    try:
        n = float(n)
    except Exception:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
