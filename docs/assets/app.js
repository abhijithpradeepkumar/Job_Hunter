"use strict";
const STATUSES = ["Saved", "To apply", "Applied", "Interview", "Rejected", "Offer received"];
const LS_KEY = "rjh-status-v1";
let JOBS = [], SUMMARY = {}, LOCAL = {};

const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safeUrl = u => /^https?:\/\//i.test(u || "") ? esc(u) : "#";
const utc = s => s ? new Date(s.replace(" ", "T") + ":00Z") : null;
const fmt = s => { const d = utc(s); return d && !isNaN(d) ? d.toLocaleString([], {dateStyle: "medium", timeStyle: "short"}) : "–"; };
const ago = s => { const d = utc(s); if (!d) return ""; const h = (Date.now() - d) / 36e5;
  return h < 1 ? `${Math.max(1, Math.round(h * 60))} min ago` : h < 48 ? `${Math.round(h)} h ago` : `${Math.round(h / 24)} days ago`; };
const scoreColor = s => s >= 80 ? "var(--good)" : s >= 65 ? "var(--accent2)" : s >= 50 ? "var(--warn)" : "var(--bad)";
const sponClass = s => /explicitly/.test(s) ? "ok" : /Not offered/.test(s) ? "no" : /unclear/.test(s) ? "maybe" : "";

function loadLocal() { try { LOCAL = JSON.parse(localStorage.getItem(LS_KEY) || "{}"); } catch { LOCAL = {}; } }
function saveLocal() { try { localStorage.setItem(LS_KEY, JSON.stringify(LOCAL)); } catch { /* private mode */ } }

async function init() {
  loadLocal();
  try {
    const bust = "?t=" + Date.now();
    const [j, s] = await Promise.all([fetch("data/jobs.json" + bust), fetch("data/summary.json" + bust)]);
    if (!j.ok || !s.ok) throw new Error("data not generated yet");
    JOBS = (await j.json()).jobs || [];
    SUMMARY = await s.json();
  } catch (e) {
    $("#generated").textContent = "No data yet: the first search run has not finished.";
    $("#list").innerHTML = `<div class="empty">No job data yet. Run the "Robotics Job Search" workflow from the Actions tab.</div>`;
    return;
  }
  $("#generated").textContent = `Updated ${fmt(SUMMARY.generated)} (${ago(SUMMARY.generated)})`;
  renderTiles(); fillFilters(); renderList(); renderBoard(); renderGaps(); renderStatus();
  ["#q", "#f-region", "#f-country", "#f-cat", "#f-spon", "#f-min", "#sort", "#f-stale"].forEach(id =>
    $(id).addEventListener("input", () => { $("#minv").textContent = $("#f-min").value; renderList(); }));
  $("#export-csv").addEventListener("click", exportCsv);
  const hash = location.hash.match(/^#job-(\w+)/); if (hash) openJob(hash[1]);
}

function renderTiles() {
  const o = SUMMARY.overview || {};
  const t = [["Total jobs discovered", o.total], ["New in last 24 h", o.new_24h], [`High match (${SUMMARY.high_match_threshold}+)`, o.high_match],
    ["India", o.india], ["International & remote", o.international], ["Applications submitted", o.applications]];
  $("#tiles").innerHTML = t.map(([k, v]) => `<div class="tile"><b>${esc(v ?? 0)}</b><span>${esc(k)}</span></div>`).join("");
}

function fillFilters() {
  const uniq = k => [...new Set(JOBS.map(j => j[k]).filter(Boolean))].sort();
  const add = (sel, vals) => $(sel).insertAdjacentHTML("beforeend", vals.map(v => `<option>${esc(v)}</option>`).join(""));
  add("#f-country", uniq("country")); add("#f-cat", uniq("category")); add("#f-spon", uniq("sponsorship"));
}

function filtered() {
  const q = $("#q").value.trim().toLowerCase(), reg = $("#f-region").value, ctry = $("#f-country").value,
    cat = $("#f-cat").value, spon = $("#f-spon").value, min = +$("#f-min").value, stale = $("#f-stale").checked;
  const out = JOBS.filter(j => (stale || j.status !== "stale") && (!reg || j.region === reg) && (!ctry || j.country === ctry) &&
    (!cat || j.category === cat) && (!spon || j.sponsorship === spon) && (j.match_score || 0) >= min &&
    (!q || `${j.title} ${j.company}`.toLowerCase().includes(q)));
  const s = $("#sort").value;
  out.sort((a, b) => s === "score" ? b.match_score - a.match_score :
    s === "posted" ? (b.date_posted || "").localeCompare(a.date_posted || "") :
    (b.date_discovered || "").localeCompare(a.date_discovered || "") || b.match_score - a.match_score);
  return out;
}

function renderList() {
  const jobs = filtered(), cutoff = Date.now() - 864e5;
  $("#count").textContent = `${jobs.length} of ${JOBS.length} jobs`;
  if (!jobs.length) { $("#list").innerHTML = `<div class="empty">No jobs match these filters.</div>`; return; }
  $("#list").innerHTML = jobs.slice(0, 300).map(j => {
    const isNew = utc(j.date_discovered) > cutoff, st = LOCAL[j.id];
    return `<article class="card" data-id="${esc(j.id)}" tabindex="0">
      <div class="score" style="--p:${+j.match_score || 0};--c:${scoreColor(j.match_score)}"><i>${esc(j.match_score)}</i></div>
      <div><h3>${esc(j.title)}</h3>
        <div class="meta">${esc(j.company)} · ${esc(j.location || j.country)} · ${esc(j.category)}</div>
        <div class="tags">${isNew ? '<span class="tag new">NEW</span>' : ""}
          ${(j.flags || []).map(f => `<span class="tag flag">${esc(f)}</span>`).join("")}
          ${j.region !== "India" ? `<span class="tag ${sponClass(j.sponsorship)}">${esc(j.sponsorship)}</span>` : ""}
          ${j.assistant ? '<span class="tag ok">application pack</span>' : ""}
          ${st ? `<span class="tag">${esc(st)}</span>` : ""}</div></div>
      <div class="side">${esc(j.recommendation)}<br>found ${esc(ago(j.date_discovered))}<br>${esc(j.source)}</div></article>`;
  }).join("");
  document.querySelectorAll(".card").forEach(c => {
    c.addEventListener("click", () => openJob(c.dataset.id));
    c.addEventListener("keydown", e => e.key === "Enter" && openJob(c.dataset.id));
  });
}

const li = arr => (arr && arr.length) ? `<ul>${arr.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="dim">–</p>`;
const chips = (arr, cls = "") => (arr && arr.length) ? `<div class="tags">${arr.map(x => `<span class="tag ${cls}">${esc(x)}</span>`).join("")}</div>` : `<p class="dim">none</p>`;

function openJob(id) {
  const j = JOBS.find(x => x.id === id); if (!j) return;
  const b = j.score_breakdown || {}, max = {robotics: 30, skills: 25, experience: 15, education: 10, location: 10, quality: 10};
  const names = {robotics: "Robotics relevance", skills: "Technical skills", experience: "Experience fit", education: "Education", location: "Location / visa", quality: "Role quality"};
  const a = j.assistant;
  $("#detail-body").innerHTML = `
  <div class="dhead"><div><h2>${esc(j.title)}</h2><div class="meta">${esc(j.company)} · ${esc(j.location)} · ${esc(j.country)}</div>
    <div class="tags"><span class="tag">${esc(j.category)}</span><span class="tag">${esc(j.employment_type || "type n/a")}</span>
    ${j.salary ? `<span class="tag">${esc(j.salary)}</span>` : ""}<span class="tag">posted ${esc(j.date_posted || "n/a")}</span>
    ${j.deadline ? `<span class="tag maybe">deadline ${esc(j.deadline)}</span>` : ""}</div></div>
    <div style="text-align:right"><div class="score" style="--p:${+j.match_score};--c:${scoreColor(j.match_score)};margin-left:auto"><i>${esc(j.match_score)}</i></div>
      <button class="x" aria-label="Close" onclick="document.getElementById('detail').close()">×</button></div></div>
  <div class="dbody">
    <p><b>${esc(j.recommendation)}</b></p>
    <p><a class="btn" href="${safeUrl(j.url)}" target="_blank" rel="noopener noreferrer">Open original advert & apply ↗</a>
      ${a && a.docx ? ` <a class="btn ghost" href="${esc(a.docx)}" download>⬇ Application pack (.docx)</a>` : ""}
      <select id="d-status" aria-label="My status"><option value="">My status…</option>${STATUSES.map(s => `<option ${LOCAL[j.id] === s ? "selected" : ""}>${s}</option>`).join("")}</select></p>
    <h3>Score breakdown</h3><div class="bars">${Object.keys(max).map(k => `<span>${names[k]}</span><div class="bar"><i style="width:${100 * (b[k] || 0) / max[k]}%"></i></div><span class="mono">${esc(b[k])}/${max[k]}</span>`).join("")}</div>
    <div class="grid2"><div><h3>Why it matches</h3>${li(j.why_match)}<h3>Experience</h3><p>${esc(j.experience_required)}. ${esc(j.education_note)}</p>${li(j.experience_gaps)}</div>
      <div><h3>International</h3><ul><li>Sponsorship: <b>${esc(j.sponsorship)}</b>${j.sponsorship_evidence ? ` <span class="dim">(“${esc(j.sponsorship_evidence)}”)</span>` : ""}</li>
        <li>Relocation help: ${esc(j.relocation)}</li><li>International applicants: ${esc(j.international_applicants)}</li>
        <li>Existing work authorisation required: ${esc(j.work_authorisation_required)}</li><li>Language: ${esc(j.language_requirements)}</li><li>Work mode: ${esc(j.work_mode)}</li></ul></div></div>
    <div class="grid2"><div><h3>Skills you match</h3>${chips(j.matched_skills, "ok")}${(j.learning_skills || []).length ? `<p class="small dim">Learning:</p>${chips(j.learning_skills, "maybe")}` : ""}</div>
      <div><h3>Missing skills</h3>${chips(j.missing_skills, "no")}</div></div>
    <h3>Recommended preparation</h3>${li(j.preparation)}
    ${a ? `<h3>Application assistant</h3>
      <p><b>CV version:</b> ${esc(a.cv_version)}</p><p><b>Projects to highlight:</b></p>${li(a.projects_to_highlight)}
      <p><b>CV keywords:</b></p>${li(a.cv_keywords)}<p><b>Interview topics:</b></p>${li(a.interview_topics)}
      <p><b>Skills to revise:</b> ${esc((a.skills_to_revise || []).join(", ") || "–")}</p>
      <p><b>Cover letter draft</b> (fill in placeholders and edit before using) <button class="link" data-copy="letter">copy</button></p><pre class="letter" id="letter">${esc(a.cover_letter)}</pre>
      <p><b>Short email draft</b> <button class="link" data-copy="email">copy</button></p><pre class="letter" id="email">${esc(a.email)}</pre>` : ""}
    <h3>Full description</h3><div class="desc">${esc(j.description)}</div>
    <p class="small dim">Source: ${esc(j.source)} · discovered ${esc(fmt(j.date_discovered))} · last checked ${esc(fmt(j.last_checked))} · ID ${esc(j.id)}</p>
  </div>`;
  $("#d-status").addEventListener("change", e => { e.target.value ? LOCAL[j.id] = e.target.value : delete LOCAL[j.id]; saveLocal(); renderBoard(); renderList(); });
  document.querySelectorAll("[data-copy]").forEach(btn => btn.addEventListener("click", () =>
    navigator.clipboard?.writeText(document.getElementById(btn.dataset.copy).textContent).then(() => btn.textContent = "copied")));
  const d = $("#detail"); if (!d.open) d.showModal();
  history.replaceState(null, "", "#job-" + j.id);
}
$("#detail").addEventListener("close", () => history.replaceState(null, "", location.pathname));
$("#detail").addEventListener("click", e => { if (e.target.id === "detail") e.target.close(); });

function renderBoard() {
  const cols = Object.fromEntries(STATUSES.map(s => [s, []]));
  (SUMMARY.tracker || []).forEach(r => { const s = STATUSES.find(x => x.toLowerCase() === (r.Status || "").toLowerCase()) || "Saved";
    cols[s].push(`<div class="mini xl" title="From Excel tracker"><b>${esc(r.Position)}</b><small>${esc(r.Company)} · Excel</small></div>`); });
  Object.entries(LOCAL).forEach(([id, s]) => { const j = JOBS.find(x => x.id === id); if (j && cols[s])
    cols[s].push(`<div class="mini" data-id="${esc(id)}"><b>${esc(j.title)}</b><small>${esc(j.company)} · ${esc(j.match_score)}%</small></div>`); });
  $("#board").innerHTML = STATUSES.map(s => `<div class="col"><h4>${s}<span>${cols[s].length}</span></h4>${cols[s].join("") || '<p class="small dim">–</p>'}</div>`).join("");
  document.querySelectorAll(".mini[data-id]").forEach(m => m.addEventListener("click", () => openJob(m.dataset.id)));
}

function exportCsv() {
  const q = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const rows = [["Job ID", "Company", "Position", "Location", "Apply URL", "Status"]];
  Object.entries(LOCAL).forEach(([id, s]) => { const j = JOBS.find(x => x.id === id); if (j) rows.push([id, j.company, j.title, j.location, j.url, s]); });
  const blob = new Blob([rows.map(r => r.map(q).join(",")).join("\n")], {type: "text/csv"});
  const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(blob), download: "tracker_statuses.csv"});
  a.click(); URL.revokeObjectURL(a.href);
}

function renderGaps() {
  const g = SUMMARY.skill_gaps || [];
  if (!g.length) { $("#gaps").innerHTML = `<div class="empty">Not enough robotics jobs yet.</div>`; return; }
  const top = Math.max(...g.map(x => x.count));
  $("#gaps").innerHTML = g.slice(0, 15).map(x => `<div class="gap"><b>${esc(x.skill)}</b><div class="bar"><i style="width:${100 * x.count / top}%"></i></div>
    <span class="mono">${esc(x.count)}</span>${x.tip ? `<small>${esc(x.tip)}</small>` : ""}</div>`).join("");
}

function renderStatus() {
  const s = SUMMARY.status || {};
  const t = [["Last successful search", fmt(s.last_successful_search)], ["Next scheduled search", fmt(s.next_scheduled_search)],
    ["Last run", `${fmt(s.last_run)} · ${s.last_run_ok ? "OK" : "had problems"}`], ["Active sources", s.active_sources ?? 0]];
  $("#sys").innerHTML = t.map(([k, v]) => `<div class="tile"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");
  const src = Object.entries(s.sources || {});
  $("#sources").innerHTML = `<tr><th>Source</th><th>Status</th><th>Jobs</th><th>Last run</th><th>Note</th></tr>` + src.map(([n, v]) => {
    const st = v.enabled === false ? "disabled" : (v.last_status || "not run");
    const cls = ["ok", "partial", "failed"].includes(st) ? "st-" + st : "st-other";
    return `<tr><td>${esc(n)}</td><td class="${cls}">${esc(st)}</td><td>${esc(v.jobs_found ?? "")}</td><td>${esc(ago(v.last_run))}</td>
      <td class="small">${esc(v.error || (v.warnings || []).slice(0, 2).join("; "))}</td></tr>`; }).join("");
  const errs = s.recent_errors || [];
  $("#errors").innerHTML = errs.length ? errs.map(e => `<li>${esc(fmt(e.time))}: ${esc(e.message)}</li>`).join("") : "<li>No recent errors.</li>";
}

init();
