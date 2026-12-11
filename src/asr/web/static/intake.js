"use strict";
/* Intake wizard (phases F5, F6): repositories -> candidates (historical) or scan findings
   (exploratory) -> draft -> review -> approve.
   Every action calls /api/intake/..., a thin layer over asr.intake.service (same as the CLI).
   Curator-only data (fix revision, hidden tests, files changed by the fix) is shown in dashed
   "oracle" boxes - it never reaches the agent. */

const post = (path, body) => api(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
const PROVIDER_OPTS = `<option value="">no model</option><option value="claude-code">Claude Code</option><option value="anthropic">Claude API</option>`;
const verdictChip = v => chip(v, {verified: "ok", "verified-with-warnings": "warn", rejected: "bad", blocked: "bad",
  "environment-failure": "bad", inconclusive: "warn", "environment-ok": "ok", "no-tests": "warn"}[v] || "");
const taskStatusChip = s => chip(s, {ready: "ok", draft: "run", rejected: "bad"}[s] || "");
const curator = (title, html) => `<div class="card oracle"><h3>${esc(title)} <span class="chip warn">curator only</span></h3>${html}</div>`;

function viewIntake(h) {
  setNav("intake");
  let m;
  if ((m = h.match(/^\/intake\/repo\/([a-z0-9-]+)$/))) return viewRepo(m[1]);
  if ((m = h.match(/^\/intake\/task\/([a-z0-9][a-z0-9._-]*)$/))) return viewReview(m[1]);
  if ((m = h.match(/^\/intake\/job\/([0-9a-f]+)$/))) return viewJob(m[1]);
  return viewIntakeHome();
}

/* ---------------------------------------------------------------- home */
async function viewIntakeHome() {
  const [repos, tasks, jobs] = await Promise.all([api("/api/intake/repos"), api("/api/intake/tasks"), api("/api/intake/jobs")]);
  const byStatus = s => tasks.filter(t => t.status === s);
  const taskRows = list => list.map(t => `<tr class="click" data-task="${esc(t.id)}"><td>
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center"><b>${esc(t.id)}</b>${taskStatusChip(t.status)}${verdictChip(t.verdict)}${t.mode === "exploratory" ? chip("exploratory") : ""}</div>
      <div class="small muted" style="margin-top:3px">${esc(t.subject)}</div></td></tr>`).join("");
  app.innerHTML = `<h1>Task intake</h1>
  <p class="muted">Turn fixes from a repository's history into reviewed research tasks: register a repository, pick a candidate fix,
  let the framework verify the hidden oracle by execution and draft the task, then review and approve it. The same steps exist in the
  terminal (<code>asr repo ...</code>, <code>asr task ...</code>); see docs/intake.md.</p>
  <div class="grid side">
    <div class="card"><h2>Register a repository</h2>
      <label>Git URL</label><input id="r-url" type="text" placeholder="https://github.com/owner/project.git">
      <label>Default split for its tasks</label><select id="r-split"><option value="heldout">heldout</option><option value="development">development</option></select>
      <div class="check"><input type="checkbox" id="r-detect" checked> detect the environment per revision</div>
      <label>Accept environment blockers</label>
      ${["native-extension", "services", "python-version"].map(b => `<div class="check"><input type="checkbox" class="r-block" value="${b}"> ${b}</div>`).join("")}
      <button class="primary" id="r-add">Register (clones a mirror)</button>
      <div id="r-msg" class="small muted" style="margin-top:8px"></div>
    </div>
    <div class="card"><h2>Repositories (${repos.length})</h2>
      <table><tr><th>Project</th><th>Default split</th><th>Environment</th><th>Accepted blockers</th></tr>
      ${repos.map(r => `<tr class="click" data-repo="${esc(r.project)}"><td><b>${esc(r.project)}</b><div class="small muted">${esc(r.url)}</div></td>
        <td>${chip(r.default_split)}</td><td>${chip(r.environment_source, r.environment_source === "detect" ? "ok" : "")}</td>
        <td>${esc(r.accepted_blockers.join(", ") || "-")}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">none yet</td></tr>`}</table>
    </div>
  </div>
  <div class="grid g3" style="margin-top:16px">
    ${["draft", "ready", "rejected"].map(s => `<div class="card"><h2>${{draft: "Drafts to review", ready: "Approved (ready to run)", rejected: "Rejected"}[s]} (${byStatus(s).length})</h2>
      <table>${taskRows(byStatus(s)) || `<tr><td class="muted">none</td></tr>`}</table></div>`).join("")}
  </div>
  ${jobs.length ? `<div class="card" style="margin-top:16px"><h2>Background jobs</h2><table><tr><th>Job</th><th>Kind</th><th>Target</th><th>Status</th><th>Started</th></tr>
    ${jobs.map(j => `<tr class="click" data-job="${esc(j.id)}"><td>${esc(j.id)}</td><td>${esc(j.kind)}</td><td>${esc(j.target || "")}</td>
      <td>${chip(j.status, {done: "ok", error: "bad", running: "run"}[j.status])}</td><td class="small">${esc(j.started)}</td></tr>`).join("")}</table></div>` : ""}`;
  app.querySelectorAll("tr[data-repo]").forEach(tr => tr.onclick = () => location.hash = `#/intake/repo/${tr.dataset.repo}`);
  app.querySelectorAll("tr[data-task]").forEach(tr => tr.onclick = () => location.hash = `#/intake/task/${tr.dataset.task}`);
  app.querySelectorAll("tr[data-job]").forEach(tr => tr.onclick = () => location.hash = `#/intake/job/${tr.dataset.job}`);
  $("#r-add").onclick = async () => {
    try {
      const r = await post("/api/intake/repos", {url: $("#r-url").value.trim(), split: $("#r-split").value, detect_env: $("#r-detect").checked,
        accept_blockers: [...app.querySelectorAll(".r-block:checked")].map(x => x.value)});
      location.hash = `#/intake/job/${r.job}`;
    } catch (e) { $("#r-msg").textContent = e.message; }
  };
}

/* ---------------------------------------------------------------- repository */
function profileHtml(p, accepted) {
  const issues = [...p.blockers.map(b => `<div>${chip("BLOCKER", accepted.includes(b.kind) ? "warn" : "bad")} <b>${esc(b.kind)}</b>${accepted.includes(b.kind) ? " (accepted)" : ""}: ${esc(b.detail)}</div>`),
                  ...p.warnings.map(w => `<div>${chip("warning", "warn")} <b>${esc(w.kind)}</b>: ${esc(w.detail)}</div>`)].join("");
  return `<div class="kv small">
    <div>revision</div><div><code>${esc(p.revision.slice(0, 12))}</code> (${esc(p.commit_date.slice(0, 10))})</div>
    <div>Python</div><div>${esc(p.python)} <span class="muted">- ${esc(p.python_reason)}</span></div>
    <div>layout / install</div><div>${esc(p.layout)} / ${esc(p.install)} <span class="muted">- ${esc(p.install_reason)}</span></div>
    <div>dependencies as of</div><div>${esc(p.exclude_newer)} (uv --exclude-newer)</div>
    <div>test dependencies from</div><div>${esc(p.test_dep_sources.join("; ") || "none found")}</div>
    <div>own pytest plugins</div><div>${esc(p.pytest_plugins.join(", ") || "none")}</div></div>
    <div style="margin-top:8px">${issues || `<span class="chip ok">no blockers</span>`}</div>`;
}

async function viewRepo(project) {
  const repo = (await api("/api/intake/repos")).find(r => r.project === project);
  if (!repo) throw new Error(`repository ${project} is not registered`);
  app.innerHTML = `<p><a class="link" href="#/intake">&larr; intake</a></p><h1>${esc(project)}</h1>
    <p class="muted">${esc(repo.url)} &middot; default split ${esc(repo.default_split)} &middot; environment ${esc(repo.environment_source)}</p>
    <div class="grid g2">
      <div class="card"><h2>Environment</h2><div style="display:flex;gap:8px"><input id="e-rev" type="text" value="HEAD"><button id="e-go">Detect</button></div>
        <div id="env" class="small muted" style="margin-top:10px">detecting...</div></div>
      <div class="card"><h2>Create a task from a fix</h2>
        <label>Fix commit</label><input id="c-commit" type="text" placeholder="choose below or paste a commit id">
        <label>Bug description</label><select id="c-describe"><option value="auto">auto: issue &rarr; changelog &rarr; model</option>
          <option value="issue">GitHub issue</option><option value="changelog">changelog entry</option><option value="model">model proposal</option></select>
        <label>Model (description proposal, leakage check)</label><select id="c-provider">${PROVIDER_OPTS}</select>
        <label>Source hints</label><select id="c-hints"><option value="issue">derived from the description (default)</option>
          <option value="oracle-files">files changed by the fix (localisation given)</option><option value="none">none</option></select>
        <label>Split</label><select id="c-split"><option value="">repository default (${esc(repo.default_split)})</option><option>development</option><option>heldout</option></select>
        <div class="check"><input type="checkbox" id="c-force"> re-create an existing draft</div>
        <button class="primary" id="c-go">Verify oracle and create draft</button><div id="c-msg" class="small muted" style="margin-top:8px"></div></div>
    </div>
    <div class="card" style="margin-top:16px"><h2>Candidate fixes</h2>
      <div style="display:flex;gap:8px;align-items:center"><span class="small muted">since</span><input id="m-since" type="text" placeholder="YYYY-MM-DD" style="max-width:160px">
      <button id="m-go">Mine history</button><span class="small muted">ranked by interruption-safety vocabulary, fix wording, changelog entry and mutation relevance</span></div>
      <div id="cands" style="margin-top:10px" class="muted small">press "Mine history"</div></div>
    <div class="card" style="margin-top:16px"><h2>Exploratory scan <span class="chip">no oracle</span></h2>
      <div style="display:flex;gap:8px;align-items:center"><span class="small muted">revision</span><input id="s-rev" type="text" value="HEAD" style="max-width:160px">
      <button id="s-go">Scan</button><select id="s-conf"><option value="low">all findings</option><option value="medium">medium confidence and above</option></select>
      <span class="small muted">static rules for suspected interruption-safety problems; a finding becomes a task only after review, and the experiment confirms it or not</span></div>
      <div id="findings" style="margin-top:10px" class="muted small">loading stored scans...</div></div>`;
  const ORDER = {high: 0, medium: 1, low: 2};
  const showScan = s => {
    if (!s) { $("#findings").textContent = "no stored scan yet: press \"Scan\""; return; }
    const min = ORDER[$("#s-conf").value];
    const list = s.findings.filter(x => (ORDER[x.confidence] ?? 9) <= min);
    $("#findings").innerHTML = `<div class="small muted">revision <code>${esc(s.revision.slice(0, 12))}</code> ${esc((s.revision_date || "").slice(0, 10))} &middot;
      ${esc(s.files_scanned)} source files &middot; ${esc(s.findings.length)} finding(s) &middot; rules v${esc(s.rules_version || 1)}</div>
      <table><tr><th>Finding</th><th>Confidence</th><th>Rule</th><th>Location</th><th></th></tr>
      ${list.map(x => `<tr><td><code>${esc(x.id)}</code></td><td>${chip(x.confidence, {high: "bad", medium: "warn"}[x.confidence] || "")}</td><td class="small">${esc(x.rule)}</td>
        <td class="small"><code>${esc(x.file)}:${esc(x.line)}</code> ${esc(x.function)}()<div class="muted"><code>${esc(x.statement)}</code></div>
          <div class="muted">${esc(x.description)}</div></td>
        <td><button data-finding="${esc(x.id)}" data-rev="${esc(s.revision)}">draft task</button></td></tr>`).join("")}</table>`;
    $("#findings").querySelectorAll("button[data-finding]").forEach(b => b.onclick = async () => {
      try { const r = await post("/api/intake/findings", {project, finding: b.dataset.finding, rev: b.dataset.rev});
        location.hash = `#/intake/job/${r.job}`; } catch (e) { $("#findings").insertAdjacentHTML("afterbegin", `<p class="notice">${esc(e.message)}</p>`); }
    });
  };
  let lastScan = null;
  api(`/api/intake/repos/${project}/scans`).then(d => showScan(lastScan = d.latest)).catch(e => $("#findings").textContent = e.message);
  $("#s-conf").onchange = () => showScan(lastScan);
  $("#s-go").onclick = async () => {
    $("#findings").textContent = "scanning (static, nothing is executed)...";
    try { showScan(lastScan = await post(`/api/intake/repos/${project}/scan`, {rev: $("#s-rev").value.trim() || "HEAD"})); }
    catch (e) { $("#findings").textContent = e.message; }
  };
  const loadEnv = async () => {
    $("#env").innerHTML = "detecting...";
    try { const d = await api(`/api/intake/repos/${project}/env?rev=${encodeURIComponent($("#e-rev").value.trim() || "HEAD")}`);
      $("#env").innerHTML = profileHtml(d.profile, repo.accepted_blockers); }
    catch (e) { $("#env").textContent = e.message; }
  };
  $("#e-go").onclick = loadEnv;
  loadEnv();
  $("#m-go").onclick = async () => {
    $("#cands").textContent = "mining (offline, from the mirror)...";
    try {
      const since = $("#m-since").value.trim();
      const res = await api(`/api/intake/repos/${project}/candidates${since ? `?since=${encodeURIComponent(since)}` : ""}`);
      const s = res.stats;
      $("#cands").innerHTML = `<div class="small muted">${s.commits_scanned} commits scanned &middot; ${s.change_source_and_tests} change source and tests &middot;
        ${s.candidates} candidates</div><table><tr><th>Commit</th><th>Date</th><th>Score</th><th>Mutants</th><th>Subject</th><th></th></tr>
        ${res.candidates.map(c => `<tr><td><code>${esc(c.sha.slice(0, 8))}</code></td><td class="small">${esc(c.date.slice(0, 10))}</td><td>${esc(c.score)}</td>
          <td>${c.mutants ? esc(Object.values(c.mutants).reduce((a, b) => a + b, 0)) : "-"}</td>
          <td class="small">${esc(c.subject)}${c.covered_by.length ? ` <span class="chip">oracle of ${esc(c.covered_by.join(", "))}</span>` : ""}
            <details><summary class="small muted">why</summary><div class="small">${esc(c.reasons.join("; "))}</div></details></td>
          <td><button data-pick="${esc(c.sha)}">use</button></td></tr>`).join("")}</table>`;
      $("#cands").querySelectorAll("button[data-pick]").forEach(b => b.onclick = () => { $("#c-commit").value = b.dataset.pick.slice(0, 12); $("#c-commit").focus(); });
    } catch (e) { $("#cands").textContent = e.message; }
  };
  $("#c-go").onclick = async () => {
    try {
      const r = await post("/api/intake/tasks", {project, commit: $("#c-commit").value.trim(), describe: $("#c-describe").value,
        provider: $("#c-provider").value, hints_policy: $("#c-hints").value, split: $("#c-split").value, force: $("#c-force").checked});
      location.hash = `#/intake/job/${r.job}`;
    } catch (e) { $("#c-msg").textContent = e.message; }
  };
}

/* ---------------------------------------------------------------- jobs */
async function viewJob(id) {
  let after = 0;
  app.innerHTML = `<p><a class="link" href="#/intake">&larr; intake</a></p><h1>Job ${esc(id)}</h1><div id="j-head" class="muted">...</div>
    <div class="card" style="margin-top:12px"><h2>Log</h2><div class="log" id="j-log"></div></div>`;
  const poll = async () => {
    const j = await api(`/api/intake/jobs/${id}?after=${after}`);
    after = j.log_total;
    const log = $("#j-log");
    if (!log) return;
    log.insertAdjacentHTML("beforeend", j.log.map(l => `<div>${esc(l)}</div>`).join(""));
    log.scrollTop = log.scrollHeight;
    const res = j.result || {};
    $("#j-head").innerHTML = `${esc(j.kind)} ${esc(j.target || "")} &middot; ${chip(j.status, {done: "ok", error: "bad", running: "run"}[j.status])}`
      + (j.error ? `<p class="notice">${esc(j.error)}</p>` : "")
      + (res.task ? ` &middot; <a class="link" href="#/intake/task/${esc(res.task)}">open the review of ${esc(res.task)} &rarr;</a>` : "")
      + (res.project ? ` &middot; <a class="link" href="#/intake/repo/${esc(res.project)}">open ${esc(res.project)} &rarr;</a>` : "")
      + (res.verdict ? ` &middot; verdict ${verdictChip(res.verdict)}` : "");
    if (j.status === "running") timer = setTimeout(() => poll().catch(() => {}), 1500);
  };
  await poll();
}

/* ---------------------------------------------------------------- review */
async function viewReview(id) {
  const d = await api(`/api/intake/tasks/${id}`);
  const draft = d.status === "draft", r = d.repository, f = d.files, v = d.verification, desc = d.description;
  const mark = {block: "bad", warn: "warn", info: ""};
  const warns = d.leakage.findings.filter(x => x.severity === "warn");
  const env = d.environment.settings || {}, prof = d.environment.profile;
  const fd = d.finding, historical = !fd;
  app.innerHTML = `<p><a class="link" href="#/intake">&larr; intake</a></p>
  <h1>${esc(d.id)} ${taskStatusChip(d.status)}</h1>
  <p class="muted">mode ${esc(d.mode)} &middot; split ${esc(d.split.value)} (${esc(d.split.reason)}) &middot; source of the description: ${chip(desc.source)}</p>
  <div class="grid g2">
   <div>
    <div class="card"><h2>1. Repository and commit</h2><div class="kv small"><div>repository</div><div>${esc(r.url)}</div>
      <div>${historical ? "buggy" : "scanned"} revision (agent works here)</div><div><code>${esc(r.buggy_revision)}</code></div></div></div>
    ${fd ? `<div class="card" style="margin-top:16px"><h2>Finding <code>${esc(fd.id)}</code> ${chip(fd.confidence, {high: "bad", medium: "warn"}[fd.confidence] || "")}</h2>
      <div class="kv small"><div>rule</div><div>${esc(fd.rule)}</div><div>location</div><div><code>${esc(fd.file)}:${esc(fd.line)}</code> ${esc(fd.function)}()</div>
      <div>statement</div><div><code>${esc(fd.statement)}</code></div><div>suspicion</div><div>${esc(fd.description)}</div></div>
      <p class="small muted">Exploratory task: no fix and no oracle exist. A run reports the finding as <b>confirmed</b> when the agent's test fails stably at this revision, otherwise <b>unconfirmed</b>; a validated repair is kept as a patch.</p></div>` : ""}
    ${historical ? curator("Historical fix", `<div class="kv small"><div>fix revision</div><div><code>${esc(r.fix_revision)}</code> ${esc(r.fix_date || "")}</div>
      <div>commit message</div><div>${esc(r.fix_subject || "")}</div><div>commit</div><div>${d.links.commit ? `<a class="link" target="_blank" rel="noopener" href="${esc(d.links.commit)}">${esc(d.links.commit)}</a>` : "-"}</div>
      <div>pull request</div><div>${d.links.pull_request ? `<a class="link" target="_blank" rel="noopener" href="${esc(d.links.pull_request)}">${esc(d.links.pull_request)}</a>` : "-"}</div>
      <div>issue</div><div>${d.links.issue ? `<a class="link" target="_blank" rel="noopener" href="${esc(d.links.issue)}">${esc(d.links.issue)}</a>` : "- (none found)"}</div></div>`) : ""}
    <div class="card" style="margin-top:16px"><h2>3. Bug description shown to the agent</h2>
      ${draft ? `<label>Title</label><input id="d-title" type="text" value="${esc(desc.title)}">
        <label>Report</label><textarea id="d-report" rows="12" style="width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:6px">${esc(desc.report)}</textarea>
        <button id="d-save">Save description</button>`
        : `<p><b>${esc(desc.title)}</b></p><div class="skillbody">${esc(desc.report)}</div>`}
      ${desc.alternatives.length ? `<h3>Alternatives</h3>${desc.alternatives.map(a => `<div style="border-top:1px solid var(--line);padding:6px 0">${chip(a.source)} <b>${esc(a.title)}</b>
        ${draft ? `<button data-use="${esc(a.source)}" style="float:right">use this</button>` : ""}<details><summary class="small muted">report</summary><div class="skillbody">${esc(a.report)}</div></details></div>`).join("")}` : ""}
      ${draft && historical ? `<h3>Regenerate</h3><div style="display:flex;gap:8px"><select id="g-src"><option>issue</option><option>changelog</option><option>model</option></select>
        <select id="g-prov">${PROVIDER_OPTS}</select><button id="g-go">Regenerate</button></div>` : ""}
      <div id="d-msg" class="small muted"></div></div>
    ${historical ? curator("Explanation for the reviewer", `${Object.entries(d.explanation.fix_scope).map(([file, fns]) => `<div class="small">fix changes <code>${esc(file)}</code>: ${esc(fns.join(", ") || "(module level)")}</div>`).join("")}
      <div class="small">applicable mutation operators: ${esc(Object.entries(d.explanation.mutants || {}).map(([k, n]) => `${k} x${n}`).join(", ") || "none")}</div>
      <table>${d.explanation.hidden_tests.map(t => `<tr><td class="small"><code>${esc(t.nodeid)}</code><div class="muted">${esc(t.message || "")}</div></td><td>${chip(t.category)}</td></tr>`).join("")}</table>`) : ""}
   </div>
   <div>
    <div class="card"><h2>4. Relevant source files <span class="chip">${esc(f.hints_policy)}</span></h2>
      ${draft ? `<label>Source hints (comma separated)</label><input id="h-hints" type="text" value="${esc(f.source_hints.join(", "))}"><button id="h-save" style="margin-top:6px">Save hints</button>` :
        `<div class="small">${esc(f.source_hints.join(", ") || "(none)")}</div>`}
      ${f.source_hints.map(h => f.hint_reasons[h] ? `<div class="small muted">${esc(h)}: ${esc(f.hint_reasons[h])}</div>` : "").join("")}
      <div class="small" style="margin-top:6px">regression tests: ${esc(f.regression.join(", ") || "(none)")} &middot; style reference: ${esc(f.style_reference || "-")}</div>
      ${draft ? `<label>Split</label><select id="s-split"><option ${d.split.value === "development" ? "selected" : ""}>development</option><option ${d.split.value === "heldout" ? "selected" : ""}>heldout</option></select>` : ""}</div>
    ${historical ? curator("Files changed by the fix", `<div class="small">${esc(f.fix_source_files.join(", ") || "-")}</div>`) : ""}
    <div class="card" style="margin-top:16px"><h2>5. Environment and verification</h2><div class="kv small">
      <div>environment</div><div>${esc(d.environment.source)} &middot; ${esc(env.base_image)} &middot; install ${esc(env.install || "pythonpath")}${env.exclude_newer ? ` &middot; deps as of ${esc(env.exclude_newer)}` : ""}</div>
      <div>verification</div><div>${verdictChip(v.verdict)} ${esc(v.reason)}</div>
      ${v.baseline ? `<div>reference tests</div><div>${esc((v.tests || []).join(", "))}: ${esc(v.baseline)}</div>` : ""}
      ${v.counts && historical ? `<div>counts</div><div>fail-to-pass ${esc(v.counts.fail_to_pass)} &middot; pass-to-pass ${esc(v.counts.pass_to_pass)} &middot; fail on fixed ${esc(v.counts.fail_on_fixed)} &middot; reruns ${esc(v.reruns)}</div>` : ""}
      </div>${prof ? `<details><summary class="small">detected profile</summary>${profileHtml(prof, [])}</details>` : ""}</div>
    <div class="card" style="margin-top:16px"><h2>6. Uncertainty / missing information</h2>${d.uncertainties.map(u => `<div class="small">&#9888; ${esc(u)}</div>`).join("") || `<span class="muted">none</span>`}</div>
    <div class="card" style="margin-top:16px"><h2>7. Might the description reveal the fix?</h2>
      ${d.leakage.findings.map(x => `<div class="small">${chip(x.severity, mark[x.severity])} [${esc(x.field)}] ${esc(x.message)}</div>`).join("") || `<span class="muted">no finding</span>`}
      ${draft && historical ? `<div style="display:flex;gap:8px;margin-top:10px"><select id="k-prov">${PROVIDER_OPTS.replace('<option value="">no model</option>', "")}</select><button id="k-go">Run model-based check</button></div>` : ""}</div>
    ${draft ? `<div class="card" style="margin-top:16px"><h2>Decision</h2>
      ${d.checks.blockers.length ? `<p class="notice">cannot approve: ${esc(d.checks.blockers.join("; "))}</p>` : ""}
      ${warns.length ? `<div class="check"><input type="checkbox" id="a-ack"> I have read the ${warns.length} leakage warning(s) and accept them</div>` : ""}
      <label>Note for the record</label><input id="a-note" type="text">
      <button class="primary" id="a-go" ${d.checks.blockers.length ? "disabled" : ""}>Approve: the task becomes ready to run</button>
      <label>Reason for rejection</label><input id="x-reason" type="text"><button id="x-go" style="margin-top:6px">Reject</button>
      <div id="a-msg" class="small muted" style="margin-top:8px"></div></div>`
      : `<div class="card" style="margin-top:16px"><h2>History</h2>${d.history.map(x => `<div class="small">${taskStatusChip(x.status)} ${esc(x.at)} - ${esc(x.note || "")}</div>`).join("")}</div>`}
   </div>
  </div>`;
  if (!draft) return;
  const act = async (fn, msgSel = "#d-msg") => { try { await fn(); } catch (e) { $(msgSel).textContent = e.message; } };
  const reload = () => viewReview(id).catch(e => app.innerHTML = `<p class="notice">${esc(e.message)}</p>`);
  $("#d-save").onclick = () => act(async () => { await post(`/api/intake/tasks/${id}/update`, {title: $("#d-title").value, report: $("#d-report").value}); reload(); });
  $("#h-save").onclick = () => act(async () => { await post(`/api/intake/tasks/${id}/update`, {source_hints: $("#h-hints").value}); reload(); });
  $("#s-split").onchange = () => act(async () => { await post(`/api/intake/tasks/${id}/update`, {split: $("#s-split").value}); reload(); });
  app.querySelectorAll("button[data-use]").forEach(b => b.onclick = () => act(async () => { await post(`/api/intake/tasks/${id}/use`, {source: b.dataset.use}); reload(); }));
  if ($("#g-go")) $("#g-go").onclick = () => act(async () => { const r = await post(`/api/intake/tasks/${id}/describe`, {source: $("#g-src").value, provider: $("#g-prov").value}); location.hash = `#/intake/job/${r.job}`; });
  if ($("#k-go")) $("#k-go").onclick = () => act(async () => { const r = await post(`/api/intake/tasks/${id}/check-leakage`, {provider: $("#k-prov").value}); location.hash = `#/intake/job/${r.job}`; });
  $("#a-go").onclick = () => act(async () => {
    await post(`/api/intake/tasks/${id}/approve`, {acknowledge_warnings: $("#a-ack") ? $("#a-ack").checked : false, note: $("#a-note").value});
    reload();
  }, "#a-msg");
  $("#x-go").onclick = () => act(async () => { await post(`/api/intake/tasks/${id}/reject`, {reason: $("#x-reason").value}); reload(); }, "#a-msg");
}
