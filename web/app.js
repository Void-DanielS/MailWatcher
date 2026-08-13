/* MailWatcher front-end — vanilla JS SPA. Minimalist, icon-based, theming. */
"use strict";

/* ---------- inline SVG icon set (feather-style, stroke=currentColor) ---------- */
const ICONS = {
  logo: '<svg viewBox="0 0 24 24"><rect x="2.5" y="4.5" width="14" height="10" rx="1.5"/><path d="M3 5l6.5 5L16 5"/><circle cx="15.5" cy="15" r="4"/><path d="M18.4 17.9L21.5 21"/></svg>',
  search: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.2-3.2"/></svg>',
  filter: '<svg viewBox="0 0 24 24"><path d="M3 5h18l-7 8v6l-4-2v-4z"/></svg>',
  funnel: '<svg viewBox="0 0 24 24"><path d="M3 5h18l-7 8v6l-4-2v-4z"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  download: '<svg viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 20h16"/></svg>',
  report: '<svg viewBox="0 0 24 24"><path d="M6 2h9l4 4v16H6z"/><path d="M14 2v5h5"/><path d="M9 13h7M9 17h7M9 9h3"/></svg>',
  moon: '<svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
  sun: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19"/></svg>',
  settings: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.3l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2.3-1.3L13.7 2h-3.4l-.3 2.5A7 7 0 0 0 7.7 5.8l-2.3-1-2 3.4 2 1.5A7 7 0 0 0 5.3 12c0 .4 0 .9.1 1.3l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2.3 1.3l.3 2.5h3.4l.3-2.5a7 7 0 0 0 2.3-1.3l2.3 1 2-3.4-2-1.5c.1-.4.1-.9.1-1.3z"/></svg>',
  mail: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 6.5L12 13l8.5-6.5"/></svg>',
  "mail-open": '<svg viewBox="0 0 24 24"><path d="M3 9l9-6 9 6v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/><path d="M3 9l9 6 9-6"/></svg>',
  chart: '<svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
  flag: '<svg viewBox="0 0 24 24"><path d="M5 21V4h11l-1.5 3.5L16 11H5"/></svg>',
  database: '<svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>',
  home: '<svg viewBox="0 0 24 24"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/></svg>',
  "arrow-down": '<svg viewBox="0 0 24 24"><path d="M12 5v14M6 13l6 6 6-6"/></svg>',
  "arrow-up": '<svg viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></svg>',
  folder: '<svg viewBox="0 0 24 24"><path d="M3 7a1 1 0 0 1 1-1h5l2 2h8a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/></svg>',
  inbox: '<svg viewBox="0 0 24 24"><path d="M4 13l2.5-8h11L20 13"/><path d="M4 13v6h16v-6h-5a3 3 0 0 1-6 0z"/></svg>',
  send: '<svg viewBox="0 0 24 24"><path d="M21 3L3 11l7 3 3 7z"/><path d="M21 3L10 14"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
  draft: '<svg viewBox="0 0 24 24"><path d="M4 20h4L18 10l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>',
  archive: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v11h14V8M10 12h4"/></svg>',
  spam: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/></svg>',
  calendar: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 9h18M8 3v4M16 3v4"/></svg>',
  user: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>',
  paperclip: '<svg viewBox="0 0 24 24"><path d="M21 11l-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8"/></svg>',
  image: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="2"/><path d="M21 17l-5-5-6 6-3-2-4 3"/></svg>',
  "file-text": '<svg viewBox="0 0 24 24"><path d="M6 2h9l4 4v16H6z"/><path d="M14 2v5h5"/><path d="M9 13h7M9 17h7M9 9h2"/></svg>',
  table: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M3 10h18M3 15h18M9 4v16M15 4v16"/></svg>',
  slides: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="13" rx="1.5"/><path d="M12 17v3M8 21h8"/></svg>',
  pdf: '<svg viewBox="0 0 24 24"><path d="M6 2h9l4 4v16H6z"/><path d="M14 2v5h5"/><path d="M8.5 12.5h1a1.2 1.2 0 0 1 0 2.4h-1zM8.5 12.5V17M13 12.5V17h1a1.5 1.5 0 0 0 0-4.5zM16.5 12.5H18M16.5 12.5V17M16.5 14.7H18"/></svg>',
  file: '<svg viewBox="0 0 24 24"><path d="M6 2h9l4 4v16H6z"/><path d="M14 2v5h5"/></svg>',
  zip: '<svg viewBox="0 0 24 24"><path d="M6 2h9l4 4v16H6z"/><path d="M14 2v5h5"/><path d="M10 3v2M10 6v2M10 9v2M10 12h2v3h-2z"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  eye: '<svg viewBox="0 0 24 24"><path d="M1.5 12S5 5 12 5s10.5 7 10.5 7-3.5 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>',
  copy: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M6 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v2"/></svg>',
  tag: '<svg viewBox="0 0 24 24"><path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.3"/></svg>',
  check: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>',
  layers: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5M3 17l9 5 9-5"/></svg>',
  trash2: '<svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
};
function iconSvg(name) { return ICONS[name] || ""; }
function setIcons(root = document) { root.querySelectorAll("[data-icon]").forEach(e => { if (!e.dataset.done) { e.innerHTML = iconSvg(e.getAttribute("data-icon")); e.dataset.done = "1"; } }); }

/* ---------- api helpers ---------- */
const API = (p, opt) => fetch(p, opt).then(async r => {
  const t = await r.text(); let j; try { j = t ? JSON.parse(t) : {}; } catch { j = { raw: t }; }
  if (!r.ok) throw new Error(j.error || r.statusText); return j;
});
const POST = (p, body) => API(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const el = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const esc = s => (s == null ? "" : String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));

const state = {
  filters: {}, activeFolder: null, activeSource: null, activeMessage: null,
  offset: 0, limit: 100, order: "sort_time", direction: "desc",
  lastCount: 0, readerTab: "body", sources: [], isOpen: false,
};

/* ---------- theme ---------- */
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  const b = $("#btnTheme"); if (b) { b.firstElementChild.setAttribute("data-icon", t === "dark" ? "sun" : "moon"); b.firstElementChild.dataset.done = ""; setIcons(b); }
  try { localStorage.setItem("mw-theme", t); } catch {}
}
function initTheme() { let t; try { t = localStorage.getItem("mw-theme"); } catch {} applyTheme(t || "dark"); }
function toggleTheme() { applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"); }

/* ---------- boot ---------- */
window.addEventListener("DOMContentLoaded", () => { initTheme(); setIcons(); wireUi(); refreshCase(); pollJobs(); });

function wireUi() {
  $("#btnAdd").onclick = addData;
  $("#btnExport").onclick = exportDb;
  $("#btnReport").onclick = () => saveReport("html");
  $("#btnTheme").onclick = toggleTheme;
  $("#btnCase").onclick = caseSettings;
  $("#btnClose").onclick = closeCase;
  $("#btnFilter") && ($("#btnFilter").onclick = openTriage);
  $("#wOpen").onclick = openCase;
  $("#wNew").onclick = () => newCase(true);
  $("#wFilter").onclick = openTriage;
  $("#globalSearch").addEventListener("keydown", e => { if (e.key === "Enter") applyAdvanced(); });
  $("#btnAdvanced").onclick = () => $("#filterDrawer").toggleAttribute("hidden");
  $("#btnApplyFilters").onclick = applyAdvanced;
  $("#btnClearFilters").onclick = clearAdvanced;
  $("#sortField").onchange = e => { state.order = e.target.value; resetAndLoad(); };
  $("#sortDir").onclick = e => {
    const d = e.currentTarget.dataset.dir === "desc" ? "asc" : "desc";
    e.currentTarget.dataset.dir = d; e.currentTarget.firstElementChild.setAttribute("data-icon", d === "desc" ? "arrow-down" : "arrow-up");
    e.currentTarget.firstElementChild.dataset.done = ""; setIcons(e.currentTarget); state.direction = d; resetAndLoad();
  };
  $("#btnMore").onclick = () => { state.offset += state.limit; loadMessages(true); };
  $$(".tab").forEach(t => t.onclick = () => switchView(t.dataset.view));
  $("#btnExportHtml").onclick = () => saveReport("html");
  $("#btnExportCsv").onclick = () => saveReport("csv");
  $("#btnExportJson").onclick = () => saveReport("json");
  $("#modalHost").onclick = e => { if (e.target.id === "modalHost") closeModal(); };
}

/* ---------- native picker + data loading ---------- */
async function pickFiles() {
  try { const r = await POST("/api/pick"); if (r.error) setStatus("Picker: " + r.error); return r.paths || []; }
  catch (e) { setStatus("Picker unavailable — enter paths manually."); return null; }
}
async function addData() {
  setStatus("Opening file picker…");
  const paths = await pickFiles();
  setStatus("Ready");
  if (paths === null) return openManualAddModal();
  if (!paths.length) return;
  const dbs = paths.filter(p => /\.db$/i.test(p));
  const ingestables = paths.filter(p => /\.(pst|ost|zip)$/i.test(p));
  if (dbs.length) {           // .db => open that case
    if (ingestables.length) toast("Opening the .db case; PST/ZIP files were ignored.");
    return openCaseFile(dbs[0]);
  }
  if (ingestables.length) {
    if (!state.isOpen) { const ok = await newCase(false); if (!ok) return; }  // need a case to ingest into
    startIngest(ingestables);
  }
}
async function openCase() {
  const paths = await pickFiles();
  if (!paths) return openManualAddModal();
  const db = paths.find(p => /\.db$/i.test(p));
  if (db) return openCaseFile(db);
  if (paths.length) toast("Select a .db case file. To load PSTs, choose 'New case'.");
}
async function newCase(alsoAdd) {
  setStatus("Choose where to save the new case…");
  try {
    const r = await POST("/api/case/new", {});
    setStatus("Ready");
    if (r.cancelled) return false;
    if (!r.ok) { toast("Could not create case: " + (r.error || "")); return false; }
    await refreshCase(); toast("New case created");
    if (alsoAdd) addData();
    return true;
  } catch (e) { toast("Could not create case: " + e.message); return false; }
}
async function closeCase() {
  await POST("/api/case/close", {});
  state.activeMessage = null; state.activeFolder = null;
  $("#readerContent").setAttribute("hidden", ""); $("#readerEmpty").removeAttribute("hidden");
  await refreshCase(); toast("Case closed");
}
function openManualAddModal() {
  showModal(`<h3><span data-icon="plus"></span> Add data</h3>
    <p class="muted" style="margin:0 0 10px">One full path per line — <b>.pst</b>, <b>.ost</b>, <b>.zip</b>, or a case <b>.db</b>.</p>
    <div class="frow"><textarea id="mpPaths" placeholder="C:\\Cases\\suspect.pst"></textarea></div>
    <div class="mactions"><button class="ghost" onclick="closeModal()">Cancel</button>
      <button class="btn-accent" id="mpGo">Load</button></div>`);
  $("#mpGo").onclick = () => {
    const paths = $("#mpPaths").value.split(/\r?\n/).map(s => s.trim().replace(/^"|"$/g, "")).filter(Boolean);
    if (!paths.length) return; closeModal();
    const db = paths.find(p => /\.db$/i.test(p));
    if (db) return openCaseFile(db);
    startIngest(paths.filter(p => /\.(pst|ost|zip)$/i.test(p)));
  };
}
async function startIngest(paths) {
  if (!paths.length) return;
  setStatus("Queuing " + paths.length + " file(s)…");
  try { const r = await POST("/api/ingest", { paths });
    if (r.errors && r.errors.length) setStatus("Rejected: " + r.errors.map(e => `${e.path} (${e.error})`).join("; "));
    pollJobs();
  } catch (e) { setStatus("Ingest error: " + e.message); }
}
async function openCaseFile(path) {
  setStatus("Opening case…");
  try { const r = await POST("/api/case/open", { path });
    if (!r.ok) { setStatus("Ready"); return toast("Open case failed: " + r.error); }
    state.activeMessage = null; state.activeFolder = null;
    $("#readerContent").setAttribute("hidden", ""); $("#readerEmpty").removeAttribute("hidden");
    toast("Opened case: " + path.split(/[\\/]/).pop());
    await refreshCase();
  } catch (e) { setStatus("Ready"); toast("Open case failed: " + e.message); }
}
async function exportDb() {
  setStatus("Choose where to save the case database…");
  try { const r = await POST("/api/case/export", {});
    setStatus("Ready");
    if (r.ok) toast("Case database saved to " + r.path);
    else if (!r.cancelled) toast("Export failed: " + (r.error || "unknown"));
  } catch (e) { setStatus("Export failed: " + e.message); }
}

/* ---------- case / jobs ---------- */
async function refreshCase() {
  const c = await API("/api/case");
  state.isOpen = !!c.is_open;
  updateCaseUi(c);
  if (!c.is_open) { $("#folderTree").innerHTML = ""; $("#messageList").innerHTML = ""; $("#findingCount").textContent = "0"; return; }
  state.sources = c.sources;
  renderFolders(c.sources); loadFindingsCount();
  if (c.sources.length && !state.activeMessage) loadMessages();
  else if (!c.sources.length) $("#messageList").innerHTML = "";
}
function updateCaseUi(c) {
  const open = !!c.is_open;
  $("#welcome").toggleAttribute("hidden", open);
  $(".tabs").toggleAttribute("hidden", !open);
  const chip = $("#caseChip");
  if (open) {
    chip.removeAttribute("hidden");
    $("#caseChipName").textContent = (c.current_db || "").split(/[\\/]/).pop();
    setIcons(chip);
    const v = currentView();
    ["mail", "dashboard", "findings"].forEach(x => $("#view-" + x).toggleAttribute("hidden", x !== v));
  } else {
    chip.setAttribute("hidden", "");
    ["view-mail", "view-dashboard", "view-findings"].forEach(id => $("#" + id).setAttribute("hidden", ""));
    $("#filterDrawer").setAttribute("hidden", "");
  }
  setStatus(open ? "Ready" : "No case open — open or create a case to begin");
}
let jobTimer = null;
const JOB_LABEL = { queued: "Queued", hashing: "Hashing", opening: "Opening", counting: "Reading", indexing: "Indexing", scanning: "Scanning archive", extracting: "Extracting PSTs" };
async function pollJobs() {
  const jobs = await API("/api/jobs");
  const active = jobs.filter(j => !["done", "error"].includes(j.state));
  if (active.length) {
    const j = active[0], pct = j.total ? Math.floor(100 * j.processed / j.total) : 0;
    const extra = active.length > 1 ? ` (+${active.length - 1} queued)` : "";
    $("#ingestStatus").innerHTML = `<span class="spinner"></span> ${JOB_LABEL[j.state] || j.state} ${esc(j.filename)} — ${j.processed}/${j.total || "?"}${j.total ? ` (${pct}%)` : ""}${extra}`;
    jobTimer = setTimeout(pollJobs, 600);
  } else {
    const err = jobs.filter(j => j.state === "error");
    $("#ingestStatus").textContent = err.length ? `⚠ ${err[0].filename}: ${err[0].error}` : "";
    if (jobTimer) { clearTimeout(jobTimer); jobTimer = null; }
    refreshCase(); if (currentView() === "dashboard") loadDashboard();
  }
}

/* ---------- folder tree ---------- */
async function renderFolders(sources) {
  const host = $("#folderTree");
  if (!sources.length) { host.innerHTML = '<div class="empty">No data loaded. Use <b>Add</b> to load a PST, ZIP or case database.</div>'; return; }
  const data = await API("/api/folders");
  host.innerHTML = "";
  const all = el("div", "folder-item" + (state.activeFolder == null ? " active" : ""), `<span data-icon="inbox"></span><span class="fname">All messages</span>`);
  all.onclick = () => { state.activeFolder = null; state.activeSource = null; markFolder(all); $("#listTitle").textContent = "All messages"; resetAndLoad(); };
  host.appendChild(all);
  for (const sid of Object.keys(data)) {
    const g = data[sid], src = g.source;
    const group = el("div", "src-group");
    const head = el("div", "src-head", `<span data-icon="database"></span><span>${esc(src.store_name || src.filename)}</span>`);
    const del = el("button", "del", `<span data-icon="close"></span>`); del.title = "Remove source";
    del.onclick = ev => { ev.stopPropagation(); removeSource(src.id, src.filename); };
    head.appendChild(del); group.appendChild(head);
    g.folders.filter(f => (f.actual_count || 0) > 0 || /inbox|sent|deleted|draft|outbox|archive/i.test(f.name))
      .sort((a, b) => a.path.localeCompare(b.path)).forEach(f => {
        const depth = (f.path.match(/\//g) || []).length;
        const item = el("div", "folder-item", `<span style="width:${Math.min(depth, 5) * 9}px"></span><span data-icon="${folderIcon(f.name)}"></span><span class="fname">${esc(f.name)}</span><span class="fcount">${f.actual_count || 0}</span>`);
        item.onclick = () => { state.activeFolder = f.id; state.activeSource = src.id; markFolder(item); $("#listTitle").textContent = f.name; resetAndLoad(); };
        group.appendChild(item);
      });
    host.appendChild(group);
  }
  setIcons(host);
}
function folderIcon(n) {
  n = (n || "").toLowerCase();
  if (n.includes("inbox")) return "inbox"; if (n.includes("sent")) return "send";
  if (n.includes("delete") || n.includes("trash")) return "trash"; if (n.includes("draft")) return "draft";
  if (n.includes("junk") || n.includes("spam")) return "spam"; if (n.includes("archive")) return "archive";
  if (n.includes("calendar")) return "calendar"; if (n.includes("contact")) return "user"; return "folder";
}
function markFolder(node) { $$(".folder-item").forEach(n => n.classList.remove("active")); node.classList.add("active"); }
async function removeSource(id, name) {
  if (!confirm(`Remove "${name}" from the case? (The original file is not touched.)`)) return;
  await API("/api/sources/" + id, { method: "DELETE" }); state.activeFolder = null; refreshCase(); resetAndLoad();
}

/* ---------- message list ---------- */
function buildQuery() {
  const f = { ...state.filters };
  if (state.activeFolder) f.folder_id = state.activeFolder;
  const p = new URLSearchParams();
  Object.entries(f).forEach(([k, v]) => { if (v !== "" && v != null && v !== false) p.set(k, v); });
  p.set("limit", state.limit); p.set("offset", state.offset); p.set("order", state.order); p.set("direction", state.direction);
  return p.toString();
}
function resetAndLoad() { state.offset = 0; loadMessages(false); }
async function loadMessages(append) {
  const res = await API("/api/messages?" + buildQuery());
  const host = $("#messageList");
  if (!append) host.innerHTML = "";
  if (!res.messages.length && !append) host.innerHTML = '<div class="empty" style="padding:22px;color:var(--muted)">No messages match.</div>';
  res.messages.forEach(m => host.appendChild(msgRow(m)));
  state.lastCount = res.total;
  $("#listCount").textContent = `${Math.min(state.offset + state.limit, res.total)} / ${res.total}`;
  $("#btnMore").toggleAttribute("hidden", state.offset + state.limit >= res.total);
  setIcons(host);
}
function msgRow(m) {
  const row = el("div", "msg-row" + (m.is_read ? "" : " unread") + (m.id === state.activeMessage ? " active" : ""));
  const who = m.sender_name || m.sender_smtp || "(unknown sender)";
  row.innerHTML = `<div class="r1"><span class="from">${esc(who)}</span><span class="date">${fmtDate(m.sort_time)}</span></div>
    <div class="subject">${esc(m.subject || "(no subject)")}</div>
    <div class="r3"><span class="snip">${esc(m.display_to ? "To: " + m.display_to : m.message_class)}</span>
      <span class="icons">${m.num_attachments ? '<span data-icon="paperclip" title="attachments"></span>' : ""}${m.finding_count ? '<span class="flagged" data-icon="flag" title="flagged"></span>' : ""}</span></div>`;
  row.onclick = () => openMessage(m.id, row);
  return row;
}

/* ---------- reader ---------- */
async function openMessage(id, row) {
  state.activeMessage = id;
  $$(".msg-row").forEach(r => r.classList.remove("active"));
  if (row) row.classList.add("active");
  const m = await API("/api/message/" + id);
  $("#readerEmpty").setAttribute("hidden", "");
  const c = $("#readerContent"); c.removeAttribute("hidden");
  const recips = k => m.recipients.filter(r => r.kind === k).map(r => esc(r.name && r.email ? `${r.name} <${r.email}>` : (r.email || r.name))).join(", ");
  const fromTxt = m.sender_name ? `${esc(m.sender_name)}${m.sender_smtp ? " &lt;" + esc(m.sender_smtp) + "&gt;" : ""}` : esc(m.sender_smtp || "(unknown)");
  c.innerHTML = `
    <div class="reader-header">
      <h1>${esc(m.subject || "(no subject)")}</h1>
      <div class="rh-line"><span class="lbl">From</span><span class="val">${fromTxt}</span></div>
      ${recips("to") ? `<div class="rh-line"><span class="lbl">To</span><span class="val">${recips("to")}</span></div>` : ""}
      ${recips("cc") ? `<div class="rh-line"><span class="lbl">Cc</span><span class="val">${recips("cc")}</span></div>` : ""}
      ${recips("bcc") ? `<div class="rh-line"><span class="lbl">Bcc</span><span class="val">${recips("bcc")}</span></div>` : ""}
      <div class="rh-line"><span class="lbl">Date</span><span class="val">${esc(fmtDateFull(m.sort_time))}</span></div>
      <div class="tags-row"><span class="chip">${esc(m.message_class)}</span>${m.is_read ? "" : '<span class="chip">unread</span>'}${m.importance === 2 ? '<span class="chip">high importance</span>' : ""}<span class="chip">${esc(m.source.filename)}</span></div>
    </div>
    <div class="reader-toolbar">
      <button class="btn-accent" id="rFlag"><span data-icon="flag"></span> Add finding</button>
      <button class="ghost" id="rEml"><span data-icon="download"></span> Save .eml</button>
      <button class="ghost" id="rHdr"><span data-icon="copy"></span> Copy headers</button>
    </div>
    <div class="reader-tabs">
      <button class="rtab active" data-rt="body">Body</button>
      <button class="rtab" data-rt="headers">Headers</button>
      <button class="rtab" data-rt="props">Properties</button>
    </div>
    <div class="reader-body" id="readerBody"></div>
    ${m.attachments.length ? renderAttachments(m.attachments) : ""}`;
  setIcons(c);
  $("#rFlag").onclick = () => flagMessage(m);
  $("#rEml").onclick = () => saveEml(id);
  $("#rHdr").onclick = () => { navigator.clipboard.writeText(m.headers || "").then(() => toast("Headers copied")); };
  $$("#readerContent .rtab").forEach(t => t.onclick = () => { state.readerTab = t.dataset.rt; $$("#readerContent .rtab").forEach(x => x.classList.remove("active")); t.classList.add("active"); renderReaderBody(m); });
  state.readerTab = "body"; renderReaderBody(m);
}
function renderReaderBody(m) {
  const host = $("#readerBody");
  if (state.readerTab === "headers") host.innerHTML = `<pre>${esc(m.headers || "(no transport headers)")}</pre>`;
  else if (state.readerTab === "props") {
    const rows = Object.entries(m.mapi_props || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
    host.innerHTML = `<table class="props-table">${rows || "<tr><td>—</td><td>no properties</td></tr>"}</table>`;
  } else if (m.body_html) {
    const terms = queryTerms();
    if (terms.length && m.body_plain) {
      host.innerHTML = `<div class="match-bar"><span id="rbCount"></span>
        <button class="ghost" id="rbPrev" title="Previous match"><span data-icon="arrow-up"></span></button>
        <button class="ghost" id="rbNext" title="Next match"><span data-icon="arrow-down"></span></button>
        <button class="ghost" id="rbToggle" style="margin-left:auto">View HTML</button></div><div id="rbBody"></div>`;
      setIcons(host);
      function showText() { $("#rbBody").innerHTML = `<pre>${buildHighlighted(m.body_plain, terms)}</pre>`; const nav = initMatchNav($("#rbBody"), "rbCount"); $("#rbPrev").onclick = nav.prev; $("#rbNext").onclick = nav.next; $("#rbToggle").textContent = "View HTML"; $("#rbToggle").onclick = showHtml; }
      function showHtml() { const f = el("iframe"); f.setAttribute("sandbox", ""); $("#rbBody").innerHTML = ""; $("#rbBody").appendChild(f); f.srcdoc = m.body_html; $("#rbToggle").textContent = "Highlighted text"; $("#rbToggle").onclick = showText; }
      showText();
    } else {
      const f = el("iframe"); f.setAttribute("sandbox", ""); host.innerHTML = ""; host.appendChild(f); f.srcdoc = m.body_html;
    }
  } else {
    const terms = queryTerms();
    host.innerHTML = `<pre>${buildHighlighted(m.body_plain || "(no body)", terms)}</pre>`;
    if (terms.length) initMatchNav(host);
  }
}
function isImageExt(e) { return /\.(png|jpe?g|gif|bmp|webp|tiff?|ico)$/i.test(e || ""); }
function docKind(e) {
  e = (e || "").toLowerCase();
  if (isImageExt(e)) return "image"; if (/\.pdf$/.test(e)) return "pdf";
  if (/\.(docx?|rtf|odt)$/.test(e)) return "doc"; if (/\.(xlsx?|csv|ods)$/.test(e)) return "sheet";
  if (/\.(pptx?|odp)$/.test(e)) return "slides"; if (/\.(zip|rar|7z)$/.test(e)) return "zip";
  if (/\.(txt|log|xml|json|htm|html|eml)$/.test(e)) return "text"; return "file";
}
function extIcon(e) { return ({ image: "image", pdf: "pdf", doc: "file-text", sheet: "table", slides: "slides", zip: "zip", text: "file-text" })[docKind(e)] || "file"; }
function renderAttachments(atts) {
  const rows = atts.map(a => {
    const url = `/api/attachment/${a.id}/download`;
    const kind = docKind(a.extension);
    const previewable = ["image", "pdf", "doc", "sheet", "slides", "text"].includes(kind);
    const thumb = (kind === "image" && a.stored_path) ? `<img class="att-thumb" src="${url}?inline=1" onclick="previewAttachment(${a.id})" alt="">` : `<span class="aicon" data-icon="${extIcon(a.extension)}"></span>`;
    const idx = a.has_text ? '<span class="badge-idx" title="text indexed for search"><span data-icon="search"></span>searchable</span>' : "";
    return `<div class="att">${thumb}<span class="aname">${esc(a.name)} ${idx}</span><span class="asize">${fmtSize(a.size)}</span>
      ${previewable ? `<button class="ghost" title="Preview" onclick="previewAttachment(${a.id})"><span data-icon="eye"></span></button>` : ""}
      <button class="ghost" title="Save" onclick="saveAttachment(${a.id})"><span data-icon="download"></span></button>
      <button class="ghost" title="Flag" onclick="flagAttachment(${a.id},'${esc(a.name)}')"><span data-icon="flag"></span></button></div>`;
  }).join("");
  return `<div class="attachments"><div class="att-title">${atts.length} attachment(s)</div>${rows}</div>`;
}

/* ---------- search-term highlighting ---------- */
function queryTerms() {
  // Highlight include terms (all + any). Include each whole punctuated token
  // (e.g. "20.912") so the number is highlighted as a unit, plus its parts.
  const inc = [state.filters.q || $("#globalSearch").value, state.filters.text_all].filter(Boolean).join(" ").trim();
  const q = [state.filters.q, state.filters.text_all, state.filters.text_any, $("#globalSearch").value].filter(Boolean).join(" ");
  const set = new Set();
  if (state.filters.exact && inc) set.add(inc.toLowerCase());  // exact: highlight the whole phrase
  q.split(/\s+/).forEach(w => {
    if (/[.\-/]/.test(w) && /[^\W_]/.test(w)) set.add(w.toLowerCase());  // punctuated token as a whole
    (w.match(/[^\W_]+/gu) || []).forEach(p => set.add(p.toLowerCase()));  // its alnum parts
  });
  // Longest terms first so a whole exact phrase is highlighted before its words.
  return [...set].filter(t => t.length >= 1).sort((a, b) => b.length - a.length);
}
function reEsc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
function buildHighlighted(raw, terms) {
  raw = (raw || "").slice(0, 1000000);
  if (!terms.length) return esc(raw);
  const re = new RegExp("(" + terms.map(reEsc).join("|") + ")", "gi");
  let out = "", last = 0, m;
  while ((m = re.exec(raw)) !== null) {
    if (m.index === re.lastIndex) { re.lastIndex++; continue; }
    out += esc(raw.slice(last, m.index)) + '<mark class="hl">' + esc(m[0]) + "</mark>";
    last = m.index + m[0].length;
  }
  return out + esc(raw.slice(last));
}
function initMatchNav(container, counterId) {
  const marks = Array.from(container.querySelectorAll("mark.hl"));
  let idx = -1;
  const upd = () => { const el = counterId && document.getElementById(counterId); if (el) el.textContent = marks.length ? `${idx + 1} / ${marks.length} matches` : "no matches"; };
  const go = d => { if (!marks.length) return; if (idx >= 0) marks[idx].classList.remove("active"); idx = (idx + d + marks.length) % marks.length; marks[idx].classList.add("active"); marks[idx].scrollIntoView({ block: "center" }); upd(); };
  if (marks.length) go(1); else upd();
  return { next: () => go(1), prev: () => go(-1), count: marks.length };
}

/* ---------- attachment preview / save ---------- */
window.previewAttachment = async (aid) => {
  const meta = await API(`/api/attachment/${aid}/text`);
  const kind = docKind(meta.extension);
  const url = `/api/attachment/${aid}/download?inline=1`;
  const terms = queryTerms();
  const hasText = !!(meta.text && meta.text.trim());
  const showText = hasText && kind !== "image";
  let body;
  if (kind === "image") body = `<img class="preview-img" src="${url}">`;
  else if (showText) {
    const bar = `<div class="match-bar"><span id="pvCount"></span>
      <button class="ghost" id="pvPrev" title="Previous match"><span data-icon="arrow-up"></span></button>
      <button class="ghost" id="pvNext" title="Next match"><span data-icon="arrow-down"></span></button>
      ${terms.length ? `<span class="terms">terms: ${terms.map(esc).join(", ")}</span>` : '<span class="terms">no active search</span>'}
      ${kind === "pdf" ? `<button class="ghost" id="pvRendered" style="margin-left:auto"><span data-icon="pdf"></span> Rendered PDF</button>` : ""}</div>`;
    body = `${bar}<div class="preview-text" id="pvText">${buildHighlighted(meta.text, terms)}</div>`;
  } else if (kind === "pdf") body = `<iframe class="preview-frame" src="${url}"></iframe>`;
  else body = `<p class="muted">No text preview for this file type. Use Save to open it in its native app.</p>`;
  showModal(`<h3><span data-icon="${extIcon(meta.extension)}"></span> ${esc(meta.name)}</h3>${body}
    <div class="mactions"><button class="ghost" onclick="saveAttachment(${aid})"><span data-icon="download"></span> Save</button>
      <button class="btn-accent" onclick="closeModal()">Close</button></div>`, true);
  if (showText) {
    const nav = initMatchNav(document.getElementById("pvText"), "pvCount");
    const pv = $("#pvPrev"), nx = $("#pvNext"); if (pv) pv.onclick = nav.prev; if (nx) nx.onclick = nav.next;
    const rb = $("#pvRendered"); if (rb) rb.onclick = () => { document.getElementById("pvText").outerHTML = `<iframe class="preview-frame" src="${url}"></iframe>`; document.querySelector(".match-bar").style.display = "none"; };
  }
};
window.saveAttachment = async (aid) => {
  setStatus("Choose where to save…");
  try { const r = await POST(`/api/attachment/${aid}/save`, {});
    setStatus("Ready"); if (r.ok) toast("Saved to " + r.path); else if (!r.cancelled) toast("Save failed: " + (r.error || "not available"));
  } catch (e) { toast("Save failed: " + e.message); }
};
async function saveEml(mid) {
  setStatus("Choose where to save the .eml…");
  try { const r = await POST(`/api/message/${mid}/save_eml`, {});
    setStatus("Ready"); if (r.ok) toast("Saved to " + r.path); else if (!r.cancelled) toast("Save failed");
  } catch (e) { toast("Save failed: " + e.message); }
}
async function saveReport(fmt) {
  setStatus("Choose where to save the report…");
  try { const r = await POST(`/api/report/save?fmt=${fmt}`, {});
    setStatus("Ready"); if (r.ok) toast("Report saved to " + r.path); else if (!r.cancelled) toast("Save failed");
  } catch (e) { toast("Save failed: " + e.message); }
}

/* ---------- findings ---------- */
function flagMessage(m) { openFindingModal({ message_id: m.id, subjectHint: m.subject }); }
window.flagAttachment = (aid, name) => openFindingModal({ attachment_id: aid, subjectHint: "Attachment: " + name });
function openFindingModal(ctx) {
  showModal(`<h3><span data-icon="flag"></span> Record finding</h3>
    <div class="frow"><label>Title</label><input id="fdTitle" value="${esc(ctx.subjectHint ? "Re: " + ctx.subjectHint : "")}"></div>
    <div class="frow"><label>Severity</label><select id="fdSev"><option value="info">Info</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option></select></div>
    <div class="frow"><label>Tags (comma separated)</label><input id="fdTags" placeholder="fraud, offshore, key-witness"></div>
    <div class="frow"><label>Notes / analysis</label><textarea id="fdNote"></textarea></div>
    <div class="mactions"><button class="ghost" onclick="closeModal()">Cancel</button><button class="btn-accent" id="fdSave">Save finding</button></div>`);
  $("#fdSave").onclick = async () => {
    await POST("/api/findings", { message_id: ctx.message_id || null, attachment_id: ctx.attachment_id || null, title: $("#fdTitle").value, severity: $("#fdSev").value, tags: $("#fdTags").value, note: $("#fdNote").value });
    closeModal(); toast("Finding saved"); loadFindingsCount();
    if (state.activeMessage) { const r = $$(".msg-row.active")[0]; if (r) openMessage(state.activeMessage, r); }
  };
}
async function loadFindingsCount() { const f = await API("/api/findings"); $("#findingCount").textContent = f.length; }
async function loadFindings() {
  const list = await API("/api/findings"), host = $("#findingsList");
  if (!list.length) { host.innerHTML = '<p style="color:var(--muted)">No findings yet. Open a message and click <b>Add finding</b>.</p>'; return; }
  host.innerHTML = "";
  list.forEach(f => {
    const card = el("div", "finding-card sev-" + (f.severity || "info"));
    const tags = (f.tags || "").split(",").map(t => t.trim()).filter(Boolean).map(t => `<span class="tag">${esc(t)}</span>`).join("");
    card.innerHTML = `<div class="fc-head"><span class="sev-badge ${esc(f.severity)}">${esc(f.severity)}</span><span class="fc-title">${esc(f.title)}</span><span class="fc-meta">#${f.id} · ${esc(f.created_at)} · ${esc(f.author || "investigator")}</span></div>
      ${tags ? `<div style="margin:7px 0">${tags}</div>` : ""}<div class="fc-note">${esc(f.note || "")}</div>
      <div class="fc-ref">${esc(f.subject || "(no linked message)")}${f.sender_smtp ? " — " + esc(f.sender_smtp) : ""}${f.source_file ? " · " + esc(f.source_file) : ""}</div>
      <div class="fc-actions">${f.message_id ? `<button class="ghost" onclick="jumpToMessage(${f.message_id})">Open message</button>` : ""}<button class="ghost" onclick="deleteFinding(${f.id})">Delete</button></div>`;
    host.appendChild(card);
  });
  setIcons(host);
}
window.deleteFinding = async id => { if (!confirm("Delete this finding?")) return; await API("/api/findings/" + id, { method: "DELETE" }); loadFindings(); loadFindingsCount(); };
window.jumpToMessage = async id => { switchView("mail"); state.activeMessage = id; await openMessage(id, null); };

/* ---------- dashboard ---------- */
async function loadDashboard() {
  const s = await API("/api/stats"), host = $("#view-dashboard");
  const bar = (rows, k, v) => { const max = Math.max(1, ...rows.map(r => r[v])); return rows.map(r => `<div class="bar-row"><span class="bl" title="${esc(r[k])}">${esc(r[k] || "—")}</span><span class="bar"><span style="width:${100 * r[v] / max}%"></span></span><span class="bn">${r[v]}</span></div>`).join("") || "<i>none</i>"; };
  host.innerHTML = `<div class="dash-cards">
      <div class="dash-card"><div class="n">${s.total_messages}</div><div class="l">Messages</div></div>
      <div class="dash-card"><div class="n">${s.total_attachments}</div><div class="l">Attachments</div></div>
      <div class="dash-card"><div class="n">${s.messages_with_attachments}</div><div class="l">With attachments</div></div>
      <div class="dash-card"><div class="n">${s.total_findings}</div><div class="l">Findings</div></div></div>
    <p style="color:var(--muted)">Date range: <b>${esc(fmtDate(s.date_from))}</b> → <b>${esc(fmtDate(s.date_to))}</b></p>
    <div class="dash-grid">
      <div class="dash-panel"><h3>Top correspondents</h3>${bar(s.top_senders, "who", "n")}</div>
      <div class="dash-panel"><h3>Attachment types</h3>${bar(s.attachment_types, "ext", "n")}</div>
      <div class="dash-panel"><h3>Message classes</h3>${bar(s.message_classes, "cls", "n")}</div></div>`;
}

/* ---------- views / modals ---------- */
function currentView() { return $(".tab.active").dataset.view; }
function switchView(v) {
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.view === v));
  ["mail", "dashboard", "findings"].forEach(x => $("#view-" + x).toggleAttribute("hidden", x !== v));
  if (v === "dashboard") loadDashboard(); if (v === "findings") loadFindings();
}
function applyAdvanced() {
  state.filters = { q: $("#globalSearch").value.trim(), sender: $("#fSender").value.trim(), recipient: $("#fRecipient").value.trim(),
    date_from: $("#fDateFrom").value, date_to: $("#fDateTo").value, attachment_ext: $("#fExt").value.trim(), message_class: $("#fClass").value.trim(),
    size_min: $("#fSizeMin").value ? $("#fSizeMin").value * 1024 : "", has_attachments: $("#fHasAtt").checked, unread_only: $("#fUnread").checked, flagged_only: $("#fFlagged").checked,
    exact: $("#fExact").checked, text_all: $("#fTextAll").value.trim(), text_any: $("#fTextAny").value.trim(), text_none: $("#fTextNone").value.trim(),
    domain: $("#fDomain").value.trim(), domain_mode: $("#fDomainMode").value };
  resetAndLoad();
}
function clearAdvanced() {
  ["fSender", "fRecipient", "fDateFrom", "fDateTo", "fExt", "fClass", "fSizeMin", "fTextAll", "fTextAny", "fTextNone", "fDomain"].forEach(i => $("#" + i).value = "");
  ["fHasAtt", "fUnread", "fFlagged", "fExact"].forEach(i => $("#" + i).checked = false);
  $("#fDomainMode").value = "is";
  state.filters = { q: $("#globalSearch").value.trim() }; resetAndLoad();
}
async function caseSettings() {
  if (!state.isOpen) return toast("No case open.");
  const c = await API("/api/case");
  showModal(`<h3><span data-icon="settings"></span> Case settings</h3>
    <div class="frow"><label>Case name</label><input id="csName" value="${esc(c.meta.case_name || "")}"></div>
    <div class="frow"><label>Investigator</label><input id="csInv" value="${esc(c.meta.investigator || "")}"></div>
    <div class="frow"><label>Active database</label><input value="${esc(c.current_db)}" readonly></div>
    <div class="mactions"><button class="ghost" onclick="closeModal()">Close</button><button class="btn-accent" id="csSave">Save</button></div>`);
  $("#csSave").onclick = async () => { await POST("/api/case", { case_name: $("#csName").value, investigator: $("#csInv").value }); closeModal(); toast("Case updated"); };
}
function showModal(html, wide) { const box = $("#modalBox"); box.className = "modal" + (wide ? " wide" : ""); box.innerHTML = html; $("#modalHost").removeAttribute("hidden"); setIcons(box); }
window.closeModal = () => $("#modalHost").setAttribute("hidden", "");

/* ---------- helpers ---------- */
let toastTimer = null;
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.removeAttribute("hidden"); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.setAttribute("hidden", ""), 4200); }
function setStatus(t) { $("#statusText").textContent = t; }
function fmtDate(s) { if (!s) return ""; const d = new Date(s); if (isNaN(d)) return s; const n = new Date(); if (d.toDateString() === n.toDateString()) return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); return d.toLocaleDateString([], { year: "2-digit", month: "short", day: "numeric" }); }
function fmtDateFull(s) { if (!s) return ""; const d = new Date(s); return isNaN(d) ? s : d.toLocaleString(); }
function fmtSize(n) { n = +n || 0; const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; } return (i === 0 ? n : n.toFixed(1)) + " " + u[i]; }

/* triage wizard lives in triage.js (loaded separately) */
