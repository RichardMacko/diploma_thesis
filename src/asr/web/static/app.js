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

/* ------------------------------------------------------------------ dashboard */
async function viewDashboard() {
  setNav("dash");
  const [tasks, runs] = await Promise.all([api("/api/tasks"), api("/api/runs")]);
  app.innerHTML = `
  <div class="grid side">
    <div class="card">
      <h2>New experiment</h2>
      <label>Task</label><select id="f-task">${tasks.map(t => `<option value="${esc(t.id)}">${esc(t.id)}</option>`).join("")}</select>
      <div id="task-desc" class="small muted" style="margin-top:6px"></div>
      <label>LLM provider</label>
      <select id="f-provider"><option value="claude-code">Claude Code (headless, no tools)</option><option value="anthropic">Claude API (SDK)</option><option value="replay">Replay recorded run</option></select>
      <label>Model</label><input id="f-model" type="text" value="sonnet">
      <div id="replay-box" style="display:none"><label>Replay source run</label><select id="f-replay">${runs.map(r => `<option>${esc(r.run_id)}</option>`).join("")}</select></div>
      <label>Experience from earlier runs</label><select id="f-exp"><option value="latest">on: knowledge/experience.md (default)</option><option value="off">off (no experience)</option></select>
      <label>Max improvement iterations</label><input id="f-iter" type="number" min="0" max="6" value="3">
      <label>Options &amp; ablations</label>
      <div class="check"><input type="checkbox" id="f-eval" checked> hidden evaluation after the run</div>
      <div class="check"><input type="checkbox" id="f-noimp"> disable mutation-guided improvement</div>
      <div class="check"><input type="checkbox" id="f-nostrat"> rule-based strategy only (no model choice)</div>
      <button class="primary" id="f-start">Start experiment</button>
      <p class="small muted">Runs execute for real: Docker sandboxes, pytest, mutants. A run takes several minutes.</p>
    </div>
    <div class="card">
      <h2>Experiments</h2>
      ${runs.length ? `<table><thead><tr><th>Run</th><th>Status</th><th>Test reproduces</th><th>Repair</th><th>Mutation</th><th>Hidden tests</th><th>Model</th><th>Time</th></tr></thead><tbody>
      ${runs.map(r => { const o = r.outcome || {}, e = r.evaluation || {}; return `<tr class="click" data-id="${esc(r.run_id)}">
        <td><b>${esc(r.task)}</b><div class="small muted">${esc(r.run_id)}</div></td><td>${statusChip(r.status)}</td>
        ${r.kind === "repository" ? `<td colspan="4" class="small">whole repository: ${chip((o.findings ?? 0) + " finding(s)", o.findings ? "warn" : "ok")}
          ${Object.entries(o.decisions || {}).map(([k, v]) => chip(k + " " + v)).join(" ")} ${chip((o.new_test_files || []).length + " test file(s)")}</td>` :
        `<td>${chip(o.test_reproduces_bug)}</td><td>${chip(o.repair_validated)}</td>
        <td>${o.mutation_score == null ? chip(null) : chip(Math.round(o.mutation_score*100)+"%", o.mutation_score === 1 ? "ok" : "warn")}</td>
        <td>${chip(e.hidden_tests_pass_on_agent_repair)}</td>`}<td class="small">${esc(r.model || "")}${r.cost_usd != null ? `<div class="muted">$${r.cost_usd}</div>` : ""}</td>
        <td class="small">${r.seconds ? Math.round(r.seconds) + " s" : ""}</td></tr>`; }).join("")}</tbody></table>`
      : `<p class="muted">No experiments yet.</p>`}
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
  let after = 0, events = [], data = null, tab = "outcome";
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
    const u = run.usage || {};
    app.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
      <div><h1>${esc(run.task?.id || id)} ${statusChip(run.status)}</h1>
      <div class="muted small">${esc(id)} &middot; ${esc(run.task?.repository || "")} @ ${esc((run.task?.revision || "").slice(0,12))}
      &middot; whole repository, interactive ${esc(run.provider?.model || "")}${u.cost_usd != null ? ` &middot; $${u.cost_usd}` : ""}</div></div>
      <a class="link" href="#/">&larr; all experiments</a>
    </div>
    <div class="grid g4" style="margin-top:14px">
      <div class="card kpi"><span class="l">Findings (proven bugs)</span><span class="v">${esc(o.findings ?? 0)}</span></div>
      <div class="card kpi"><span class="l">Your decisions</span><span class="v small">${Object.entries(o.decisions || {}).map(([k, v]) => chip(k + " " + v)).join(" ") || "none"}</span></div>
      <div class="card kpi"><span class="l">New test files / accepted fix files</span><span class="v">${(o.new_test_files || []).length} / ${(o.accepted_fix_files || []).length}</span></div>
      <div class="card kpi"><span class="l">Test runs / duration</span><span class="v">${esc(o.test_runs ?? 0)} / ${run.seconds ? Math.round(run.seconds / 60) + " min" : "?"}</span></div>
    </div>
    <div class="card" style="margin-top:16px"><h2>Report</h2><pre class="log" style="max-height:none;white-space:pre-wrap">${esc(data?.report || "no report yet")}</pre></div>`;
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
  const [r, k] = await Promise.all([api("/api/review"), api("/api/knowledge")]);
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
  const entry = e => `<div style="border-bottom:1px solid var(--line);padding:8px 0"><b>${esc(e.id)}</b> ${esc(e.title)} ${chip(e.confidence)}
    <div class="small muted">${esc(e.kind)}${e.skill ? ` &middot; ${esc(e.skill)}` : ""} &middot; seen in ${new Set(e.runs).size} run(s), ${new Set(e.tasks).size} task(s)${e.stages.length ? ` &middot; stages ${esc(e.stages.join(", "))}` : ""}</div>
    ${e.kind !== "strategy" ? `<div class="skillbody">${esc(e.text)}</div>` : ""}</div>`;
  app.innerHTML = `<h1>Review</h1><p class="muted">After every run its lessons are recorded automatically. Here you decide which of them go into the
    <b>experience</b> (<code>${esc(r.experience.path)}</code>) that the agent reads at the start of every run. Nothing enters it without your decision.
    The same in the terminal: <code>asr review</code>.</p>
    <div class="grid g2"><div><h2>Waiting for your review (${r.pending.length})</h2>${r.pending.map(card).join("") || `<p class="muted">Nothing new since your last review.</p>`}</div>
    <div><div class="card"><h2>Experience (${r.experience.entries.length})</h2><div class="small muted">version ${esc(r.experience.id || "-")}</div>
      ${r.experience.entries.map(entry).join("") || `<p class="muted">empty</p>`}</div>
      ${r.skill_candidates.length ? `<div class="card" style="margin-top:12px"><h2>Worth a skill change?</h2><p class="small muted">Entries with evidence from several runs. A skill changes only through proposal &rarr; assessment &rarr; your decision (CLI).</p>
        ${r.skill_candidates.map(x => `<div class="small"><b>${esc(x.entry)}</b> ${esc(x.title)} &rarr; ${esc(x.skill)} (${x.runs} runs)<br><code>${esc(x.command)}</code></div>`).join("")}</div>` : ""}
      <div class="card" style="margin-top:12px"><h2>Skill proposals (${k.proposals.length})</h2>${k.proposals.map(p => `<div style="border-bottom:1px solid var(--line);padding:8px 0"><b>${esc(p.id)}</b> ${chip(p.status, p.status === "applied" ? "ok" : "")}<div class="small muted">${esc(p.skill)} ${esc(p.from_version)} &rarr; ${esc(p.to_version)}</div></div>`).join("") || `<p class="muted">none</p>`}</div></div></div>`;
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
