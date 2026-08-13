/* MailWatcher — PST triage / filtering wizard.
   Uses globals from app.js: POST, API, $, showModal, closeModal, toast,
   setIcons, esc, fmtSize, setStatus. */
"use strict";

const triage = { inputs: [], invJob: null, rows: [], totalSize: 0 };

function tShow(html) { const b = document.getElementById("modalBox"); b.className = "modal wide"; b.innerHTML = html; document.getElementById("modalHost").removeAttribute("hidden"); setIcons(b); }

function openTriage() {
  triage.inputs = []; triage.invJob = null; triage.rows = []; triage.totalSize = 0;
  renderInputs();
}

function renderInputs() {
  const list = triage.inputs.length
    ? triage.inputs.map((p, i) => `<div class="att"><span class="aicon" data-icon="${/\.zip$/i.test(p) ? "zip" : (/\.(pst|ost)$/i.test(p) ? "mail" : "folder")}"></span><span class="aname">${esc(p)}</span><button class="ghost" onclick="tRemoveInput(${i})"><span data-icon="close"></span></button></div>`).join("")
    : '<p class="muted" style="color:var(--muted)">No inputs yet. Add folders, ZIP archives, or PST files that contain the PSTs to triage.</p>';
  tShow(`<h3><span data-icon="funnel"></span> Filter / triage PSTs — 1. Select inputs</h3>
    <p class="muted" style="color:var(--muted);margin:0 0 12px">Inputs may be folders (scanned recursively), ZIP archives, or individual PST/OST files.</p>
    <div style="display:flex;gap:8px;margin-bottom:12px">
      <button class="ghost" onclick="tAddFiles()"><span data-icon="plus"></span> Add files (PST/ZIP)</button>
      <button class="ghost" onclick="tAddFolder()"><span data-icon="folder"></span> Add folder</button>
    </div>
    <div style="max-height:34vh;overflow:auto">${list}</div>
    <div class="mactions">
      <button class="ghost" onclick="closeModal()">Cancel</button>
      <button class="btn-accent" ${triage.inputs.length ? "" : "disabled"} onclick="tRunInventory()"><span data-icon="report"></span> Generate inventory</button>
    </div>`);
}
window.tRemoveInput = i => { triage.inputs.splice(i, 1); renderInputs(); };
async function tAddFiles() { const r = await POST("/api/triage/pick", { mode: "files" }); (r.paths || []).forEach(p => { if (!triage.inputs.includes(p)) triage.inputs.push(p); }); renderInputs(); }
async function tAddFolder() { const r = await POST("/api/triage/pick", { mode: "folder" }); (r.paths || []).forEach(p => { if (p && !triage.inputs.includes(p)) triage.inputs.push(p); }); renderInputs(); }

async function tRunInventory() {
  tShow(`<h3><span data-icon="report"></span> Building inventory…</h3><p><span class="spinner"></span> <span id="tInvProg">Enumerating PSTs…</span></p>`);
  try {
    const r = await POST("/api/triage/inventory", { inputs: triage.inputs });
    triage.invJob = r.job_id; tPollInventory();
  } catch (e) { tShow(`<h3>Inventory failed</h3><p>${esc(e.message)}</p><div class="mactions"><button class="btn-accent" onclick="renderInputs()">Back</button></div>`); }
}
async function tPollInventory() {
  const st = await API("/api/triage/job/" + triage.invJob);
  if (st.state === "error") return tShow(`<h3>Inventory failed</h3><p>${esc(st.error)}</p><div class="mactions"><button class="btn-accent" onclick="renderInputs()">Back</button></div>`);
  if (st.state !== "done") {
    const p = document.getElementById("tInvProg");
    if (p) p.textContent = st.state === "reading" ? `Reading ${st.processed}/${st.total} PSTs…` : "Enumerating PSTs…";
    return setTimeout(tPollInventory, 700);
  }
  triage.rows = st.rows || []; triage.totalSize = st.total_size || 0; renderInventory();
}

function renderInventory() {
  const rows = triage.rows.map(r => `<tr>
      <td>${esc(r.filename)}</td><td style="text-align:right">${fmtSize(r.size)}</td>
      <td style="text-align:right">${r.message_count == null ? "—" : r.message_count}</td>
      <td>${r.date_min ? esc((r.date_min || "").slice(0, 10)) + " → " + esc((r.date_max || "").slice(0, 10)) : "—"}</td>
      <td>${r.status === "readable" ? '<span style="color:var(--sev-low)">readable</span>' : '<span style="color:var(--sev-high)">' + esc(r.status) + "</span>"}</td></tr>`).join("");
  const totalMsgs = triage.rows.reduce((a, r) => a + (r.message_count || 0), 0);
  tShow(`<h3><span data-icon="report"></span> Inventory — 2. Review &amp; set criteria</h3>
    <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:8px">
      <div class="chip">PSTs: <b>${triage.rows.length}</b></div>
      <div class="chip">Total size: <b>${fmtSize(triage.totalSize)}</b></div>
      <div class="chip">Total messages: <b>${totalMsgs}</b></div>
      <button class="ghost" onclick="tSaveInventory()"><span data-icon="download"></span> Save inventory CSV</button>
    </div>
    <div style="max-height:30vh;overflow:auto;border:1px solid var(--border);border-radius:8px">
      <table class="props-table" style="min-width:520px">
        <tr><td style="width:auto;color:var(--muted)">Filename</td><td style="color:var(--muted)">Size</td><td style="color:var(--muted)">Msgs</td><td style="color:var(--muted)">Date range</td><td style="color:var(--muted)">Status</td></tr>
        ${rows || '<tr><td colspan="5">No PSTs found.</td></tr>'}
      </table>
    </div>
    <h3 style="margin:18px 0 10px;font-size:14px">Filter criteria <span class="muted" style="color:var(--muted);font-weight:400">(a PST is kept if ≥1 message matches all set criteria)</span></h3>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
      <div class="frow"><label>Date from</label><input id="tDateFrom" type="date"></div>
      <div class="frow"><label>Date to</label><input id="tDateTo" type="date"></div>
      <div class="frow"><label>Sender / user contains</label><input id="tSender" placeholder="name or email"></div>
      <div class="frow"><label>Recipient contains</label><input id="tRecipient" placeholder="name or email"></div>
      <div class="frow"><label>Keyword (subject/body)</label><input id="tKeyword"></div>
      <div class="frow"><label>Message class</label><input id="tClass" placeholder="IPM.Note"></div>
    </div>
    <label style="display:flex;gap:8px;align-items:center;font-size:13px;margin:6px 0 12px"><input type="checkbox" id="tHasAtt"> Only messages with attachments</label>
    <div class="frow"><label>Save which sets (both filtered &amp; unfiltered are retained for the record)</label>
      <div style="display:flex;gap:16px;flex-wrap:wrap">
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="tSetF" checked> Filtered</label>
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="tSetU" checked> Unfiltered</label>
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="tSetR" checked> Review</label>
      </div></div>
    <div class="mactions">
      <button class="ghost" onclick="renderInputs()">Back</button>
      <button class="btn-accent" onclick="tRunFilter()"><span data-icon="funnel"></span> Choose output &amp; run</button>
    </div>`);
}
async function tSaveInventory() {
  const r = await POST("/api/triage/save_inventory", { job_id: triage.invJob });
  if (r.ok) toast("Inventory saved to " + r.path); else if (!r.cancelled) toast("Save failed: " + (r.error || ""));
}

async function tRunFilter() {
  const criteria = {
    date_from: $("#tDateFrom").value, date_to: $("#tDateTo").value,
    sender: $("#tSender").value.trim(), recipient: $("#tRecipient").value.trim(),
    keyword: $("#tKeyword").value.trim(), message_class: $("#tClass").value.trim(),
    has_attachments: $("#tHasAtt").checked,
  };
  const sets = [];
  if ($("#tSetF").checked) sets.push("FILTERED");
  if ($("#tSetU").checked) sets.push("UNFILTERED");
  if ($("#tSetR").checked) sets.push("REVIEW");
  if (!Object.values(criteria).some(v => v)) { if (!confirm("No criteria set — every PST will be classified as UNFILTERED. Continue?")) return; }
  const r = await POST("/api/triage/run", { job_id: triage.invJob, criteria, sets });
  if (r.cancelled) return;
  if (!r.ok) return toast("Run failed: " + (r.error || ""));
  tPollRun(r.job_id, r.out_dir);
}
async function tPollRun(rid, outDir) {
  const st = await API("/api/triage/job/" + rid);
  if (st.state === "error") return tShow(`<h3>Filtering failed</h3><p>${esc(st.error)}</p><div class="mactions"><button class="btn-accent" onclick="closeModal()">Close</button></div>`);
  if (st.state !== "done") {
    const c = st.counts || {};
    tShow(`<h3><span data-icon="funnel"></span> Filtering PSTs…</h3>
      <p><span class="spinner"></span> ${st.processed || 0}/${st.total || 0} evaluated</p>
      <div style="display:flex;gap:12px"><div class="chip">Filtered: ${c.FILTERED || 0}</div><div class="chip">Unfiltered: ${c.UNFILTERED || 0}</div><div class="chip">Review: ${c.REVIEW || 0}</div></div>`);
    return setTimeout(() => tPollRun(rid, outDir), 700);
  }
  const c = st.counts || {};
  tShow(`<h3><span data-icon="check"></span> Filtering complete</h3>
    <div style="display:flex;gap:12px;margin-bottom:12px">
      <div class="dash-card" style="flex:1"><div class="n">${c.FILTERED || 0}</div><div class="l">Filtered</div></div>
      <div class="dash-card" style="flex:1"><div class="n">${c.UNFILTERED || 0}</div><div class="l">Unfiltered</div></div>
      <div class="dash-card" style="flex:1"><div class="n">${c.REVIEW || 0}</div><div class="l">Review</div></div>
    </div>
    <p class="muted" style="color:var(--muted)">Saved to:</p>
    <div class="preview-text" style="max-height:none">${esc(st.out_dir || outDir)}</div>
    <p class="muted" style="color:var(--muted);font-size:12px">Contains: Filtered/ Unfiltered/ Review/ sub-folders (per your selection), plus 00_inventory.csv, 01_triage_manifest.csv and 02_summary.txt.</p>
    <div class="mactions"><button class="btn-accent" onclick="closeModal()">Done</button></div>`);
  toast("Triage complete — results saved");
}
