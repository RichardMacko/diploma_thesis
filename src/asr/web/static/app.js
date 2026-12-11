"use strict";
const $ = (s, r = document) => r.querySelector(s);
const app = $("#app");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const api = async (path, opts) => { const r = await fetch(path, opts); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; };
let timer = null;
const STAGES = [["prepare","Prepare sandbox & environment"],["analyze","Analyse repository & bug"],["select","Select skills & strategy"],
  ["generate_test","Generate test, run on buggy"],["repair","Generate & validate repair"],["improve","Mutation-guided improvement"],
  ["regression","Regression validation"],["review","Review"],["diagnose","Diagnose (agent side)"],["evaluate","Hidden evaluation (oracle)"]];

function chip(v, kind) {
  if (v === true) return `<span class="chip ok">yes</span>`;
  if (v === false) return `<span class="chip bad">no</span>`;
  if (v === null || v === undefined) return `<span class="chip">n/a</span>`;
  return `<span class="chip ${kind || ""}">${esc(v)}</span>`;
}
function statusChip(s) {
  const k = {"agent-completed":"ok", running:"run", error:"bad", aborted:"bad", "agent-incomplete":"warn"}[s] || "";
  return `<span class="chip ${k}">${esc(s)}</span>`;
}
function mutChip(s) { return `<span class="chip ${({killed:"ok",survived:"bad",invalid:"warn"})[s] || ""}">${esc(s)}</span>`; }
function diffHtml(d) {
  return `<pre class="code diff">${esc(d).split("\n").map(l => l.startsWith("+") && !l.startsWith("+++") ? `<span class="add">${l}</span>` :
    l.startsWith("-") && !l.startsWith("---") ? `<span class="del">${l}</span>` : l.startsWith("@@") ? `<span class="hunk">${l}</span>` : l).join("\n")}</pre>`;
}
function modal(title, body) { $("#modal-title").textContent = title; $("#modal-body").textContent = body; $("#modal").classList.remove("hidden"); }
$("#modal-close").onclick = () => $("#modal").classList.add("hidden");
function setNav(n) { document.querySelectorAll("nav a").forEach(a => a.classList.toggle("active", a.dataset.nav === n)); }

/* ------------------------------------------------------------------ shared helpers (overhaul) */
function fmtDuration(sec) {
  if (sec == null) return "";
  const m = Math.round(sec / 60);
  return m < 1 ? `${Math.round(sec)} s` : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}
function fmtDate(iso) { return iso ? String(iso).slice(0, 10) : ""; }
function inlineMd(s) {
  return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a class="link" href="$2" target="_blank" rel="noopener">$1</a>');
}
/** A small Markdown renderer for the run reports: headings, lists, tables, code blocks, rules, paragraphs. */
function md(text) {
  const lines = String(text || "").replace(/\r/g, "").split("\n"), out = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) {
      const buf = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++; out.push(`<pre class="code">${esc(buf.join("\n"))}</pre>`); continue;
    }
    const h = l.match(/^(#{1,4})\s+(.*)$/);
    if (h) { const n = Math.min(h[1].length + 1, 4); out.push(`<h${n}>${inlineMd(h[2])}</h${n}>`); i++; continue; }
    if (/^\s*---+\s*$/.test(l)) { out.push("<hr>"); i++; continue; }
    if (/^\s*\|/.test(l)) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = rows.filter((r, k) => !(k === 1 && /^[\s|:\-]+$/.test(r)));
      out.push(`<table><thead><tr>${cells(body[0]).map(c => `<th>${inlineMd(c)}</th>`).join("")}</tr></thead><tbody>` +
        body.slice(1).map(r => `<tr>${cells(r).map(c => `<td>${inlineMd(c)}</td>`).join("")}</tr>`).join("") + "</tbody></table>");
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const items = [];
      while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        const m = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
        if (m) items.push({depth: Math.floor(m[1].length / 2), text: m[3]}); else items[items.length - 1].text += " " + lines[i].trim();
        i++;
      }
      out.push("<ul>" + items.map(it => `<li style="margin-left:${it.depth * 18}px">${inlineMd(it.text)}</li>`).join("") + "</ul>");
      continue;
    }
    if (!l.trim()) { i++; continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*\||\s*([-*]|\d+\.)\s+|\s*---+\s*$)/.test(lines[i])) para.push(lines[i++].trim());
    out.push(`<p>${inlineMd(para.join(" "))}</p>`);
  }
  return `<div class="md">${out.join("\n")}</div>`;
}
/** The text of one "### F1 ..." section of a report. */
function reportSection(report, fid) {
  const lines = String(report || "").split("\n"), start = lines.findIndex(l => new RegExp(`^###\\s+${fid}\\b`).test(l));
  if (start < 0) return "";
  let end = lines.findIndex((l, k) => k > start && /^#{2,3}\s/.test(l));
  if (end < 0) end = lines.length;
  return lines.slice(start + 1, end).join("\n").trim();
}
function shortTest(t) {
  const [file, name] = String(t).split("::");
  return name ? `${file.split("/").pop()}::${name}` : file;
}
/** Horizontal bar chart (SVG). rows: [{label, values: [n...]}], series: [{name, color}] */
function barChart(rows, series, {width = 640, bar = 16, gap = 10, label = 170} = {}) {
  const max = Math.max(1, ...rows.flatMap(r => r.values)), group = series.length * bar + (series.length - 1) * 3;
  const h = rows.length * (group + gap) + 8, plot = width - label - 40;
  const body = rows.map((r, k) => {
    const y0 = 4 + k * (group + gap);
    return `<text x="${label - 10}" y="${y0 + group / 2 + 4}" text-anchor="end">${esc(r.label)}</text>` + r.values.map((v, s) => {
      const y = y0 + s * (bar + 3), w = Math.max(v ? 3 : 0, plot * v / max);
      return `<rect x="${label}" y="${y}" width="${w}" height="${bar}" rx="3" fill="${series[s].color}"><title>${esc(series[s].name)}: ${v}</title></rect>
        <text class="val" x="${label + w + 6}" y="${y + bar - 4}">${v}</text>`;
    }).join("");
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${width} ${h}" width="100%" role="img">${body}</svg>
    <div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>`;
}
const STATUS_COLOR = {pass: "#1f8a4c", fail: "#c0392b"};
/** One square per test run of a whole-repository run, in order; runs on the fixed copy are marked. */
function timelineChart(rows) {
  if (!rows.length) return `<p class="muted small">No test runs recorded.</p>`;
  const size = 18, step = 23, perRow = 48, lines = Math.ceil(rows.length / perRow), w = perRow * step + 10, h = lines * (step + 14) + 4;
  const cells = rows.map((r, k) => {
    const x = 4 + (k % perRow) * step, y = 4 + Math.floor(k / perRow) * (step + 14), c = STATUS_COLOR[r.status] || "#b7791f";
    return `<g><title>#${k + 1} ${esc(r.ts.slice(11, 16))} ${r.fix ? "fixed copy" : "repository"}: ${esc(r.status)}\n${esc(r.args)}</title>
      <rect x="${x}" y="${y}" width="${size}" height="${size}" rx="4" fill="${c}" ${r.fix ? 'stroke="#2f5bd3" stroke-width="3"' : ""}/>
      ${r.fix ? `<text x="${x + size / 2}" y="${y + size + 11}" text-anchor="middle" style="font-size:9px;fill:#2f5bd3;font-weight:700">fix</text>` : ""}</g>`;
  }).join("");
  const n = s => rows.filter(r => r.status === s).length, other = rows.length - n("pass") - n("fail"), fixes = rows.filter(r => r.fix).length;
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" width="100%" style="max-width:${w}px">${cells}</svg>
    <div class="legend"><span><i style="background:#1f8a4c"></i>pass (${n("pass")})</span><span><i style="background:#c0392b"></i>fail (${n("fail")})</span>
    <span><i style="background:#b7791f"></i>error / other (${other})</span><span><i style="background:#fff;border:3px solid #2f5bd3"></i>run on the fixed copy (${fixes})</span></div>`;
}
function patternChip(p) {
  const k = p.result === "bug" ? "bad" : p.result === "held" ? "ok" : "";
  return `<span class="chip ${k}" title="${esc((p.tests || []).join("\n"))}">${esc(p.pattern)} ${esc(p.result === "bug" ? "found a bug" : p.result)}</span>`;
}

/* ------------------------------------------------------------------ dashboard */
async function viewDashboard() {
  setNav("dash");
  const [tasks, runs] = await Promise.all([api("/api/tasks"), api("/api/runs")]);
  const repoRuns = runs.filter(r => r.kind === "repository"), taskRuns = runs.filter(r => r.kind !== "repository");
  const sum = f => repoRuns.reduce((a, r) => a + (f(r.outcome || {}) || 0), 0);
  const findings = sum(o => o.findings), applied = sum(o => (o.decisions || {}).apply), newTests = sum(o => (o.new_test_files || []).length);
  const reproduced = taskRuns.filter(r => (r.outcome || {}).test_reproduces_bug === true).length;
  const repaired = taskRuns.filter(r => (r.outcome || {}).repair_validated === true).length;
  const oracle = taskRuns.filter(r => (r.evaluation || {}).hidden_tests_pass_on_agent_repair === true).length;
  const chartRows = repoRuns.filter(r => r.status === "finished" && (r.outcome || {}).suitable !== false).slice().reverse().map(r => ({
    label: `${r.project} (${fmtDate(r.started)})`, values: [(r.outcome || {}).findings || 0, ((r.outcome || {}).new_test_files || []).length]}));
  app.innerHTML = `
  <div class="pagehead"><div><h1>Experiments</h1><div class="sub">Whole-repository runs look for unknown interruption-safety bugs; task experiments re-find a known, already fixed bug and are judged by a hidden oracle.</div></div></div>
  <div class="grid g5">
    <div class="card kpi accent"><span class="v">${new Set(repoRuns.map(r => r.project)).size}</span><span class="l">repositories examined</span></div>
    <div class="card kpi bad"><span class="v">${findings}</span><span class="l">bugs proven by a failing test</span></div>
    <div class="card kpi ok"><span class="v">${applied}</span><span class="l">fixes accepted by you</span></div>
    <div class="card kpi"><span class="v">${newTests}</span><span class="l">new test files</span></div>
    <div class="card kpi"><span class="v">${taskRuns.length}</span><span class="l">task experiments</span></div>
  </div>
  <div class="grid g2 section">
    <div class="card"><h2>Proven bugs and new tests per repository run</h2>${chartRows.length ? barChart(chartRows, [{name: "proven bugs", color: "#c0392b"}, {name: "new test files", color: "#2f5bd3"}]) : `<p class="muted">none yet</p>`}</div>
    <div class="card"><h2>Task experiments: known bugs, hidden oracle</h2>${taskRuns.length ? barChart([
        {label: "runs", values: [taskRuns.length]}, {label: "test reproduces bug", values: [reproduced]},
        {label: "repair validated", values: [repaired]}, {label: "oracle tests pass", values: [oracle]}],
        [{name: "task experiments", color: "#4a6fdc"}]) : `<p class="muted">none yet</p>`}</div>
  </div>
  <div class="card section"><h2>Whole-repository runs</h2>
    ${repoRuns.length ? `<table><thead><tr><th>Project</th><th>Started</th><th>Status</th><th>Result</th><th>Model</th><th>Duration</th></tr></thead><tbody>
    ${repoRuns.map(r => { const o = r.outcome || {};
      const res = o.suitable === false ? chip("not suitable", "warn") : `${chip((o.findings ?? 0) + " proven bug(s)", o.findings ? "bad" : "ok")} ${chip((o.decisions || {}).apply ? (o.decisions.apply + " fix(es) accepted") : "no fix", (o.decisions || {}).apply ? "ok" : "")} ${chip((o.new_test_files || []).length + " test file(s)")}`;
      return `<tr class="click" data-id="${esc(r.run_id)}"><td><b>${esc(r.project)}</b><div class="small muted">${esc(r.run_id)}</div></td>
        <td class="small">${esc(fmtDate(r.started))}</td><td>${statusChip(r.status)}</td><td>${res}</td><td class="small">${esc(r.model || "")}</td><td class="small">${esc(fmtDuration(r.seconds))}</td></tr>`; }).join("")}
    </tbody></table>` : `<p class="muted">No whole-repository runs yet. Start one in the terminal: <code>asr run &lt;project&gt;</code>.</p>`}
  </div>
  <div class="grid side section">
    <div class="card">
      <h2>New task experiment</h2>
      <label>Task</label><select id="f-task">${tasks.map(t => `<option value="${esc(t.id)}">${esc(t.id)}</option>`).join("")}</select>
      <div id="task-desc" class="small muted" style="margin-top:6px"></div>
      <label>LLM provider</label>
      <select id="f-provider"><option value="claude-code">Claude Code (headless, no tools)</option><option value="anthropic">Claude API (SDK)</option><option value="replay">Replay recorded run</option></select>
      <label>Model</label><input id="f-model" type="text" value="sonnet">
      <div id="replay-box" style="display:none"><label>Replay source run</label><select id="f-replay">${taskRuns.map(r => `<option>${esc(r.run_id)}</option>`).join("")}</select></div>
      <label>Experience from earlier runs</label><select id="f-exp"><option value="latest">on: knowledge/experience.md (default)</option><option value="off">off (no experience)</option></select>
      <label>Max improvement iterations</label><input id="f-iter" type="number" min="0" max="6" value="3">
      <label>Options &amp; ablations</label>
      <div class="check"><input type="checkbox" id="f-eval" checked> hidden evaluation after the run</div>
      <div class="check"><input type="checkbox" id="f-noimp"> disable mutation-guided improvement</div>
      <div class="check"><input type="checkbox" id="f-nostrat"> rule-based strategy only (no model choice)</div>
      <button class="primary" id="f-start">Start experiment</button>
      <p class="small muted">Runs execute for real: Docker sandboxes, pytest, mutants. A run takes several minutes.</p>
    </div>
    <div class="card"><h2>Task experiments</h2>
      ${taskRuns.length ? `<table><thead><tr><th>Task</th><th>Status</th><th>Test reproduces</th><th>Repair</th><th>Mutation score</th><th>Oracle tests</th><th>Duration</th></tr></thead><tbody>
      ${taskRuns.map(r => { const o = r.outcome || {}, e = r.evaluation || {}; return `<tr class="click" data-id="${esc(r.run_id)}">
        <td><b>${esc(r.task)}</b><div class="small muted">${esc(r.run_id)} &middot; ${esc(r.model || "")}</div></td><td>${statusChip(r.status)}</td>
        <td>${chip(o.test_reproduces_bug)}</td><td>${chip(o.repair_validated)}</td>
        <td>${o.mutation_score == null ? chip(null) : chip(Math.round(o.mutation_score * 100) + "%", o.mutation_score === 1 ? "ok" : "warn")}</td>
        <td>${chip(e.hidden_tests_pass_on_agent_repair)}</td><td class="small">${esc(fmtDuration(r.seconds))}</td></tr>`; }).join("")}</tbody></table>`
      : `<p class="muted">No task experiments yet.</p>`}
    </div>
  </div>`;
  const desc = () => { const t = tasks.find(t => t.id === $("#f-task").value); $("#task-desc").innerHTML = t ? `${esc(t.bug_title)}<br>${esc(t.repository)} @ ${esc(t.revision.slice(0,10))} <span class="chip">${esc(t.split)}</span>` : ""; };
  $("#f-task").onchange = desc; desc();
  $("#f-provider").onchange = () => { const p = $("#f-provider").value; $("#replay-box").style.display = p === "replay" ? "" : "none";
    $("#f-model").value = p === "anthropic" ? "claude-opus-5-5" : p === "claude-code" ? "sonnet" : ""; };
  document.querySelectorAll("tr.click").forEach(tr => tr.onclick = () => location.hash = `#/run/${tr.dataset.id}`);
  $("#f-start").onclick = async () => {
    $("#f-start").disabled = true;
    try {
      const body = {task: $("#f-task").value, provider: $("#f-provider").value, model: $("#f-model").value,
        replay: $("#f-replay")?.value, max_improve: +$("#f-iter").value, no_eval: !$("#f-eval").checked, experience: $("#f-exp").value,
        disable_stage: [$("#f-noimp").checked && "improve", $("#f-nostrat").checked && "strategy"].filter(Boolean)};
      const r = await api("/api/runs", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
      location.hash = `#/run/${r.run_id}`;
    } catch (e) { alert(e.message); $("#f-start").disabled = false; }
  };
}

/* ------------------------------------------------------------------ run view */
async function viewRun(id) {
  setNav("dash");
  let after = 0, events = [], data = null, tab = "outcome", repoTab = "findings";
  app.innerHTML = `<p class="muted">Loading run...</p>`;
  const stageState = () => {
    const st = {};
    for (const e of events) {
      if (e.kind === "stage_start") st[e.stage] = {status: "running"};
      if (e.kind === "stage_end") st[e.stage] = {status: e.data.status, seconds: e.data.seconds};
    }
    return st;
  };
  const renderRepository = (run, o) => {
    const u = run.usage || {}, files = data?.files || {}, report = data?.report || "";
    const findings = run.findings || [], patterns = run.patterns_used || [], lessons = run.lessons || [], props = run.battery_proposals || [];
    const applied = (o.decisions || {}).apply || 0;
    const findingCard = f => {
      const detail = reportSection(report, f.id);
      return `<div class="finding"><div class="fhead"><span class="fid">${esc(f.id)}</span><div style="flex:1;min-width:0">
        <div class="ftitle">${inlineMd(f.title)}</div>
        <div class="meta">${chip(f.decision === "apply" ? "fix accepted" : (f.decision || "no decision"), f.decision === "apply" ? "ok" : "warn")}
          ${(f.patterns || []).map(p => `<span class="chip">pattern ${esc(p)}</span>`).join("")}</div>
        ${(f.tests || []).length ? `<div class="small muted" style="margin-top:8px">Test that proves it (fails before the fix, passes after it):</div>${f.tests.map(t => `<div><span class="testname" title="${esc(t)}">${esc(shortTest(t))}</span></div>`).join("")}` : ""}
        ${detail ? `<details style="margin-top:8px"><summary class="small link">Why it is a bug and how it was fixed</summary>${md(detail)}</details>` : ""}
      </div></div></div>`;
    };
    const tabs = [["findings", "Findings"], ["report", "Full report"], ["tests", "New tests"], ["fixes", "Accepted fixes"], ["learning", "What the run proposes to learn"]];
    const body = {
      findings: () => (findings.length ? findings.map(findingCard).join("") :
        `<p class="muted">${o.suitable === false ? "The run judged the repository unsuitable (see the report)." : "No bug was proven in this run. The new tests document what holds."}</p>`),
      report: () => report ? md(report) : `<p class="muted">no report</p>`,
      tests: () => files["new-tests.diff"] ? diffHtml(files["new-tests.diff"]) : `<p class="muted">no new tests</p>`,
      fixes: () => files["accepted-fixes.diff"] ? diffHtml(files["accepted-fixes.diff"]) : `<p class="muted">no accepted fixes</p>`,
      learning: () => `<h3>Proposed test patterns for the battery (${props.length})</h3>${props.map(p => `<div class="pattern" style="margin-bottom:8px"><b>${inlineMd(p.title)}</b>${md(p.text || "")}</div>`).join("") || `<p class="muted">none</p>`}
        <h3>Lessons for the experience (${lessons.length})</h3>${lessons.map(l => `<div class="pattern" style="margin-bottom:8px"><b>${inlineMd(l.title)}</b> ${l.kind ? chip(l.kind) : ""}<p class="small">${inlineMd(l.lesson || "")}</p></div>`).join("") || `<p class="muted">none</p>`}
        <p class="small"><a class="link" href="#/knowledge">Decide about them on the Review page &rarr;</a></p>`,
    };
    app.innerHTML = `
    <div class="pagehead">
      <div><h1>${esc(run.task?.project || run.task?.id || id)} ${statusChip(run.status)}</h1>
      <div class="sub">whole-repository run &middot; ${esc(run.task?.repository || "")} @ <code>${esc((run.task?.revision || "").slice(0, 12))}</code>
      &middot; ${esc(fmtDate(run.started))} &middot; model ${esc(run.provider?.model || "")}</div></div>
      <a class="link" href="#/">&larr; all experiments</a>
    </div>
    <div class="grid g5">
      <div class="card kpi bad"><span class="v">${esc(o.findings ?? 0)}</span><span class="l">bugs proven by a failing test</span></div>
      <div class="card kpi ok"><span class="v">${applied}</span><span class="l">fixes accepted by you</span></div>
      <div class="card kpi accent"><span class="v">${(o.new_test_files || []).length}</span><span class="l">new test files</span></div>
      <div class="card kpi"><span class="v">${esc(o.test_runs ?? (data?.timeline || []).length)}</span><span class="l">test runs</span></div>
      <div class="card kpi"><span class="v">${esc(fmtDuration(run.seconds))}</span><span class="l">duration</span></div>
    </div>
    <div class="card section"><h2>Test runs in order</h2><p class="small muted" style="margin-top:-6px">Each square is one run of the tests; hover for the command. Red runs before a fix are the evidence of a bug.</p>${timelineChart(data?.timeline || [])}</div>
    <div class="grid g2 section">
      <div class="card"><h2>Test patterns used</h2><p class="small muted" style="margin-top:-6px">General test scenarios that the model turned into concrete tests.</p>
        ${patterns.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px">${patterns.map(patternChip).join("")}</div>` : `<p class="muted small">not recorded for this run</p>`}
        <div class="legend"><span><i style="background:#c0392b"></i>the pattern's test found a bug</span><span><i style="background:#1f8a4c"></i>the code held</span></div></div>
      <div class="card"><h2>Changed files</h2>
        ${(o.new_test_files || []).length ? `<h3>New test files</h3>${o.new_test_files.map(t => `<div><span class="testname">${esc(t)}</span></div>`).join("")}` : ""}
        ${(o.accepted_fix_files || []).length ? `<h3>Files changed by accepted fixes</h3>${o.accepted_fix_files.map(t => `<div><span class="testname">${esc(t)}</span></div>`).join("")}` : ""}
      </div>
    </div>
    <div class="tabs">${tabs.map(([k, t]) => `<button data-tab="${k}" class="${k === repoTab ? "active" : ""}">${t}</button>`).join("")}</div>
    <div class="card">${body[repoTab]()}</div>`;
    document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => { repoTab = b.dataset.tab; render(); });
  };
  const render = () => {
    const run = data?.run || {}, ev = data?.evaluation, o = run.outcome || {}, st = stageState();
    if (run.kind === "repository") return renderRepository(run, o);
    const live = run.status === "running";
    const s = ev?.summary || {};
    app.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
      <div><h1>${esc(run.task?.id || id)} ${statusChip(run.status)}</h1>
      <div class="muted small">${esc(id)} &middot; ${esc(run.task?.repository || "")} @ ${esc((run.task?.revision || "").slice(0,12))}
      &middot; ${esc(run.provider?.provider || "")} ${esc((run.llm?.models || []).join(", ") || run.provider?.model || "")}
      ${run.llm ? `&middot; ${run.llm.calls} LLM calls${run.llm.cost_usd != null ? `, $${run.llm.cost_usd}` : ""}` : ""}</div></div>
      <a class="link" href="#/">&larr; all experiments</a>
    </div>
    <div class="grid g4" style="margin-top:14px">
      <div class="card kpi"><span class="l">Test reproduces bug (buggy snapshot)</span><span class="v">${chip(o.test_reproduces_bug)}</span></div>
      <div class="card kpi"><span class="l">Repair validated by test</span><span class="v">${chip(o.repair_validated)}</span></div>
      <div class="card kpi"><span class="l">Mutation score (repaired code)</span><span class="v">${o.mutation_score == null ? chip(null) : esc(Math.round(o.mutation_score*100) + "%")} <span class="small muted">${o.mutation_counts ? `${o.mutation_counts.killed} killed / ${o.mutation_counts.survived} survived` : ""}</span></span></div>
      <div class="card kpi oracle"><span class="l">Hidden reference tests on agent repair</span><span class="v">${chip(s.hidden_tests_pass_on_agent_repair)}</span></div>
    </div>
    <div class="grid side" style="margin-top:16px">
      <div class="card"><h2>Pipeline</h2><ul class="stages">${STAGES.map(([k, t]) => { const x = st[k] || {};
        return `<li class="${esc(x.status || "")}"><span>${esc(t)}</span><span class="small muted">${x.status === "running" ? "running..." : x.status ? `${esc(x.status)} ${x.seconds != null ? x.seconds + "s" : ""}` : ""}</span></li>`; }).join("")}</ul>
        ${run.stop_reason ? `<p class="notice">${esc(run.stop_reason)}</p>` : ""}${run.error ? `<p class="notice">${esc(run.error.split("\n")[0])}</p>` : ""}</div>
      <div class="card"><h2>Live event log ${live ? `<span class="chip run">live</span>` : ""}</h2><div class="log" id="log">${events.map(e =>
        `<div class="${e.kind === "stage_start" || e.kind === "stage_end" ? "st" : e.kind === "warning" ? "warn" : e.kind === "error" ? "err" : ""}"><span class="ts">${esc(e.ts.slice(11,19))}</span> ${e.stage ? `[${esc(e.stage)}] ` : ""}${esc(e.message)}</div>`).join("")}</div></div>
    </div>
    ${live ? "" : renderTabs(run, ev, tab)}`;
    const log = $("#log"); if (log) log.scrollTop = log.scrollHeight;
    document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.tab; render(); });
    document.querySelectorAll("[data-art]").forEach(a => a.onclick = async () => { const r = await api(`/api/runs/${id}/artifact?path=${encodeURIComponent(a.dataset.art)}`); modal(r.path, r.content); });
    const rb = $("#btn-report"); if (rb) rb.onclick = () => modal(`report.md - ${id}`, data?.report || "no report yet");
    const lb = $("#btn-lessons"); if (lb) lb.onclick = async () => { try { const r = await api(`/api/runs/${id}/lessons`, {method: "POST", body: "{}"}); alert(`Extracted ${r.lessons.length} lesson(s):\n` + r.lessons.join("\n")); } catch (e) { alert(e.message); } };
  };
  const tick = async () => {
    try {
      const ne = await api(`/api/runs/${id}/events?after=${after}`);
      if (ne.length) { events = events.concat(ne); after = ne[ne.length - 1].seq; }
      data = await api(`/api/runs/${id}`);
      render();
      if (data.run?.status === "running") timer = setTimeout(tick, 1500);
    } catch (e) { app.innerHTML = `<p class="notice">${esc(e.message)}</p>`; }
  };
  tick();

  function renderTabs(run, ev, tab) {
    const tabs = [["outcome","Outcome"],["analysis","Analysis & strategy"],["test","Tests"],["mutation","Mutation loop"],["repair","Repair & regression"],["oracle","Hidden evaluation"],["records","Records"]];
    return `<div class="tabs">${tabs.map(([k, t]) => `<button data-tab="${k}" class="${k === tab ? "active" : ""}">${t}</button>`).join("")}</div>
      <div class="card">${({outcome: tOutcome, analysis: tAnalysis, test: tTest, mutation: tMutation, repair: tRepair, oracle: tOracle, records: tRecords})[tab](run, ev)}</div>`;
  }
  function tOutcome(run, ev) {
    const o = run.outcome || {}, s = ev?.summary || {}, rv = run.agent?.review || {};
    return `<div class="grid g2"><div><h3>Agent-side (real executions on the agent's sandbox)</h3><div class="kv">
      <div>Test reproduces bug</div><div>${chip(o.test_reproduces_bug)}</div><div>Repair validated</div><div>${chip(o.repair_validated)}</div>
      <div>Mutation score</div><div>${esc(o.mutation_score)} ${esc(JSON.stringify(o.mutation_counts || ""))}</div>
      <div>Improvements accepted</div><div>${esc(o.improvements_accepted)}</div><div>Regression</div><div>${chip(o.regression_status, o.regression_status === "clean" ? "ok" : "warn")}</div></div>
      <h3>Model review</h3><div class="kv"><div>Restored invariants</div><div>${esc((rv.restored_invariants || []).join("; "))}</div>
      <div>Mechanism</div><div>${esc(rv.mechanism)}</div><div>Risk on normal path</div><div>${esc(rv.non_interrupted_path_risk)}</div>
      <div>Sibling paths</div><div>${esc((rv.sibling_paths || []).join("; "))}</div><div>Unverified</div><div>${esc((rv.unverified || []).join("; "))}</div><div>Confidence</div><div>${esc(rv.confidence)}</div></div></div>
      <div class="oracle card"><h3>Hidden evaluation (oracle, after the run)</h3>${ev ? `<div class="kv">
      <div>Agent test on upstream buggy/fixed</div><div>${chip(s.agent_test_verdict, s.agent_test_verdict === "detects-bug" ? "ok" : "bad")}</div>
      <div>Agent test vs upstream-fix mutants</div><div>${esc(s.agent_test_mutation)}</div><div>Reference tests vs same mutants</div><div>${esc(s.hidden_test_mutation)}</div>
      <div>Reference tests on agent repair</div><div>${chip(s.hidden_tests_pass_on_agent_repair)}</div><div>Oracle sanity</div><div>${chip(s.oracle_valid)}</div>
      <div>Same functions changed as upstream</div><div>${chip(s.same_functions)}</div></div>` : `<p class="muted">Not evaluated.</p>`}
      <p><a class="link" href="#/knowledge">Review what this run can teach &rarr;</a></p></div></div>`;
  }
  function tAnalysis(run) {
    const a = run.agent?.analysis || {}, m = a.model || {}, st = run.agent?.strategy || {}, ch = st.choice || {};
    const sel = run.skill_selection || {};
    return `<div class="grid g2"><div><h3>Model analysis</h3><div class="kv"><div>Trigger</div><div>${chip(m.trigger)}</div><div>Timing</div><div>${chip(m.timing)}</div>
      <div>Resource</div><div>${esc(m.resource)}</div><div>Consequences</div><div>${(m.consequences || []).map(c => chip(c)).join(" ")}</div>
      <div>Summary</div><div>${esc(m.summary)}</div><div>Invariants</div><div>${(m.invariants || []).map(esc).join("<br>")}</div>
      <div>Suspected locations</div><div>${(m.suspected_locations || []).map(l => `${esc(l.function)} <span class="muted small">${esc(l.reason)}</span>`).join("<br>")}</div></div>
      <h3>Static facts (framework)</h3><pre class="code">${esc((a.static?.interruption_facts || []).join("\n"))}</pre></div>
      <div><h3>Strategy selection</h3><table><thead><tr><th>Strategy</th><th>Rule score</th><th>Experience</th><th>Reasons</th></tr></thead><tbody>
      ${(st.candidates || []).map(c => `<tr><td>${c.name === ch.strategy ? "<b>" + esc(c.name) + "</b> " + chip("chosen", "ok") : esc(c.name)}</td><td>${c.rule_score ?? c.score}</td><td class="small">${c.experience ? `${c.experience.adjustment >= 0 ? "+" : ""}${c.experience.adjustment} (${esc(c.experience.summary)})` : ""}</td><td class="small">${esc(c.reasons.join(", "))}</td></tr>`).join("")}</tbody></table>
      <p><b>Rationale:</b> ${esc(ch.rationale)}</p>${(ch.rejected || []).map(r => `<div class="small">rejected <b>${esc(r.name)}</b>: ${esc(r.reason)}</div>`).join("")}
      <h3>Skills selected per stage</h3><table><tbody>${Object.entries(sel).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v.selected.map(x => `<span class="chip" title="${esc(x.reasons.join("; "))}">${esc(x.name)}@${esc(x.version)}</span>`).join(" ")}</td></tr>`).join("")}</tbody></table></div></div>`;
  }
  function tTest(run) {
    const tg = run.agent?.test_generation || {}, tests = data.tests || {};
    return `<h3>Generation attempts</h3><table><tbody>${(tg.attempts || []).map(a => `<tr><td>attempt ${a.attempt}</td><td>${chip(a.accepted ? "accepted" : "rejected", a.accepted ? "ok" : "bad")}</td><td class="small">${esc(a.reason)}</td><td class="small">${esc(a.runs.map(r => r.status).join(", "))}</td></tr>`).join("")}</tbody></table>
      <h3>Test versions</h3>${Object.keys(tests).map(n => `<a class="link" data-art="tests/${esc(n)}">${esc(n)}</a>`).join(" &middot; ")}
      <h3>Final test</h3><pre class="code">${esc(tests["final_test.py"] || tg.test || "")}</pre>`;
  }
  function tMutation(run) {
    const im = run.agent?.improvement;
    if (!im) return `<p class="muted">Not run.</p>`;
    return `<p class="small muted">Scope: ${esc(JSON.stringify(im.scope))}</p><h3>Improvement history</h3><table><thead><tr><th>#</th><th>Event</th><th>Killed / survived</th><th>Model verdicts on survivors</th><th>Reasons</th></tr></thead><tbody>
      ${im.history.map(h => `<tr><td>${esc(h.version ?? h.iteration)}</td><td>${chip(h.event, h.event === "accepted" ? "ok" : h.event === "rejected" ? "bad" : "")}</td>
      <td>${h.summary ? `${h.summary.killed} / ${h.summary.survived}` : ""}</td><td class="small">${(h.verdicts || []).map(v => `<b>${esc(v.mutant)}</b> ${esc(v.verdict)}${v.strategy ? " &rarr; " + esc(v.strategy) : ""}: ${esc(v.reason)}`).join("<br>")}</td>
      <td class="small">${esc((h.reasons || []).join("; "))}${h.newly_killed?.length ? "newly killed: " + esc(h.newly_killed.join(", ")) : ""}</td></tr>`).join("")}</tbody></table>
      <h3>Final mutant status</h3><table><thead><tr><th>Mutant</th><th>Operator</th><th>Function</th><th>Change</th><th>Status</th><th>Note</th></tr></thead><tbody>
      ${im.final_results.map(r => `<tr><td>${esc(r.id)}</td><td>${esc(r.operator)}</td><td>${esc(r.function)}:${r.line}</td><td class="small">${esc(r.description)}</td><td>${mutChip(r.status)}</td><td class="small">${esc(r.note)}</td></tr>`).join("")}</tbody></table>`;
  }
  function tRepair(run) {
    const rp = run.agent?.repair || {}, rg = run.agent?.regression || {};
    return `<h3>Repair attempts</h3><table><tbody>${(rp.attempts || []).map(a => `<tr><td>attempt ${a.attempt}</td><td>${chip(a.problem ? "rejected" : "validated", a.problem ? "bad" : "ok")}</td><td class="small">${esc(a.problem || a.rationale)}</td></tr>`).join("")}</tbody></table>
      <h3>Patch</h3>${rp.patch ? diffHtml(rp.patch) : `<p class="muted">none</p>`}
      <h3>Regression validation</h3><div class="kv"><div>Selection</div><div>${esc((rg.selection || []).join(", "))}</div><div>Baseline</div><div>${esc(rg.baseline)}</div>
      <div>Repaired</div><div>${esc(rg.repaired)}</div><div>Status</div><div>${chip(rg.status, rg.status === "clean" ? "ok" : "warn")}</div>
      <div>Confirmed regressions</div><div>${esc((rg.confirmed_regressions || []).join(", ") || "none")}</div><div>Pre-existing failures</div><div class="small">${esc((rg.preexisting_failures || []).join(", ") || "none")}</div></div>`;
  }
  function tOracle(run, ev) {
    if (!ev) return `<p class="muted">No hidden evaluation for this run.</p>`;
    const um = ev.upstream_mutation || {}, hidden = {}; ((um.hidden_tests || {}).results || []).forEach(r => hidden[r.id] = r.status);
    const hr = ev.hidden_tests_on_agent_repair || {};
    return `<p class="notice">Computed after the agent finished, from the historical fix <code>${esc(ev.fix_revision?.slice(0,12))}</code> (${esc(ev.fix_reference)}). Nothing here was visible to the agent.</p>
      <div class="kv" style="margin-top:12px"><div>Agent test on upstream buggy</div><div>${esc((ev.agent_test?.on_buggy || []).join(" | "))}</div>
      <div>Agent test on upstream fixed</div><div>${esc((ev.agent_test?.on_fixed || []).join(" | "))}</div>
      <div>Reference tests on agent repair</div><div>${esc(hr.brief)}</div><div>Reference tests on buggy (sanity)</div><div>${esc(ev.hidden_tests_on_buggy?.brief)}</div></div>
      ${(hr.failures || []).map(f => `<h3>Reference test failure: ${esc(f.nodeid)}</h3><pre class="code">${esc(f.message)}</pre>`).join("")}
      <h3>Mutants of the upstream fix: agent test vs reference tests</h3><table><thead><tr><th>Mutant</th><th>Operator</th><th>Function</th><th>Agent test</th><th>Reference tests</th></tr></thead><tbody>
      ${((um.agent_test || {}).results || []).map(r => `<tr><td>${esc(r.id)}</td><td>${esc(r.operator)}</td><td>${esc(r.function)}</td><td>${mutChip(r.status)}</td><td>${mutChip(hidden[r.id] || "n/a")}</td></tr>`).join("")}</tbody></table>
      <h3>Upstream fix</h3>${diffHtml(ev.patch_comparison?.upstream_diff || "")}`;
  }
  function expHtml(x) {
    if (!x || !x.snapshot) return `<p class="small muted">mode ${esc(x?.mode || "n/a")}: no snapshot used</p>`;
    const used = Object.entries(x.used || {});
    return `<div class="small">snapshot <code>${esc(x.snapshot)}</code> (mode ${esc(x.mode)})</div>` + (used.length ? used.map(([st, items]) =>
      `<div class="small"><b>${esc(st)}</b>: ${(Array.isArray(items) ? items : [items]).map(u => esc(u.id || (u.strategy ? `${u.strategy} ${u.adjustment >= 0 ? "+" : ""}${u.adjustment}` : JSON.stringify(u)))
        + (u.confidence ? ` ${chip(u.confidence)}` : "")).join("; ")}</div>`).join("") : `<p class="small muted">nothing relevant was used</p>`);
  }
  function diagHtml(d) {
    if (!d) return `<p class="small muted">no diagnosis</p>`;
    return `<div class="small">primary cause: <b>${esc(d.primary || "none")}</b></div>` + (d.findings || []).map(f =>
      `<div class="small">${chip(f.severity, f.severity === "blocking" ? "bad" : f.severity === "warning" ? "warn" : "")} <code>${esc(f.code)}</code> ${chip(f.status)} ${esc(f.summary)}</div>`).join("");
  }
  function tRecords(run) {
    return `<div class="grid g2"><div><h3>Provenance</h3><div class="kv"><div>Upstream revision</div><div>${esc(run.upstream?.revision)}</div>
      <div>Framework</div><div>${esc(run.framework?.version)} @ ${esc((run.framework?.git_commit || "").slice(0,10))} ${run.framework?.uncommitted_changes ? chip("uncommitted changes", "warn") : ""}</div>
      <div>Environment</div><div>${esc(run.environment?.executor)} ${esc(run.environment?.image || "")}</div><div>Skills</div><div>${(run.skills || []).map(s => `${esc(s.name)}@${esc(s.version)}`).join("<br>")}</div></div>
      <h3>LLM calls</h3><table><thead><tr><th>#</th><th>Purpose</th><th>Model</th><th>Seconds</th><th>Cost</th></tr></thead><tbody>${(run.llm?.calls_detail || []).map(c => `<tr><td>${c.n}</td><td><a class="link" data-art="llm/${esc(c.file)}">${esc(c.purpose)}</a></td><td class="small">${esc(c.model)}</td><td>${esc(c.seconds)}</td><td>${c.cost_usd != null ? "$" + c.cost_usd.toFixed(4) : ""}</td></tr>`).join("")}</tbody></table>
      <h3>Experience used</h3>${expHtml(run.experience)}
      <h3>Diagnosis (agent side)</h3>${diagHtml(run.diagnosis)}
      <p><button id="btn-report">Show full report</button></p></div>
      <div><h3>Artifacts</h3>${(run.artifacts || []).map(a => `<div><a class="link" data-art="${esc(a)}">${esc(a)}</a></div>`).join("")}
      <h3>Test executions (${(run.executions || []).length})</h3><table><tbody>${(run.executions || []).map(x => `<tr><td class="small">${esc(x.label)}</td><td>${chip(x.status, x.status === "pass" ? "ok" : x.status === "fail" ? "bad" : "warn")}</td><td class="small">${esc(x.seconds)}s</td></tr>`).join("")}</tbody></table></div></div>`;
  }
}

/* ------------------------------------------------------------------ skills & knowledge */
async function viewSkills() {
  setNav("skills");
  const skills = await api("/api/skills");
  app.innerHTML = `<h1>Skills</h1><p class="muted">Versioned domain skills. Each run records the version and hash of every skill it used. Change skills through lessons &rarr; proposals &rarr; apply (CLI: <code>asr skills propose/apply</code>).</p>
  <div class="grid g2">${skills.map(s => `<div class="card"><h2>${esc(s.name)} <span class="chip ok">v${esc(s.version)}</span></h2>
    <p>${esc(s.description)}</p><div class="small muted">stages: ${s.stages.map(x => chip(x)).join(" ")} &middot; sha ${esc(s.sha256)} &middot; data: ${esc(s.data_files.join(", ") || "none")} &middot; earlier versions: ${esc(s.history.join(", ") || "none")}</div>
    <details><summary class="small">Instructions</summary><div class="skillbody">${esc(s.body)}</div></details>
    <details><summary class="small">Changelog</summary><div class="skillbody">${esc(s.changelog)}</div></details></div>`).join("")}</div>`;
}
async function viewKnowledge() {
  setNav("knowledge");
  const [r, k, battery] = await Promise.all([api("/api/review"), api("/api/knowledge"), api("/api/battery")]);
  const tab = viewKnowledge.tab || (r.pending.length ? "pending" : "battery");
  const status = {new: ["NEW", "ok"], known: ["ALREADY KNOWN", ""], contradicts: ["CONTRADICTS", "bad"]};
  const conf = {confirmed: "confirmed by the hidden evaluation", observed: "observed in the run records", hypothesis: "unconfirmed"};
  const card = c => `<div class="card" style="margin-bottom:12px" data-cid="${esc(c.id)}">
    <div style="display:flex;justify-content:space-between;gap:8px"><b>${esc(c.title)}</b><span>${chip(status[c.status][0], status[c.status][1])} <code class="small">${esc(c.id)}</code></span></div>
    <div class="small muted">${esc(c.kind_label)}${c.skill ? ` &middot; skill ${esc(c.skill)}` : ""} &middot; ${esc(conf[c.confidence] || c.confidence)}${c.relation ? ` &middot; ${esc(c.relation)}` : ""}</div>
    <div class="small" style="margin-top:6px">Seen in: ${c.runs.map(([run, task]) => `<a class="link" href="#/run/${esc(run)}">${esc(run)}</a> (${esc(task)})`).join(", ")}</div>
    <details style="margin-top:6px"><summary class="small">Evidence</summary>${c.evidence.map(e => `<div class="small"><b>${esc(e.run)}</b> (${esc(e.confidence)})<ul>${e.lines.map(l => `<li>${esc(l)}</li>`).join("")}</ul></div>`).join("")}</details>
    <label class="small">Text for the experience (what the agent will read)</label>
    <textarea class="rv-text" rows="4" style="width:100%">${esc(c.text)}</textarea>
    ${c.hint ? `<p class="notice small">${esc(c.hint)}</p>` : ""}
    ${c.specific.length ? `<p class="notice small">Contains project-specific names (${esc(c.specific.join(", "))}): generalise the text before adding.</p>` : ""}
    <div style="display:flex;gap:8px;margin-top:6px"><button class="primary rv-add">${c.status === "known" ? "Add as further evidence" : "Add to experience"}</button>
    <input class="rv-note" type="text" placeholder="why reject (optional)" style="flex:1"><button class="rv-reject">Reject</button></div></div>`;
  const entry = e => `<div style="border-bottom:1px solid var(--line);padding:10px 0"><b>${esc(e.id)}</b> ${inlineMd(e.title)} ${chip(e.confidence, e.confidence === "confirmed" ? "ok" : "")}
    <div class="small muted">${esc(e.kind)}${e.skill ? ` &middot; ${esc(e.skill)}` : ""} &middot; seen in ${new Set(e.runs).size} run(s), ${new Set(e.tasks).size} task(s)</div>
    ${e.kind !== "strategy" ? `<details><summary class="small link">text the agent reads</summary><div class="skillbody">${esc(e.text)}</div></details>` : ""}</div>`;
  const patternCard = p => {
    const rec = p.record || {}, bug = rec.bug || 0, held = rec.held || 0, runs = (rec.runs || []).length;
    const text = String(p.text || "").split("\n").slice(1).filter(l => !/^- (key|updated|source):/.test(l)).join("\n");
    const meta = Object.fromEntries(String(p.text || "").split("\n").map(l => l.match(/^- (updated|source):\s*(.*)$/)).filter(Boolean).map(m => [m[1], m[2]]));
    return `<div class="pattern"><div><span class="pid">${esc(p.id)}</span><b>${inlineMd(p.title)}</b></div>
      <div class="meta small" style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        ${chip(bug + " bug(s) found", bug ? "bad" : "")} ${chip(held + "× the code held", held ? "ok" : "")} <span class="muted">used in ${runs} run(s)</span>
        ${meta.source ? `<span class="muted">&middot; origin: ${esc(meta.source)}</span>` : ""}</div>
      ${bug + held ? `<div class="bar" style="margin-top:8px"><span style="width:${100 * bug / (bug + held)}%;background:#c0392b"></span><span style="width:${100 * held / (bug + held)}%;background:#1f8a4c"></span></div>` : ""}
      <details style="margin-top:8px"><summary class="small link">pattern text</summary>${md(text)}</details></div>`;
  };
  const tabs = [["pending", `Waiting for your review (${r.pending.length})`], ["battery", `Test patterns (${battery.length})`],
    ["experience", `Experience (${r.experience.entries.length})`], ["skills", `Skill proposals (${k.proposals.length})`]];
  const bodies = {
    pending: () => r.pending.map(card).join("") || `<div class="card"><p class="muted">Nothing new since your last review.</p></div>`,
    battery: () => `<p class="muted small">General test scenarios. For every repository the model picks those that fit and turns them into concrete tests. New patterns and improvements come from runs and enter only through your review.</p>
      <div class="grid g2">${battery.map(patternCard).join("")}</div>`,
    experience: () => `<div class="card"><div class="small muted">version ${esc(r.experience.id || "-")} &middot; short lessons the agent reads at the start of every run; it decides which apply and reports it</div>
      ${r.experience.entries.map(entry).join("") || `<p class="muted">empty</p>`}</div>
      ${r.skill_candidates.length ? `<div class="card" style="margin-top:12px"><h2>Worth a skill change?</h2><p class="small muted">Entries with evidence from several runs. A skill changes only through proposal &rarr; assessment &rarr; your decision (CLI).</p>
        ${r.skill_candidates.map(x => `<div class="small"><b>${esc(x.entry)}</b> ${esc(x.title)} &rarr; ${esc(x.skill)} (${x.runs} runs)<br><code>${esc(x.command)}</code></div>`).join("")}</div>` : ""}`,
    skills: () => `<div class="card">${k.proposals.map(p => `<div style="border-bottom:1px solid var(--line);padding:8px 0"><b>${esc(p.id)}</b> ${chip(p.status, p.status === "applied" ? "ok" : "")}<div class="small muted">${esc(p.skill)} ${esc(p.from_version)} &rarr; ${esc(p.to_version)}</div></div>`).join("") || `<p class="muted">none</p>`}</div>`,
  };
  app.innerHTML = `<div class="pagehead"><div><h1>Knowledge &amp; review</h1><div class="sub">After every run its lessons and pattern proposals are recorded automatically. Nothing enters the experience or the battery without your decision (terminal: <code>asr review</code>).</div></div></div>
    <div class="tabs">${tabs.map(([key, t]) => `<button data-tab="${key}" class="${key === tab ? "active" : ""}">${t}</button>`).join("")}</div>
    ${bodies[tab]()}`;
  document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => { viewKnowledge.tab = b.dataset.tab; viewKnowledge(); });
  document.querySelectorAll("[data-cid]").forEach(el => {
    const cid = el.dataset.cid, post = b => api(`/api/review/${cid}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)});
    el.querySelector(".rv-add").onclick = async () => { try { await post({decision: "add", text: el.querySelector(".rv-text").value}); viewKnowledge(); } catch (e) { alert(e.message); } };
    el.querySelector(".rv-reject").onclick = async () => { try { await post({decision: "reject", note: el.querySelector(".rv-note").value}); viewKnowledge(); } catch (e) { alert(e.message); } };
  });
}

function route() {
  clearTimeout(timer);
  const h = location.hash.replace(/^#/, "") || "/";
  const m = h.match(/^\/run\/([A-Za-z0-9_.\-]+)$/);
  (m ? viewRun(m[1]) : h.startsWith("/intake") ? viewIntake(h) : h === "/skills" ? viewSkills() : h === "/knowledge" ? viewKnowledge() : viewDashboard())
    .catch(e => app.innerHTML = `<p class="notice">${esc(e.message)}</p>`);
}
window.addEventListener("hashchange", route);
window.addEventListener("DOMContentLoaded", route);   // intake.js (loaded after this file) defines viewIntake
