"""Repository mode of ``asr run``: a whole repository, no task (skill ``repository-interruption-test-suite``).

The model does the work: Claude Code with tools, interactively, in a sandbox of one revision without
history. It reads the skill, the test-pattern battery and the experience, builds concrete tests from the
patterns, runs them through ``asr run-tests`` (the project's environment, Docker, no network) and stops at
every proven bug to propose a fix as an edit; the human accepts or declines it in Claude Code's diff
dialog and the run goes on. The framework prepares, runs tests and records - in the same place as every
other run (``asr runs``, ``asr show``, web).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

from asr.config import Environment
from asr.execution import make_executor
from asr.execution.pytest_runner import PytestRunner
from asr.paths import layout
from asr.records import find_run_dir, framework_revision, run_index_dir
from asr.skills import battery
from asr.skills.registry import SkillRegistry
from asr.util import now_iso, read_json, run_id_now, write_json
from asr.workspace import ShadowRepo, create_sandbox
from asr.workspace.sandbox import Sandbox, remove_tree

SKILL = "repository-interruption-test-suite"
WORK = ".asr-run"              # agent work area inside the sandbox, never part of the diffs
DECISIONS = ("apply", "reject-fix", "not-a-bug", "later")

BRIEF = """# How this run works

- Repository: {project} at revision {revision} (snapshot without history). You are in its root.
- Test-pattern battery: {battery}
- Experience: {experience}
- Run tests ONLY with this command (Docker, no network, the project's test environment):
    {test_cmd} <pytest arguments>
  e.g. `{test_cmd} tests/test_interruption_pool.py -k cancel`. Do not run pytest or project code directly.
- Fix check (Step 7): write the complete fixed version of each production file to
  `{work}/fix/<same path>` (e.g. `{work}/fix/src/pkg/_core.py`) and run
    {test_cmd} --fix <pytest arguments>
  which runs on a throw-away copy with those files laid over the code. The real files stay untouched.
  Clear `{work}/fix/` before the next fix check.
- Mutants (optional tool, Step 6b - use it when you think it helps):
    {test_cmd} --mutate <production file> [--functions f1,f2] <pytest arguments>
  applies the framework's interruption-safety mutants (remove a shield, delete a finally body, swallow
  a cancellation, narrow `except BaseException`, drop a cancellation checkpoint, drop a cleanup call)
  one at a time on a throw-away copy and reports which ones your tests kill. For a mutation of your
  own, put a deliberately broken file into `{work}/fix/` and run with --fix.
- Checkpoint (Step 8): propose the fix as an edit of the real production file. The human sees it as a
  diff and accepts (= apply) or declines it; ask for "reject fix", "not a bug" or "later" in your message.
- At the end write `{work}/report.md` (Step 9) and `{work}/results.json`:
  {{
    "suitable": true,
    "findings": [{{"id": "F1", "title": "...", "tests": ["tests/...::test_x"], "patterns": ["P1"],
                  "decision": "apply|reject-fix|not-a-bug|later"}}],
    "patterns_used": [{{"pattern": "P1", "tests": ["..."], "result": "bug|held|false-alarm|test-error"}}],
    "battery_proposals": [{{"pattern": "P3 (to improve it) or omit (new pattern)", "title": "...",
                           "text": "general pattern in the battery's format: description, - fits:, - techniques:,
                                    - invariants:, ### Test skeleton with a code block", "why": "evidence from this run"}}],
    "lessons": [{{"title": "...", "lesson": "general advice", "kind": "try-first|avoid|check",
                 "stage": "exploration|test-generation|repair", "evidence": ["..."]}}]
  }}
  `result` per pattern: bug = it found a finding the human did not call "not a bug"; false-alarm = the
  human called it "not a bug"; held = its tests passed; test-error = you could not make a valid test.
  The human reviews proposals and lessons with `asr review`.
- When you are done, say so; the human closes the session and the framework records the result.
"""


def _skill():
    return SkillRegistry().skills[SKILL]


def _sandbox_root(project: str, run_id: str) -> Path:
    return layout().project_dir(project) / "sandboxes" / run_id


def test_command(run_id: str) -> str:
    return f"{Path(sys.executable).as_posix()} -m asr run-tests {run_id}"


def known_tasks(project: str, revision: str) -> list[dict[str, str]]:
    """Tasks whose buggy revision is this one (for measuring a run on a historical revision; never shown
    to the model). A held-out task makes the whole run held-out: nothing is learned from it."""
    import tomllib
    out = []
    for f in sorted(layout().tasks.glob("*/task.toml")):
        d = tomllib.loads(f.read_text(encoding="utf-8"))
        if d.get("project") == project and (d.get("repository") or {}).get("revision") == revision:
            out.append({"id": d.get("id", f.parent.name), "split": d.get("split", "development")})
    return out


def prepare(project: str, url: str, revision: str, mirror, env: Environment, experience: dict[str, Any] | None,
            model: str | None = None, run_id: str | None = None, log: Callable[[str], None] = print,
            use_battery: bool = True) -> Path:
    run_id = run_id or run_id_now(f"{project}-repo")
    out = ShadowRepo(project).ensure(url).experiment_dir(run_id)
    write_json(run_index_dir() / f"{run_id}.json", {"run_id": run_id, "dir": str(out)})
    sb = create_sandbox(mirror, revision, _sandbox_root(project, run_id) / "work")
    with (sb.path / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.write(f"\n/{WORK}/\n")
    work = sb.path / WORK
    (work / "fix").mkdir(parents=True)
    env_info = make_executor(env).prepare(log=log)
    if experience:
        from asr.agent.experience import freeze
        freeze(experience, out)
        (work / "experience.md").write_text(experience["text"], encoding="utf-8")
        exp_note = f"`{WORK}/experience.md` (version {experience['id']}) - read it in Step 3."
    else:
        exp_note = "none for this run (skip it in Step 3)."
    bat = battery.snapshot() if use_battery else None
    if bat:
        for dest in (work / "battery.md", out / "battery.md"):
            dest.write_text(bat["text"], encoding="utf-8")
        bat_note = f"`{WORK}/battery.md` (version {bat['id']}, patterns {', '.join(bat['patterns'])}) - read it in Step 3."
    else:
        bat_note = "none for this run: plan the tests from the techniques of the skill alone."
    (work / "brief.md").write_text(BRIEF.format(project=project, revision=revision[:12], work=WORK,
                                                test_cmd=test_command(run_id), experience=exp_note,
                                                battery=bat_note), encoding="utf-8")
    known = known_tasks(project, revision)
    write_json(out / "run.json", {
        "run_id": run_id, "kind": "repository", "status": "running", "started": now_iso(),
        "task": {"id": f"repo:{project}", "project": project, "repository": url, "revision": revision,
                 "split": "heldout" if any(t["split"] == "heldout" for t in known) else "development"},
        "known_tasks": known, "framework": framework_revision(),
        "upstream": {"url": url, "revision": revision, "mirror": str(mirror.path)}, "sandbox": str(sb.path),
        "environment_spec": asdict(env), "environment": {k: v for k, v in env_info.items() if k != "dockerfile"},
        "provider": {"provider": "claude-code", "model": model, "mode": "interactive"},
        "skills": [_skill().ref()], "experience": experience["id"] if experience else "off",
        "battery": bat["id"] if bat else "off", "outcome": {}})
    return out


def system_prompt(run_dir: Path) -> str:
    rec = read_json(run_dir / "run.json")
    brief = (Path(rec["sandbox"]) / WORK / "brief.md").read_text(encoding="utf-8")
    return f"{_skill().body.strip()}\n\n{brief}"


def launch(run_dir: Path, model: str | None) -> int:
    """Interactive Claude Code in the sandbox. Allowed without asking: reading, writing tests and the work
    area, the test command. Everything else - above all an edit of production code - asks the human."""
    from asr.llm.claude_code import find_claude
    rec = read_json(run_dir / "run.json")
    cmd = [find_claude(), "Start: follow the skill from Step 0.",
           "--append-system-prompt", system_prompt(run_dir),
           "--setting-sources", "", "--strict-mcp-config",
           "--disallowedTools", "WebFetch", "WebSearch",
           "--allowedTools", "Read", "Grep", "Glob", "Edit(./tests/**)", "Write(./tests/**)",
           f"Edit(./{WORK}/**)", f"Write(./{WORK}/**)", f"Bash({test_command(rec['run_id'])}:*)"]
    if model:
        cmd += ["--model", model]
    return subprocess.run(cmd, cwd=rec["sandbox"]).returncode


def run(project: str, url: str, revision: str, mirror, env: Environment, experience: dict[str, Any] | None,
        model: str | None = None, run_id: str | None = None, log: Callable[[str], None] = print,
        launcher: Callable[[Path, str | None], int] = launch, use_battery: bool = True) -> Path:
    out = prepare(project, url, revision, mirror, env, experience, model=model, run_id=run_id, log=log,
                  use_battery=use_battery)
    rec = read_json(out / "run.json")
    log(f"run {rec['run_id']}: {project} @ {revision[:12]}, sandbox {rec['sandbox']}")
    t0 = time.monotonic()
    try:
        launcher(out, model)
    finally:
        rec = finish(out, seconds=round(time.monotonic() - t0, 1))
    from asr.skills.review import learn_from_run
    rec["learning"] = learn_from_run(rec)
    write_json(out / "run.json", rec)
    return out


def _run_dir(run_id: str) -> tuple[Path, dict[str, Any]]:
    out = find_run_dir(run_id)
    rec = read_json(out / "run.json") if out else None
    if not rec or rec.get("kind") != "repository":
        raise FileNotFoundError(f"repository run {run_id} not found")
    return out, rec


def _fix_copy(sandbox: Path) -> Path:
    """Throw-away copy of the sandbox with ``.asr-run/fix/**`` laid over it."""
    scratch = sandbox.parent / "fix-copy"
    remove_tree(scratch)
    shutil.copytree(sandbox, scratch, ignore=shutil.ignore_patterns(".git", WORK, "__pycache__", ".pytest_cache"))
    fix = sandbox / WORK / "fix"
    files = [p for p in fix.rglob("*") if p.is_file()]
    if not files:
        raise ValueError(f"no proposed files in {WORK}/fix/")
    for p in files:
        dest = scratch / p.relative_to(fix)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    return scratch


def run_tests(run_id: str, args: list[str], fix: bool = False) -> int:
    """``asr run-tests``: the agent's only way to run tests."""
    out, rec = _run_dir(run_id)
    sandbox = Path(rec["sandbox"])
    runner = PytestRunner(make_executor(Environment(**rec["environment_spec"])), out / "executions")
    runner._n = len(list((out / "executions").glob("*"))) if (out / "executions").exists() else 0
    args = [a for a in args if a != "--"]
    res = runner.run(_fix_copy(sandbox) if fix else sandbox, args, label=("fix-" if fix else "") + "-".join(args)[:40])
    lines = (Path(res.log_dir) / "output.txt").read_text(encoding="utf-8").splitlines()
    print("\n".join(lines[-400:]))
    print(f"\n[asr] status={res.status} on={'fix copy' if fix else 'repository'} counts={res.counts}")
    with (out / "test-runs.log").open("a", encoding="utf-8") as f:
        f.write(f"{now_iso()} fix={fix} status={res.status} args={' '.join(args)}\n")
    return 0 if res.status == "pass" else 1


def mutate(run_id: str, file: str, args: list[str], functions: list[str] | None = None) -> int:
    """``asr run-tests <run> --mutate FILE``: the framework's interruption-safety mutants of one production
    file, each run against the given tests on a throw-away copy (the repository the human sees stays
    untouched). A surviving mutant is a place where the tests would not notice an interruption bug."""
    from asr.mutation import generate_mutants
    from asr.mutation.engine import MutationEngine, summarize
    out, rec = _run_dir(run_id)
    sandbox = Path(rec["sandbox"])
    src = (sandbox / file).read_text(encoding="utf-8")
    mutants = generate_mutants(src, file, functions=set(functions) if functions else None)
    if not mutants:
        print(f"[asr] no interruption-safety mutants for {file}"
              + (f" in {', '.join(functions)}" if functions else "") + "; mutate by hand with --fix if needed")
        return 0
    copy = sandbox.parent / "mutation-copy"
    remove_tree(copy)
    shutil.copytree(sandbox, copy, ignore=shutil.ignore_patterns(".git", WORK, "__pycache__", ".pytest_cache"))
    runner = PytestRunner(make_executor(Environment(**rec["environment_spec"])), out / "executions")
    runner._n = len(list((out / "executions").glob("*"))) if (out / "executions").exists() else 0
    args = [a for a in args if a != "--"]
    base = runner.run(copy, args, label="mutation-baseline")
    if base.status != "pass":
        print(f"[asr] the selected tests do not pass on the unmutated code (status={base.status}); "
              "select passing tests first")
        remove_tree(copy)
        return 1
    results = MutationEngine(runner).evaluate(copy, mutants, args, label="mutant")
    remove_tree(copy)
    for r in results:
        m = r.mutant
        print(f"{r.status:9} {m.id} {m.operator:26} {m.function}:{m.line}  {m.description}"
              + (f"  <- killed by {', '.join(r.killing_tests[:2])}" if r.killing_tests else ""))
    s = summarize(results)
    print(f"\n[asr] mutants of {file}: killed {s['killed']}, survived {s['survived']}, invalid {s['invalid']}, "
          f"error {s['error']}; score {s['score']}")
    n = len(list(out.glob("mutation-*.json"))) + 1
    write_json(out / f"mutation-{n:02d}.json", {"file": file, "functions": functions, "tests": args,
                                                 "summary": s, "results": [r.to_dict() for r in results]})
    with (out / "test-runs.log").open("a", encoding="utf-8") as f:
        f.write(f"{now_iso()} mutate={file} killed={s['killed']} survived={s['survived']} args={' '.join(args)}\n")
    return 0


def session_usage(sandbox: Path, since: str) -> dict[str, Any] | None:
    """Cost and tokens of the Claude Code session(s) that worked in the sandbox (from Claude Code's own
    transcript, the last ``cost-state`` record of each session file)."""
    name = re.sub(r"[^A-Za-z0-9]", "-", str(sandbox.resolve())).lower()
    root = Path.home() / ".claude" / "projects"
    dirs = [d for d in root.iterdir() if d.is_dir() and d.name.lower() == name] if root.exists() else []
    # a resumed or forked session writes a new file whose cost-state is cumulative for the same process
    # (same startTime): keep the highest state per process
    per_process: dict[Any, dict[str, Any]] = {}
    for d in dirs:
        for f in d.glob("*.jsonl"):
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                if '"cost-state"' not in line:
                    continue
                try:
                    state = json.loads(line)
                except ValueError:
                    continue
                key = state.get("startTime") or f.name
                if (state.get("totalCostUSD") or 0) >= (per_process.get(key, {}).get("totalCostUSD") or 0):
                    per_process[key] = state
    total, models, sessions = 0.0, {}, 0
    for state in per_process.values():
        sessions += 1
        total += state.get("totalCostUSD") or 0
        for m, u in (state.get("modelUsage") or {}).items():
            acc = models.setdefault(m, {"input": 0, "output": 0, "cache_read": 0, "cost_usd": 0.0})
            acc["input"] += (u.get("inputTokens") or 0) + (u.get("cacheCreationInputTokens") or 0)
            acc["output"] += u.get("outputTokens") or 0
            acc["cache_read"] += u.get("cacheReadInputTokens") or 0
            acc["cost_usd"] = round(acc["cost_usd"] + (u.get("costUSD") or 0), 4)
    return {"sessions": sessions, "cost_usd": round(total, 4), "models": models} if sessions else None


def _results(work: Path) -> dict[str, Any]:
    try:
        data = json.loads((work / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    keep = lambda k: [x for x in data.get(k) or [] if isinstance(x, dict)]  # noqa: E731
    return {"suitable": data.get("suitable"), "findings": keep("findings"), "patterns_used": keep("patterns_used"),
            "battery_proposals": keep("battery_proposals")[:8], "lessons": keep("lessons")[:8]}


def summary(rec: dict[str, Any]) -> str:
    """The framework's own summary, shown above the model's report (CLI and web)."""
    o, u = rec.get("outcome") or {}, rec.get("usage") or {}
    mins = f"{rec['seconds'] / 60:.0f} min" if rec.get("seconds") else "?"
    lines = [f"# Run {rec['run_id']}", "",
             f"- repository: {rec['task']['project']} @ {rec['task']['revision'][:12]} ({rec['task'].get('split')})",
             f"- mode: whole repository, interactive Claude Code; model {rec['provider'].get('model') or 'default'}",
             f"- skill: {', '.join(s['name'] + ' ' + s['version'] for s in rec.get('skills', []))}; "
             f"battery {rec.get('battery')}; experience {rec.get('experience')}",
             f"- duration: {mins}; test runs: {o.get('test_runs', 0)}; "
             + (f"cost: ${u['cost_usd']}" if u else "cost: unknown (no Claude Code transcript found)"),
             f"- findings: {o.get('findings', 0)} "
             f"({', '.join(f'{k} {v}' for k, v in (o.get('decisions') or {}).items()) or 'no decisions'}); "
             f"new test files: {len(o.get('new_test_files') or [])}; files changed by accepted fixes: "
             f"{len(o.get('accepted_fix_files') or [])}"]
    if rec.get("mutation"):
        lines.append(f"- mutation checks: {len(rec['mutation'])}; mutants killed {o.get('mutants_killed', 0)}, "
                     f"survived {o.get('mutants_survived', 0)}")
    if o.get("suitable") is False:
        lines.append("- the model judged the repository unsuitable (see its report)")
    if rec.get("patterns_used"):
        lines.append("- battery patterns: " + ", ".join(f"{p.get('pattern')} {p.get('result')}" for p in rec["patterns_used"]))
    if rec.get("known_tasks"):
        lines.append("- known tasks at this revision (not shown to the model): "
                     + ", ".join(f"{t['id']} ({t['split']})" for t in rec["known_tasks"]))
    files = ["new-tests.diff", "accepted-fixes.diff", "decisions.md", "results.json", "battery.md", "experience.md"]
    lines += ["- files: " + ", ".join(f"`{f}`" for f in files), "", "---", ""]
    return "\n".join(lines)


def finish(out: Path, seconds: float | None = None) -> dict[str, Any]:
    rec = read_json(out / "run.json")
    sb = Sandbox(Path(rec["sandbox"]))
    work = sb.path / WORK
    changed = sb.changed_files()
    tests = [f for f in changed if f.startswith("tests/") or "/tests/" in f or Path(f).name.startswith("test_")]
    prod = [f for f in changed if f not in tests]
    (out / "new-tests.diff").write_text(sb.diff(exclude=prod) if tests else "", encoding="utf-8")
    (out / "accepted-fixes.diff").write_text(sb.diff(exclude=tests) if prod else "", encoding="utf-8")
    for name in ("decisions.md", "results.json"):
        if (work / name).exists():
            shutil.copyfile(work / name, out / name)
    remove_tree(sb.path.parent / "fix-copy")
    res = _results(work)
    decisions: dict[str, int] = {}
    for f in res.get("findings", []):
        d = str(f.get("decision") or "undecided")
        decisions[d] = decisions.get(d, 0) + 1
    log = out / "test-runs.log"
    mutation = []
    for mf in sorted(out.glob("mutation-*.json")):
        m = read_json(mf) or {}
        mutation.append({"file": m.get("file"), "tests": m.get("tests"), **(m.get("summary") or {})})
    rec.update(status="finished", finished=now_iso(), seconds=seconds, mutation=mutation,
               usage=session_usage(sb.path, rec.get("started", "")),
               findings=res.get("findings", []), patterns_used=res.get("patterns_used", []),
               battery_proposals=res.get("battery_proposals", []), lessons=res.get("lessons", []),
               outcome={"suitable": res.get("suitable"), "findings": len(res.get("findings", [])),
                        "decisions": decisions, "new_test_files": tests, "accepted_fix_files": prod,
                        "report": (work / "report.md").exists(),
                        "mutants_killed": sum(m.get("killed", 0) for m in mutation),
                        "mutants_survived": sum(m.get("survived", 0) for m in mutation),
                        "test_runs": len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0})
    if rec["task"].get("split") != "heldout":     # the pattern record is learning too
        rec["battery_record"] = battery.update_record(rec["run_id"], rec["patterns_used"])
    model_report = (work / "report.md").read_text(encoding="utf-8") if (work / "report.md").exists() else \
        "(the model wrote no report)\n"
    (out / "report.md").write_text(summary(rec) + model_report, encoding="utf-8")
    write_json(out / "run.json", rec)
    return rec
