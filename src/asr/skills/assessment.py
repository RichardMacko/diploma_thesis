"""Curator side: assess a proposed skill version against the current one before a human decides.

    proposal (SKILL.md.new) --plan--> paired runs: baseline (current version) vs candidate
        (``proposal:<id>``), same tasks, same configuration, same experience snapshot, interleaved
        --run--> ordinary experiments (tagged with the assessment and arm)
        --summarise--> metrics per arm and task, verdict + reasons (a recommendation)
        --decide (human)--> accepted | rejected --apply (human)--> new skill version

Protocol (see docs/skill-evaluation.md):

* **Development tasks only** decide. Held-out tasks can be run once a decision exists
  (``purpose="heldout-confirmation"``); those results are reported but never used for a decision,
  and lessons are never extracted from them.
* **Identical conditions**: both arms share provider, model, run configuration, experience mode
  (default ``off``, so lessons do not confound the skill effect), task revision and framework
  commit; the only difference is the skill version. Runs are interleaved (A/B, B/A, ...) so drift
  in the model service or the machine affects both arms alike. Differing conditions make the verdict
  ``invalid-conditions``.
* **Metrics** go beyond "repair succeeded": bug reproduction, test validity (hidden evaluation),
  invalid tests (fails on the fix), repair validated / correct (hidden tests), mutation score of the
  agent test against the upstream fix, regression-clean repairs, time, cost, model calls.
* **Verdict** (conservative): ``insufficient-evidence`` (too few runs), ``regression`` (any guarded
  metric worse beyond tolerance, overall or on one task, or cost/time beyond the allowed ratio),
  ``improved`` (no regression and at least one primary metric better by the minimum effect),
  otherwise ``no-improvement``. Only ``improved`` can be accepted without an explicit, recorded
  override.
"""
from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any, Callable

from asr.config import RunConfig, list_tasks
from asr.paths import layout
from asr.records import find_run_dir, framework_revision, list_runs
from asr.skills.evolution import load_proposal_meta, proposals_dir, set_proposal_status
from asr.skills.registry import SkillRegistry
from asr.util import now_iso, read_json, write_json, write_text

DEFAULT_CRITERIA = {
    "min_runs_per_task_arm": 2,      # completed (non-error) runs per task and arm
    "min_rate_improvement": 0.25,    # e.g. 1 of 4 runs
    "min_score_improvement": 0.1,    # mutation score
    "max_rate_drop": 0.0,            # guarded rates may not drop at all (overall)
    "max_task_rate_drop": 0.5,       # nor by half or more on a single task
    "max_cost_ratio": 1.5,           # candidate mean cost / baseline mean cost
    "max_time_ratio": 1.5,
}
# metric -> (direction, kind). direction +1: higher is better. Primary metrics can establish an
# improvement; all of them are guarded against regressions.
METRICS = {
    "reproduced": (+1, "rate"), "test_valid": (+1, "rate"), "test_invalid": (-1, "rate"),
    "repair_validated": (+1, "rate"), "repair_correct": (+1, "rate"), "regression_clean": (+1, "rate"),
    "mutation_score": (+1, "score"),
}
PRIMARY = ("test_valid", "repair_correct", "mutation_score", "test_invalid", "reproduced")
SHARED_CONFIG = ("provider", "model", "max_testgen_attempts", "max_repair_attempts", "max_test_revisions",
                 "max_improvement_iterations", "stability_reruns", "disabled_stages", "disabled_skills", "experience")


# -- metrics ---------------------------------------------------------------------------------------------------

def run_metrics(run: dict[str, Any], ev: dict[str, Any] | None) -> dict[str, Any]:
    """Everything an assessment compares, for one run (None = not measurable in this run)."""
    o = run.get("outcome") or {}
    ev = ev or {}
    oracle_ok = (ev.get("hidden_tests_on_buggy") or {}).get("oracle_valid") is not False and bool(ev)
    s = ev.get("summary") or {}
    verdict = s.get("agent_test_verdict") or (ev.get("agent_test") or {}).get("verdict")
    repaired = bool(o.get("repair_validated"))
    hidden = s.get("hidden_tests_pass_on_agent_repair")
    return {
        "status": run.get("status"),
        "error": run.get("status") == "error",
        "reproduced": bool(o.get("test_reproduces_bug")),
        "test_valid": (verdict == "detects-bug") if oracle_ok and verdict else None,
        "test_invalid": (verdict == "fails-on-fixed") if oracle_ok and verdict else None,
        "repair_validated": repaired,
        "repair_correct": (hidden is True) if oracle_ok else None,
        "mutation_score": s.get("agent_test_mutation_score") if oracle_ok else None,
        "regression_clean": (o.get("regression_status") == "clean") if repaired else None,
        "seconds": run.get("seconds"),
        "cost_usd": (run.get("llm") or {}).get("cost_usd"),
        "llm_calls": (run.get("llm") or {}).get("calls"),
        "primary_cause": (run.get("diagnosis") or {}).get("primary"),
    }


def _mean(values: list[Any]) -> float | None:
    vals = [float(v) for v in values if v is not None]
    return round(statistics.fmean(vals), 3) if vals else None


def aggregate(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [m for m in metrics if not m["error"]]
    agg = {"runs": len(ok), "errors": len(metrics) - len(ok)}
    for name in METRICS:
        agg[name] = _mean([m[name] for m in ok])
    for name in ("seconds", "cost_usd", "llm_calls"):
        agg[name] = _mean([m[name] for m in ok])
    return agg


# -- planning ----------------------------------------------------------------------------------------------------

def _assessments_dir(pid: str) -> Path:
    return proposals_dir() / pid / "assessments"


def find_assessment(aid: str) -> Path:
    for d in proposals_dir().glob(f"*/assessments/{aid}"):
        return d
    raise FileNotFoundError(f"assessment {aid} not found")


def _has_oracle(task_id: str) -> bool:
    return (layout().oracle / task_id / "oracle.toml").exists()


def eligible_tasks(split: str) -> list[Any]:
    return [t for t in list_tasks() if t.split == split and t.status == "ready" and t.mode != "exploratory"
            and _has_oracle(t.id)]


def plan_assessment(pid: str, tasks: list[str] | None = None, repeats: int = 2, config: dict[str, Any] | None = None,
                    purpose: str = "decision", criteria: dict[str, Any] | None = None) -> Path:
    """Write the plan of an assessment (no execution, no cost)."""
    meta = load_proposal_meta(pid)
    status = meta.get("status")
    if purpose == "decision":
        if status not in ("proposed", "assessed"):
            raise ValueError(f"proposal {pid} is '{status}'; decision assessments are for undecided proposals")
        split = "development"
    elif purpose == "heldout-confirmation":
        if status not in ("accepted", "applied"):
            raise ValueError("held-out confirmation only after a decision on development tasks; held-out "
                             "results must not influence the decision")
        split = "heldout"
    else:
        raise ValueError(f"unknown purpose {purpose}")
    by_id = {t.id: t for t in list_tasks()}
    if tasks:
        chosen = []
        for tid in tasks:
            t = by_id.get(tid)
            if t is None:
                raise ValueError(f"unknown task {tid}")
            if t.split != split:
                raise ValueError(f"task {tid} is in the '{t.split}' split; a {purpose} assessment uses only "
                                 f"'{split}' tasks")
            if t.mode == "exploratory" or not _has_oracle(t.id):
                raise ValueError(f"task {tid} has no oracle; it cannot measure test validity or repair correctness")
            chosen.append(t)
    else:
        chosen = eligible_tasks(split)
    if not chosen:
        raise ValueError(f"no ready {split} task with an oracle to assess on")
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    skill = meta["skill"]
    current = SkillRegistry().skills.get(skill)
    if purpose == "decision" and (current is None or current.version != meta["from_version"]):
        raise ValueError(f"skill {skill} is at {current and current.version}, the proposal was made against "
                         f"{meta['from_version']}; re-propose against the current version")
    cfg = {"provider": "claude-code", "model": "sonnet", "experience": "off", **(config or {})}
    cfg = {k: v for k, v in cfg.items() if k in RunConfig.__dataclass_fields__}
    cfg.update(evaluate=True, commit_shadow=True, replay_from=None, allow_draft=False)
    if cfg.get("experience") in ("latest", "on", "current"):
        # pin the experience version now, so a review during the assessment cannot change one arm's input
        from asr.agent.experience import freeze, resolve_snapshot
        snap = resolve_snapshot("latest")
        if snap is not None:
            freeze(snap)
        cfg["experience"] = snap["id"] if snap else "off"
    d = _assessments_dir(pid)
    aid = f"A-{now_iso()[:10]}-{pid.rsplit('-', 1)[-1]}-{len(list(d.glob('A-*'))) + 1 if d.exists() else 1}"
    arms = {"baseline": {skill: meta["from_version"]}, "candidate": {skill: f"proposal:{pid}"}}
    schedule = []
    for rep in range(1, repeats + 1):
        for i, t in enumerate(chosen):
            order = ["baseline", "candidate"] if (rep + i) % 2 else ["candidate", "baseline"]
            for arm in order:
                schedule.append({"run_id": f"{aid}-{t.id}-{arm}-r{rep}", "task": t.id, "arm": arm, "rep": rep})
    fw = framework_revision()
    plan = {"id": aid, "proposal": pid, "skill": skill, "from_version": meta["from_version"],
            "to_version": meta["to_version"], "purpose": purpose, "split": split, "created": now_iso(),
            "tasks": [{"id": t.id, "project": t.project, "revision": t.revision} for t in chosen],
            "repeats": repeats, "config": cfg, "arms": arms, "schedule": schedule,
            "criteria": {**DEFAULT_CRITERIA, **(criteria or {})},
            "conditions": {"framework": fw, "warnings": (["the framework has uncommitted changes: commit them "
                                                           "first so both arms provably ran the same code"]
                                                          if fw.get("uncommitted_changes") else [])},
            "estimated_cost_usd": estimate_cost([t.id for t in chosen], len(schedule))}
    write_json(d / aid / "plan.json", plan)
    return d / aid


def estimate_cost(task_ids: list[str], n_runs: int) -> float | None:
    """Mean model cost of earlier runs on these tasks x number of runs (None without history)."""
    costs = []
    for r in list_runs():
        run = read_json(Path(r["dir"]) / "run.json") or {}
        if r.get("task") in task_ids and (run.get("llm") or {}).get("cost_usd"):
            costs.append(run["llm"]["cost_usd"])
    return round(statistics.fmean(costs) * n_runs, 2) if costs else None


# -- execution ---------------------------------------------------------------------------------------------------

def execute_assessment(aid: str, provider_factory: Callable[[], Any] | None = None,
                       echo: Callable[[str], None] | None = print) -> list[str]:
    """Run every scheduled experiment that has not completed yet (resumable). Costs money with a
    real provider - the CLI requires an explicit confirmation."""
    from asr.pipeline import run_experiment
    d = find_assessment(aid)
    plan = read_json(d / "plan.json")
    done = []
    for entry in plan["schedule"]:
        rd = find_run_dir(entry["run_id"])
        if rd and (read_json(rd / "run.json") or {}).get("status") not in (None, "running"):
            done.append(entry["run_id"])
            continue
        cfg = RunConfig(**{**plan["config"], "skill_overrides": dict(plan["arms"][entry["arm"]]),
                           "assessment": aid, "arm": entry["arm"]})
        if echo:
            echo(f"[{aid}] {entry['run_id']}")
        run_experiment(entry["task"], cfg, run_id=entry["run_id"], echo=None,
                       provider=provider_factory() if provider_factory else None)
        done.append(entry["run_id"])
    return done


# -- summary and verdict -------------------------------------------------------------------------------------------

def _conditions(plan: dict[str, Any], runs: dict[str, dict[str, Any]]) -> list[str]:
    """Differences between runs other than the skill version under test."""
    problems = []
    ref = None
    for rid, run in runs.items():
        cfg = run.get("config") or {}
        key = {k: cfg.get(k) for k in SHARED_CONFIG}
        key["framework"] = (run.get("framework") or {}).get("git_commit")
        key["experience_snapshot"] = (run.get("experience") or {}).get("snapshot")
        task = next((t for t in plan["tasks"] if t["id"] == (run.get("task") or {}).get("id")), None)
        if task and (run.get("task") or {}).get("revision") != task["revision"]:
            problems.append(f"{rid}: task revision differs from the plan")
        if ref is None:
            ref = (rid, key)
            continue
        for k, v in key.items():
            if v != ref[1].get(k):
                problems.append(f"{rid}: {k}={v!r} differs from {ref[0]} ({ref[1].get(k)!r})")
        skills = {s["name"]: s["version"] for s in run.get("skills", [])}
        want = plan["to_version"] if cfg.get("arm") == "candidate" else plan["from_version"]
        if skills.get(plan["skill"]) != want:
            problems.append(f"{rid}: ran {plan['skill']}@{skills.get(plan['skill'])}, expected {want}")
    return problems[:20]


def verdict(base: dict[str, Any], cand: dict[str, Any], per_task: dict[str, dict[str, Any]],
            criteria: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    """(verdict, regressions, improvements) from aggregated metrics."""
    regressions, improvements = [], []
    for name, (direction, kind) in METRICS.items():
        b, c = base.get(name), cand.get(name)
        if b is None or c is None:
            continue
        delta = (c - b) * direction
        need = criteria["min_score_improvement"] if kind == "score" else criteria["min_rate_improvement"]
        if delta < -criteria["max_rate_drop"] - 1e-9:
            regressions.append(f"{name}: {b} -> {c}")
        elif name in PRIMARY and delta >= need - 1e-9:
            improvements.append(f"{name}: {b} -> {c}")
    for tid, arms in per_task.items():
        for name in ("test_valid", "repair_correct", "reproduced"):
            b, c = arms["baseline"].get(name), arms["candidate"].get(name)
            if b is not None and c is not None and b - c >= criteria["max_task_rate_drop"] - 1e-9:
                regressions.append(f"{tid}: {name} {b} -> {c}")
    for name, limit in (("cost_usd", criteria["max_cost_ratio"]), ("seconds", criteria["max_time_ratio"])):
        b, c = base.get(name), cand.get(name)
        if b and c and c / b > limit:
            regressions.append(f"{name}: {b} -> {c} (x{c / b:.2f} > x{limit})")
    if regressions:
        return "regression", regressions, improvements
    return ("improved" if improvements else "no-improvement"), regressions, improvements


def summarize_assessment(aid: str) -> dict[str, Any]:
    d = find_assessment(aid)
    plan = read_json(d / "plan.json")
    crit = plan["criteria"]
    runs, metrics = {}, {"baseline": [], "candidate": []}
    per_task_metrics: dict[str, dict[str, list]] = {t["id"]: {"baseline": [], "candidate": []} for t in plan["tasks"]}
    missing = []
    for e in plan["schedule"]:
        rd = find_run_dir(e["run_id"])
        run = read_json(rd / "run.json") if rd else None
        if not run or run.get("status") in (None, "running"):
            missing.append(e["run_id"])
            continue
        runs[e["run_id"]] = run
        m = {**run_metrics(run, read_json(rd / "evaluation.json")), "run": e["run_id"]}
        metrics[e["arm"]].append(m)
        per_task_metrics[e["task"]][e["arm"]].append(m)
    base, cand = aggregate(metrics["baseline"]), aggregate(metrics["candidate"])
    per_task = {tid: {arm: aggregate(ms) for arm, ms in arms.items()} for tid, arms in per_task_metrics.items()}
    conditions = _conditions(plan, runs)
    thin = [f"{tid}/{arm}: {a['runs']} completed run(s)" for tid, arms in per_task.items() for arm, a in arms.items()
            if a["runs"] < crit["min_runs_per_task_arm"]]
    if conditions:
        result, regressions, improvements = "invalid-conditions", [], []
    elif thin:
        result, regressions, improvements = "insufficient-evidence", [], []
    else:
        result, regressions, improvements = verdict(base, cand, per_task, crit)
    summary = {"id": aid, "proposal": plan["proposal"], "skill": plan["skill"], "from_version": plan["from_version"],
               "to_version": plan["to_version"], "purpose": plan["purpose"], "split": plan["split"],
               "used_for_decision": plan["purpose"] == "decision", "created": now_iso(),
               "verdict": result, "regressions": regressions, "improvements": improvements,
               "insufficient": thin, "condition_problems": conditions, "missing_runs": missing,
               "baseline": base, "candidate": cand, "per_task": per_task,
               "runs": {arm: [m for m in ms] for arm, ms in metrics.items()}, "criteria": crit,
               "warnings": plan["conditions"].get("warnings", [])}
    write_json(d / "summary.json", summary)
    write_text(d / "report.md", render_assessment(summary))
    if plan["purpose"] == "decision" and load_proposal_meta(plan["proposal"]).get("status") == "proposed":
        set_proposal_status(plan["proposal"], "assessed")
    return summary


def render_assessment(s: dict[str, Any]) -> str:
    L = [f"# Skill assessment {s['id']}", "",
         f"- **Skill:** `{s['skill']}` {s['from_version']} (baseline) vs {s['to_version']} (candidate, proposal "
         f"`{s['proposal']}`)",
         f"- **Purpose:** {s['purpose']} on {s['split']} tasks"
         + ("" if s["used_for_decision"] else " - reported only, never used for the decision"),
         f"- **Verdict (recommendation):** **{s['verdict']}**", ""]
    for title, items in (("Regressions", s["regressions"]), ("Improvements", s["improvements"]),
                         ("Insufficient evidence", s["insufficient"]), ("Condition problems", s["condition_problems"]),
                         ("Missing runs", s["missing_runs"]), ("Warnings", s["warnings"])):
        if items:
            L += [f"### {title}", ""] + [f"- {x}" for x in items] + [""]
    L += ["| Metric | Baseline | Candidate |", "|---|---|---|"]
    for name in ("runs", "errors", *METRICS, "seconds", "cost_usd", "llm_calls"):
        L.append(f"| {name} | {s['baseline'].get(name)} | {s['candidate'].get(name)} |")
    L += ["", "| Task | Arm | Runs | Reproduced | Test valid | Repair correct | Mutation score |", "|---|---|---|---|---|---|---|"]
    for tid, arms in s["per_task"].items():
        for arm, a in arms.items():
            L.append(f"| {tid} | {arm} | {a['runs']} | {a['reproduced']} | {a['test_valid']} | {a['repair_correct']} | "
                     f"{a['mutation_score']} |")
    L += ["", "Criteria: " + ", ".join(f"{k}={v}" for k, v in s["criteria"].items()), "",
          "The verdict is a recommendation. A human records the decision with `asr skills decide`; only an accepted "
          "proposal can be applied (`asr skills apply`).", ""]
    return "\n".join(L)


# -- decision ------------------------------------------------------------------------------------------------------

def latest_decision_assessment(pid: str) -> dict[str, Any] | None:
    best = None
    for p in sorted(_assessments_dir(pid).glob("*/summary.json")) if _assessments_dir(pid).exists() else []:
        s = read_json(p)
        if s and s.get("used_for_decision") and (best is None or s["created"] > best["created"]):
            best = s
    return best


def decide(pid: str, decision: str, note: str, override: bool = False) -> dict[str, Any]:
    """Record a human decision on a proposal. Accepting needs an ``improved`` assessment on
    development tasks, or an explicit override with a reason (recorded)."""
    if decision not in ("accept", "reject"):
        raise ValueError("decision must be 'accept' or 'reject'")
    meta = load_proposal_meta(pid)
    if meta.get("status") in ("applied", "rejected"):
        raise ValueError(f"proposal {pid} is already {meta['status']}")
    s = latest_decision_assessment(pid)
    if decision == "accept" and (s is None or s["verdict"] != "improved"):
        if not override or not note.strip():
            raise ValueError(f"the latest assessment verdict is {s and s['verdict'] or 'missing'}; accepting needs an "
                             "'improved' verdict on development tasks, or --override with a written reason")
    record = {"proposal": pid, "decision": decision, "note": note, "override": bool(override and decision == "accept"
                                                                                  and (s is None or s["verdict"] != "improved")),
              "assessment": s and s["id"], "verdict": s and s["verdict"], "decided": now_iso()}
    d = proposals_dir() / pid
    history = (read_json(d / "decision.json") or {}).get("history", [])
    write_json(d / "decision.json", {**record, "history": history + [record]})
    set_proposal_status(pid, "accepted" if decision == "accept" else "rejected")
    return record
