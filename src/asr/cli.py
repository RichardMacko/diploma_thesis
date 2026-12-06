"""Command-line interface: ``asr <command>`` (see ``asr --help``)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _print(s: str) -> None:
    try:
        print(s, flush=True)
    except UnicodeEncodeError:
        print(s.encode("ascii", "replace").decode(), flush=True)


def cmd_tasks(a):
    from asr.config import list_tasks
    for t in list_tasks():
        _print(f"{t.id:32} {t.status:6} {t.mode:11} {t.project:10} {t.revision[:10]}  [{t.split}] {t.bug_title[:70]}")


def cmd_prepare(a):
    from asr.config import load_task
    from asr.execution import make_executor
    from asr.workspace import ensure_mirror
    t = load_task(a.task)
    m = ensure_mirror(t.project, t.repo_url, source=a.mirror_source, fetch=a.fetch)
    _print(f"mirror: {m.path} (revision present: {m.has_commit(t.revision)})")
    info = make_executor(t.environment).prepare(log=_print)
    _print(f"environment: {json.dumps({k: v for k, v in info.items() if k != 'dockerfile'})}")


def cmd_run(a):
    from asr.config import RunConfig
    from asr.pipeline import run_experiment
    cfg = RunConfig(provider=a.provider, model=a.model, evaluate=not a.no_eval, replay_from=a.replay,
                    commit_shadow=not a.no_commit, max_improvement_iterations=a.max_improve,
                    stability_reruns=a.reruns, disabled_stages=a.disable_stage or [],
                    disabled_skills=a.disable_skill or [],
                    skill_overrides=dict(s.split("=", 1) for s in (a.skill or [])), allow_draft=a.allow_draft)
    if a.replay:
        cfg.provider = "replay"
    from asr.pipeline import TaskNotReady
    try:
        out = run_experiment(a.task, cfg, run_id=a.run_id, echo=None if a.quiet else _print,
                             mirror_source=a.mirror_source)
    except TaskNotReady as exc:
        sys.exit(f"error: {exc}")
    _print(f"\nexperiment directory: {out}\nreport: {out / 'report.md'}")


def cmd_runs(a):
    from asr.records import list_runs
    for r in list_runs():
        o, e = r.get("outcome") or {}, r.get("evaluation") or {}
        _print(f"{r['run_id']:55} {r['status']:17} test={o.get('test_reproduces_bug')} repair={o.get('repair_validated')} "
               f"mut={o.get('mutation_score')} hidden={e.get('hidden_tests_pass_on_agent_repair')}")


def cmd_show(a):
    from asr.records import find_run_dir
    d = find_run_dir(a.run_id)
    if not d:
        sys.exit(f"run {a.run_id} not found")
    _print((d / "report.md").read_text(encoding="utf-8") if (d / "report.md").exists() else "(no report yet)")


def cmd_skills(a):
    from asr.skills import SkillRegistry
    reg = SkillRegistry()
    for s in reg.skills.values():
        hist = sorted(p.name for p in (s.path / "history").glob("*")) if (s.path / "history").exists() else []
        _print(f"{s.name:40} v{s.version:7} stages={','.join(s.stages):35} history={hist}")


def cmd_lessons(a):
    from asr.skills.evolution import extract_lessons
    for p in extract_lessons(a.run_id, force=a.force):
        _print(str(p))


def cmd_propose(a):
    from asr.llm.base import make_provider
    from asr.skills.evolution import propose
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else None
    provider = None if body else make_provider(a.provider, a.model)
    d = propose(a.lesson, provider=provider, body=body, summary=a.summary)
    _print(f"proposal: {d}\n" + (d / "diff.patch").read_text(encoding="utf-8"))


def cmd_apply(a):
    from asr.skills.evolution import apply_proposal
    _print(f"applied; new version {apply_proposal(a.proposal)}")


def cmd_compare(a):
    from asr.skills.evolution import compare_runs
    for g in compare_runs(a.task):
        _print(json.dumps(g))


def cmd_mutants(a):
    from asr.mutation import generate_mutants
    src = Path(a.file).read_text(encoding="utf-8")
    fns = set(a.functions.split(",")) if a.functions else None
    for m in generate_mutants(src, a.file, functions=fns):
        _print(f"{m.id} {m.operator:24} line {m.line:5} {m.function}: {m.description}")


# --- intake: repositories ---------------------------------------------------------------------------
def _intake_call(fn, *args, **kwargs):
    from asr.intake.service import IntakeError
    try:
        return fn(*args, **kwargs)
    except (IntakeError, FileNotFoundError, ValueError) as exc:
        sys.exit(f"error: {exc}")


def _overrides(a) -> dict:
    o = {}
    if getattr(a, "python", None):
        o["base_image"] = f"python:{a.python}-slim"
    if getattr(a, "install", None):
        o["install"] = a.install
    if getattr(a, "timeout", None):
        o["timeout_seconds"] = a.timeout
    if getattr(a, "per_test_timeout", None):
        o["per_test_timeout"] = a.per_test_timeout
    return o


def _print_profile(prof, accepted=()) -> None:
    d = prof.to_dict()
    _print(f"environment at {d['revision'][:12]} ({d['commit_date'][:10]}): {d['name'] or '?'}\n"
           f"  python {d['python']} - {d['python_reason']}\n"
           f"  layout {d['layout']}; install {d['install']} - {d['install_reason']}\n"
           f"  dependencies as of {d['exclude_newer']} (uv --exclude-newer); test deps from: "
           f"{', '.join(d['test_dep_sources']) or 'none found'}\n"
           f"  own pytest plugins: {', '.join(d['pytest_plugins']) or 'none'}")
    for b in d["blockers"]:
        _print(f"  BLOCKER {b['kind']}{' (accepted)' if b['kind'] in accepted else ''}: {b['detail']}")
    for w in d["warnings"]:
        _print(f"  warning {w['kind']}: {w['detail']}")


def cmd_repo_add(a):
    from asr.intake import service
    r = _intake_call(service.add_repo, a.url, project=a.name, env_from_task=a.env_from_task,
                     default_split=a.split, mirror_source=a.mirror_source, fetch=a.fetch,
                     accept_blockers=a.accept_blocker, env_overrides=_overrides(a), detect_env=a.detect_env)
    _print(f"registered {r.project}: {r.url}\n  registry: {r.path}\n  default split: {r.default_split}\n"
           f"  environment: {r.environment_source}")
    if r.detects_environment:
        _, prof = _intake_call(service.detect_environment, r.project, "HEAD")
        _print_profile(prof, r.accepted_blockers)
        if prof.unaccepted(r.accepted_blockers):
            _print("\ncandidates of this repository will be 'blocked' until the blocker is resolved or accepted "
                   "(asr repo add <url> --accept-blocker <kind>)")


def cmd_repo_env(a):
    from asr.intake import service
    env, prof = _intake_call(service.detect_environment, a.project, a.rev)
    repo = service.load_repo(a.project)
    _print_profile(prof, repo.accepted_blockers)
    if not repo.detects_environment:
        _print(f"\nnote: {a.project} uses a fixed environment ({repo.environment_source}); detection shown for comparison")
    if a.json:
        _print(json.dumps({"environment": env.__dict__, "profile": prof.to_dict()}, indent=2))


def cmd_repo_list(a):
    from asr.intake import service
    for r in service.list_repos():
        _print(f"{r.project:16} {r.default_split:11} env={r.environment_source:40} {r.url}")


def cmd_repo_candidates(a):
    from asr.intake import service
    res = _intake_call(service.mine_candidates, a.project, since=a.since, until=a.until,
                       relevance=not a.no_relevance, fetch=a.fetch)
    if a.json:
        _print(json.dumps(res.to_dict(), indent=2))
        return
    s = res.stats
    _print(f"{s['commits_scanned']} commit(s) scanned on {s['ref']} ({s['head'][:10]})"
           + (f" since {s['since']}" if s['since'] else "") + (f" until {s['until']}" if s['until'] else "")
           + f"\n  {s['change_source_and_tests']} change source AND tests; {s['interruption_vocabulary']} of them use "
           f"interruption-safety vocabulary -> {s['candidates']} candidate(s)\n")
    _print(f"{'#':>3}  {'commit':8} {'date':10} {'score':>5} {'mut':>3}  subject")
    for i, c in enumerate(res.candidates[:a.limit], 1):
        mut = "-" if c.mutants is None else str(sum(c.mutants.values()))
        extra = f"   [oracle of: {', '.join(c.covered_by)}]" if c.covered_by else ""
        _print(f"{i:>3}  {c.short:8} {c.date[:10]} {c.score:>5.1f} {mut:>3}  {c.subject[:80]}{extra}")
        if a.reasons:
            _print("          " + "; ".join(c.reasons))
    if len(res.candidates) > a.limit:
        _print(f"... {len(res.candidates) - a.limit} more (use --limit)")
    _print(f"\nnext: asr task create {a.project} --commit <commit>")


def cmd_repo_verify(a):
    from asr.intake import service
    v = _intake_call(service.verify_commit, a.project, a.commit, reruns=a.reruns, log=_print)
    _print(json.dumps({k: v.get(k) for k in ("verdict", "reason", "buggy_revision", "fix_revision", "counts",
                                             "hidden_tests", "hidden_test_files", "mutants", "log_dir")}, indent=2))


def cmd_repo_survey(a):
    from asr.intake import service
    out = _intake_call(service.survey, a.project, since=a.since, until=a.until, top=a.top, reruns=a.reruns, log=_print)
    data = json.loads(out.read_text(encoding="utf-8"))
    _print(f"\nsurvey written to {out}\nverdicts: {data['verdicts']}")


def cmd_repo_scan(a):
    from asr.intake import service
    s = _intake_call(service.scan, a.project, a.rev)
    order = {"high": 0, "medium": 1, "low": 2}
    shown = [f for f in s["findings"] if order.get(f["confidence"], 9) <= order[a.min_confidence]]
    _print(f"{s['project']} @ {s['revision'][:12]} ({s.get('revision_date', '')[:10]}): {s['files_scanned']} source files, "
           f"{len(s['findings'])} finding(s) {s['counts']}")
    for f in shown[:a.top]:
        _print(f"  {f['id']}  {f['confidence']:6} {f['rule']:26} {f['file']}:{f['line']} {f['function']}")
        _print(f"      {f['statement'][:110]}")
    if len(shown) > a.top:
        _print(f"  ... {len(shown) - a.top} more (--top)")
    _print(f"\nstored in intake/scans/. Draft a task with: asr task from-finding {a.project} <finding-id>")


def cmd_repo_scan_recall(a):
    from asr.intake import service
    r = _intake_call(service.scan_recall, a.project, fixes=a.fix or None)
    for row in r["rows"]:
        mark = "HIT " if row["hit"] else ("miss" if row["changed_functions"] else "n/a ")
        fns = "; ".join(f"{f}: {', '.join(x)}" for f, x in row["changed_functions"].items())
        _print(f"  {mark} {row['fix'][:10]}  {fns[:90]}")
        for h in row["hits"]:
            _print(f"         {h['rule']} ({h['confidence']}) {h['function']}:{h['line']}")
    _print(f"\nrecall: {r['hits']}/{r['measurable']} known fixes had a finding in a function the fix changed "
           f"({r['fixes'] - r['measurable']} fix(es) change no function)")


# --- intake: tasks ---------------------------------------------------------------------------------------
def _intake_provider(a):
    """LLM provider for model descriptions / the model-based leakage check (``--provider``)."""
    if not getattr(a, "provider", None):
        return None
    from asr.llm.base import make_provider
    return make_provider(a.provider, a.model)


def cmd_task_create(a):
    from asr.intake import service, terminal
    report = Path(a.description_file).read_text(encoding="utf-8") if a.description_file else ""
    provider = _intake_provider(a)
    data = _intake_call(service.create_task, a.project, a.commit, task_id=a.task_id, title=a.title or "",
                        report=report, hints=a.hint or [], hints_policy=a.hints_policy, split=a.split,
                        reruns=a.reruns, force=a.force, log=_print, describe_with=a.describe, provider=provider)
    _print("")
    if a.no_review or not sys.stdin.isatty():
        _print(terminal.render_review(data))
        _print(f"\ndraft created. Review and approve with: asr task review {data['id']}")
    else:
        terminal.interactive_review(data["id"], say=_print, provider=provider)


def cmd_task_from_finding(a):
    from asr.intake import service, terminal
    data = _intake_call(service.create_task_from_finding, a.project, a.finding, revision=a.rev, task_id=a.task_id,
                        split=a.split, force=a.force, check_env=not a.no_env_check, log=_print)
    _print("")
    if a.no_review or not sys.stdin.isatty():
        _print(terminal.render_review(data))
        _print(f"\nexploratory draft created. Review and approve with: asr task review {data['id']}")
    else:
        terminal.interactive_review(data["id"], say=_print)


def cmd_task_describe(a):
    from asr.intake import service, terminal
    data = _intake_call(service.describe_task, a.task, a.source, provider=_intake_provider(a), log=_print)
    _print(terminal.render_review(data))


def cmd_task_check_leakage(a):
    from asr.intake import service, terminal
    provider = _intake_provider(a)
    if provider is None:
        sys.exit("error: --provider is required for the model-based leakage check")
    data = _intake_call(service.check_leakage_model, a.task, provider)
    ml = data["description"]["model_leakage"]
    _print(f"model-based leakage check: {ml['verdict']}")
    for f in ml.get("findings", []):
        _print(f"  \"{f.get('quote', '')}\" - {f.get('reason', '')}")


def cmd_task_review(a):
    from asr.intake import service, terminal
    if a.print:
        _print(terminal.render_review(_intake_call(service.review_data, a.task)))
        return
    _intake_call(terminal.interactive_review, a.task, say=_print, provider=_intake_provider(a))


def cmd_task_approve(a):
    from asr.intake import service, terminal
    data = _intake_call(service.review_data, a.task)
    _print(terminal.render_review(data))
    if not a.yes:
        sys.exit("\nnon-interactive approval needs --yes (and --acknowledge-warnings if there are leakage warnings);"
                 f" or run: asr task review {a.task}")
    data = _intake_call(service.approve, a.task, acknowledge_warnings=a.acknowledge_warnings, note=a.note or "",
                        review_text=terminal.render_review(data))
    _print(f"\n{a.task} approved (status {data['status']}). Run it with: asr run {a.task}")


def cmd_task_reject(a):
    from asr.intake import service
    _intake_call(service.reject, a.task, a.reason)
    _print(f"{a.task} rejected")


def cmd_task_list(a):
    from asr.intake import service
    for t in service.intake_tasks():
        _print(f"{t['id']:32} {t['status']:9} {t['mode']:11} {t['verdict']:24} {t['fix']}  {t['subject'][:60]}")


def cmd_web(a):
    from asr.web.server import serve
    serve(a.host, a.port)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="asr", description="Adaptive AI-driven testing and repair of interruption-safety bugs")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tasks", help="list tasks").set_defaults(fn=cmd_tasks)
    s = sub.add_parser("prepare", help="create the upstream mirror and build the test environment")
    s.add_argument("task"); s.add_argument("--mirror-source", help="local clone to mirror instead of the network")
    s.add_argument("--fetch", action="store_true"); s.set_defaults(fn=cmd_prepare)
    s = sub.add_parser("run", help="run one experiment")
    s.add_argument("task")
    s.add_argument("--provider", default="claude-code", choices=["claude-code", "anthropic", "replay"])
    s.add_argument("--model", default="sonnet")
    s.add_argument("--run-id"); s.add_argument("--replay", metavar="RUN_ID", help="replay recorded LLM responses")
    s.add_argument("--no-eval", action="store_true", help="skip the hidden evaluation")
    s.add_argument("--no-commit", action="store_true", help="do not commit to the shadow repository")
    s.add_argument("--max-improve", type=int, default=3); s.add_argument("--reruns", type=int, default=3)
    s.add_argument("--disable-stage", action="append", choices=["improve", "strategy"], help="ablation")
    s.add_argument("--disable-skill", action="append", help="ablation: run without this skill")
    s.add_argument("--skill", action="append", metavar="NAME=VERSION", help="pin an older skill version")
    s.add_argument("--mirror-source"); s.add_argument("--quiet", action="store_true")
    s.add_argument("--allow-draft", action="store_true", help="run a task that has not been approved yet")
    s.set_defaults(fn=cmd_run)
    # intake: repositories
    rp = sub.add_parser("repo", help="register repositories and mine candidate bugs (intake)").add_subparsers(dest="rcmd", required=True)
    s = rp.add_parser("add", help="register a repository (mirror + registry entry)")
    s.add_argument("url"); s.add_argument("--name", help="project name (default: from the URL)")
    s.add_argument("--env-from-task", help="use the fixed test environment of an existing task instead of detection")
    s.add_argument("--detect-env", action="store_true",
                   help="switch a registered repository from a fixed environment to per-revision detection")
    s.add_argument("--split", choices=["development", "heldout"], help="default split for its tasks")
    s.add_argument("--accept-blocker", action="append", metavar="KIND",
                   help="accept an environment blocker (native-extension, services, python-version, no-metadata)")
    s.add_argument("--python", help="override the detected Python version (e.g. 3.12)")
    s.add_argument("--install", choices=["pythonpath", "package"], help="override the detected install mode")
    s.add_argument("--timeout", type=int, help="overall pytest timeout in seconds (default 600)")
    s.add_argument("--per-test-timeout", type=int, help="per-test timeout in seconds (default 30)")
    s.add_argument("--mirror-source"); s.add_argument("--fetch", action="store_true"); s.set_defaults(fn=cmd_repo_add)
    rp.add_parser("list", help="registered repositories").set_defaults(fn=cmd_repo_list)
    s = rp.add_parser("env", help="show the detected test environment of a revision (no execution)")
    s.add_argument("project"); s.add_argument("--rev", default="HEAD"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_repo_env)
    s = rp.add_parser("candidates", help="historical mode: candidate fix commits from the Git history")
    s.add_argument("project"); s.add_argument("--since"); s.add_argument("--until")
    s.add_argument("--limit", type=int, default=25); s.add_argument("--reasons", action="store_true")
    s.add_argument("--no-relevance", action="store_true", help="skip the mutation-relevance check (faster)")
    s.add_argument("--json", action="store_true"); s.add_argument("--fetch", action="store_true")
    s.set_defaults(fn=cmd_repo_candidates)
    s = rp.add_parser("verify", help="verify one fix commit (oracle by test transplantation), no draft")
    s.add_argument("project"); s.add_argument("commit"); s.add_argument("--reruns", type=int, default=3)
    s.set_defaults(fn=cmd_repo_verify)
    s = rp.add_parser("survey", help="verify all mined candidates; writes intake/surveys/<project>-<date>.json")
    s.add_argument("project"); s.add_argument("--since"); s.add_argument("--until"); s.add_argument("--top", type=int)
    s.add_argument("--reruns", type=int, default=3); s.set_defaults(fn=cmd_repo_survey)
    s = rp.add_parser("scan", help="exploratory mode: static scan of a revision for suspected interruption-safety problems")
    s.add_argument("project"); s.add_argument("--rev", help="revision to scan (default: HEAD of the mirror)")
    s.add_argument("--min-confidence", choices=["high", "medium", "low"], default="low")
    s.add_argument("--top", type=int, default=40); s.set_defaults(fn=cmd_repo_scan)
    s = rp.add_parser("scan-recall", help="measure the scanner: does it flag the code of known fixes before they were made?")
    s.add_argument("project"); s.add_argument("--fix", action="append", help="fix commit (default: oracle + survey fixes)")
    s.set_defaults(fn=cmd_repo_scan_recall)
    # intake: tasks
    tp = sub.add_parser("task", help="create, review and approve tasks (intake)").add_subparsers(dest="tcmd", required=True)
    s = tp.add_parser("create", help="historical mode: verify a fix commit and create a draft task + oracle")
    s.add_argument("project"); s.add_argument("--commit", required=True); s.add_argument("--task-id")
    s.add_argument("--title"); s.add_argument("--description-file", help="bug description (text file)")
    s.add_argument("--hint", action="append", help="source file to give as hint (policy issue)")
    s.add_argument("--hints-policy", choices=["issue", "oracle-files", "none"], default="issue")
    s.add_argument("--split", choices=["development", "heldout"]); s.add_argument("--reruns", type=int, default=3)
    s.add_argument("--force", action="store_true", help="re-create an existing draft")
    s.add_argument("--no-review", action="store_true", help="do not start the interactive review")
    s.add_argument("--describe", choices=["auto", "issue", "changelog", "model", "manual"], default="auto",
                   help="description source (auto: issue -> changelog -> model; manual if --title is given)")
    s.add_argument("--provider", choices=["claude-code", "anthropic"],
                   help="LLM for a model-written description and the model-based leakage check")
    s.add_argument("--model")
    s.set_defaults(fn=cmd_task_create)
    s = tp.add_parser("from-finding", help="exploratory mode: draft a task (no oracle) from a stored scan finding")
    s.add_argument("project"); s.add_argument("finding"); s.add_argument("--rev", help="scan revision (default: any stored scan)")
    s.add_argument("--task-id"); s.add_argument("--split", choices=["development", "heldout"])
    s.add_argument("--force", action="store_true"); s.add_argument("--no-review", action="store_true")
    s.add_argument("--no-env-check", action="store_true", help="skip running the reference tests at the revision")
    s.set_defaults(fn=cmd_task_from_finding)
    s = tp.add_parser("review", help="interactive review of a draft (edit, approve, reject)")
    s.add_argument("task"); s.add_argument("--print", action="store_true", help="only print the review")
    s.add_argument("--provider", choices=["claude-code", "anthropic"]); s.add_argument("--model")
    s.set_defaults(fn=cmd_task_review)
    s = tp.add_parser("describe", help="(re)generate the description of a draft from issue, changelog or model")
    s.add_argument("task"); s.add_argument("--source", required=True, choices=["issue", "changelog", "model"])
    s.add_argument("--provider", choices=["claude-code", "anthropic"]); s.add_argument("--model")
    s.set_defaults(fn=cmd_task_describe)
    s = tp.add_parser("check-leakage", help="model-based check whether the description reveals the fix")
    s.add_argument("task"); s.add_argument("--provider", choices=["claude-code", "anthropic"], default="claude-code")
    s.add_argument("--model"); s.set_defaults(fn=cmd_task_check_leakage)
    s = tp.add_parser("approve", help="non-interactive approval")
    s.add_argument("task"); s.add_argument("--yes", action="store_true")
    s.add_argument("--acknowledge-warnings", action="store_true"); s.add_argument("--note")
    s.set_defaults(fn=cmd_task_approve)
    s = tp.add_parser("reject", help="reject a draft"); s.add_argument("task"); s.add_argument("--reason", required=True)
    s.set_defaults(fn=cmd_task_reject)
    tp.add_parser("list", help="tasks created by intake").set_defaults(fn=cmd_task_list)
    sub.add_parser("runs", help="list runs").set_defaults(fn=cmd_runs)
    s = sub.add_parser("show", help="print a run report"); s.add_argument("run_id"); s.set_defaults(fn=cmd_show)
    sk = sub.add_parser("skills", help="skill management").add_subparsers(dest="skcmd", required=True)
    sk.add_parser("list").set_defaults(fn=cmd_skills)
    s = sk.add_parser("propose", help="draft a skill revision from lessons")
    s.add_argument("--lesson", action="append", required=True)
    s.add_argument("--body-file", help="manual revision instead of an LLM draft"); s.add_argument("--summary")
    s.add_argument("--provider", default="claude-code"); s.add_argument("--model", default="sonnet")
    s.set_defaults(fn=cmd_propose)
    s = sk.add_parser("apply", help="apply a reviewed proposal (bumps version)"); s.add_argument("proposal"); s.set_defaults(fn=cmd_apply)
    s = sub.add_parser("lessons", help="extract lessons from a finished run"); s.add_argument("run_id")
    s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_lessons)
    s = sub.add_parser("compare", help="compare runs grouped by skill versions"); s.add_argument("--task"); s.set_defaults(fn=cmd_compare)
    s = sub.add_parser("mutants", help="list mutants for a Python file"); s.add_argument("file")
    s.add_argument("--functions"); s.set_defaults(fn=cmd_mutants)
    s = sub.add_parser("web", help="start the web UI"); s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765); s.set_defaults(fn=cmd_web)
    a = p.parse_args(argv)
    a.fn(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
