"""Orchestration of one experiment run.

Phase 1 (agent):   prepare -> analyze -> select strategy -> generate test (validated on buggy)
                   -> repair (validated with the test) -> mutation-guided improvement
                   -> regression validation -> review
Phase 2 (oracle):  hidden evaluation against the historical fix (optional, after phase 1)
Phase 3:           records, report, shadow-repository commit
"""
from __future__ import annotations

import os
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from asr.agent.analysis import run_analysis
from asr.agent.context import AgentContext
from asr.agent.improve import improve_test
from asr.agent.repair import generate_repair
from asr.agent.review import review, run_regression
from asr.agent.strategy import candidate_strategies, choose_strategy
from asr.agent.testgen import generate_test
from asr.config import RunConfig, Task, load_task
from asr.events import EventLog
from asr.execution import PytestRunner, make_executor
from asr.llm.base import LLMProvider, Transcript, make_provider
from asr.paths import layout
from asr.records import find_run_dir, framework_revision, render_report, run_index_dir, summarize_evaluation
from asr.skills.registry import SkillRegistry
from asr.util import now_iso, run_id_now, write_json, write_text
from asr.workspace import ShadowRepo, create_sandbox, ensure_mirror


def run_experiment(task_ref: str | Path, config: RunConfig | None = None, run_id: str | None = None,
                   echo: Callable[[str], None] | None = print, provider: LLMProvider | None = None,
                   mirror_source: str | None = None) -> Path:
    config = config or RunConfig()
    task = load_task(task_ref)
    if task.status != "ready" and not config.allow_draft:
        raise TaskNotReady(f"task {task.id} has status '{task.status}'; approve it first "
                           f"(asr task review {task.id}) or run with --allow-draft")
    run_id = run_id or run_id_now(task.id)
    shadow = ShadowRepo(task.project).ensure(task.repo_url)
    out = shadow.experiment_dir(run_id)
    write_json(run_index_dir() / f"{run_id}.json", {"run_id": run_id, "dir": str(out), "pid": os.getpid()})
    log = EventLog(out / "events.jsonl", echo=echo)
    t0 = time.monotonic()
    record: dict[str, Any] = {
        "run_id": run_id, "status": "running", "started": now_iso(),
        "task": {**task.agent_view(), **task.metadata()},
        "framework": framework_revision(), "config": config.to_dict(), "stages": [], "agent": {},
        "outcome": {}, "artifacts": {},
    }
    write_json(out / "run.json", record)

    def stage(name: str, title: str):
        return _StageRecorder(log, record, name, title, out)

    evaluation = None
    ctx = None
    try:
        # ------------------------------------------------------------------ prepare
        with stage("prepare", "Prepare repository, sandbox and environment") as st:
            mirror = ensure_mirror(task.project, task.repo_url, source=mirror_source)
            if not mirror.has_commit(task.revision):
                raise RuntimeError(f"revision {task.revision} not in mirror {mirror.path}")
            sb_root = layout().project_dir(task.project) / "sandboxes" / run_id
            sandbox = create_sandbox(mirror, task.revision, sb_root / "work")
            baseline = sandbox.copy_to(sb_root / "baseline")
            executor = make_executor(task.environment)
            env_info = executor.prepare(log=lambda m: log.info(m, "prepare"))
            record["environment"] = env_info
            record["upstream"] = {"url": task.repo_url, "revision": task.revision, "mirror": str(mirror.path)}
            record["sandbox"] = str(sandbox.path)
            runner = PytestRunner(executor, out / "executions", log=lambda m: log.info(m))
            replay_dir = None
            if config.replay_from:
                src = find_run_dir(config.replay_from)
                if not src:
                    raise RuntimeError(f"replay source run {config.replay_from} not found")
                replay_dir = src / "llm"
            llm_provider = provider or make_provider(config.provider, config.model, replay_dir)
            record["provider"] = llm_provider.describe()
            transcript = Transcript(llm_provider, out / "llm", log=lambda m: log.info(m))
            skills = SkillRegistry(overrides=config.skill_overrides, disabled=config.disabled_skills)
            record["skills"] = skills.manifest()
            ctx = AgentContext(task=task, sandbox=sandbox, baseline=baseline, runner=runner, llm=transcript,
                               skills=skills, config=config, log=log, out=out)
            st["detail"] = f"sandbox {sandbox.path} (history-free snapshot of {task.revision[:12]})"
        agent = record["agent"]

        with stage("analyze", "Analyse repository and bug report"):
            analysis = run_analysis(ctx)
            agent["analysis"] = {"static": analysis["static"], "model": analysis["model"], "main_file": analysis["main_file"]}

        with stage("select", "Select skills and test strategy"):
            if "strategy" in config.disabled_stages and candidate_strategies(ctx, analysis["model"]):  # ablation: rule-based only
                cands = candidate_strategies(ctx, analysis["model"])
                strategy = {"candidates": cands, "choice": {"strategy": cands[0]["name"], "rationale": "ablation: rule-based top candidate"},
                            "template": cands[0]["template"]}
            else:
                strategy = choose_strategy(ctx, analysis["model"])
            agent["strategy"] = strategy

        with stage("generate_test", "Generate test and run it on the buggy snapshot") as st:
            test = generate_test(ctx, analysis, strategy)
            agent["test_generation"] = {k: v for k, v in test.items() if k not in ("buggy_runs",)}
            record["outcome"]["test_reproduces_bug"] = test["accepted"]
            if not test["accepted"]:
                st["status"] = "failed"
                raise _StopAgent("no generated test reproduced the bug")

        with stage("repair", "Generate repair and validate it with the test") as st:
            repair = generate_repair(ctx, analysis, test)
            agent["repair"] = repair
            record["outcome"]["repair_validated"] = repair["accepted"]
            if not repair["accepted"]:
                st["status"] = "failed"
                raise _StopAgent("no repair made the generated test pass")

        improvement = None
        with stage("improve", "Mutation testing and test improvement loop") as st:
            if "improve" in config.disabled_stages:
                st["status"] = "skipped"
            else:
                improvement = improve_test(ctx, analysis, test, repair)
                agent["improvement"] = {k: v for k, v in improvement.items() if k != "final_test"}
                s = improvement["final_summary"]
                record["outcome"].update(mutation_score=s["score"], mutation_counts={k: s[k] for k in ("killed", "survived", "invalid", "claimed_equivalent")},
                                         improvements_accepted=improvement["final_version"])

        with stage("regression", "Regression validation against the baseline"):
            regression = run_regression(ctx, repair["changed_files"])
            agent["regression"] = regression
            record["outcome"]["regression_status"] = regression["status"]

        with stage("review", "Review the repair"):
            final_test = improvement["final_test"] if improvement else test["test"]
            buggy_summary = test["attempts"][-1]["runs"][0]["status"]
            agent["review"] = review(ctx, repair, improvement, regression, f"{buggy_summary} (stable over {ctx.config.stability_reruns} runs)", "pass (stable)")
        record["status"] = "agent-completed"
    except _StopAgent as exc:
        record["status"] = "agent-incomplete"
        record["stop_reason"] = str(exc)
        log.warn(f"agent stopped: {exc}")
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-3000:]}"
        log.emit("error", f"run failed: {type(exc).__name__}: {exc}")

    # ---------------------------------------------------------------------- exploratory outcome
    if task.mode == "exploratory" and record["status"] != "error":
        o = record["outcome"]
        patch = out / "patches" / "repair.diff"
        o["exploratory"] = {
            "verdict": "confirmed" if o.get("test_reproduces_bug") else "unconfirmed",
            "repaired": bool(o.get("repair_validated")),
            "repair_patch": "patches/repair.diff" if o.get("repair_validated") and patch.exists() else None,
            "note": ("the agent's test fails stably at the scanned revision; the suspected problem is reproduced "
                     "(a human should still judge whether the test exercises a real defect)"
                     if o.get("test_reproduces_bug") else
                     "no stable failing test was produced; the finding is neither confirmed nor refuted"),
        }
        log.info(f"exploratory outcome: {o['exploratory']['verdict']}"
                 + (" (repair kept as a patch)" if o["exploratory"]["repair_patch"] else ""))

    # ---------------------------------------------------------------------- hidden evaluation
    if ctx is not None and config.evaluate and record["status"] != "error":
        try:
            with stage("evaluate", "Hidden evaluation against the historical fix") as st:
                from asr.evaluation.evaluator import evaluate
                from asr.evaluation.oracle import load_oracle
                oracle = None if task.mode == "exploratory" else load_oracle(task.id)
                if oracle is None:
                    st["status"] = "skipped"
                    st["detail"] = ("exploratory task: there is no oracle" if task.mode == "exploratory"
                                    else "no oracle for this task")
                else:
                    test_file = ctx.sandbox.file(task.tests.generated_test_path)
                    final_test = test_file.read_text(encoding="utf-8") if test_file.exists() else None
                    evaluation = evaluate(task, oracle, mirror, executor, out / "evaluation", final_test,
                                          ctx.sandbox if record["outcome"].get("repair_validated") else None,
                                          reruns=config.stability_reruns, log=lambda m: log.info(m, "evaluate"))
                    evaluation["summary"] = summarize_evaluation(evaluation)
                    write_json(out / "evaluation.json", evaluation)
                    log.info(f"evaluation: {evaluation['summary']}", "evaluate")
        except Exception as exc:  # noqa: BLE001
            record["evaluation_error"] = f"{type(exc).__name__}: {exc}"
            log.emit("error", f"evaluation failed: {exc}")

    # ---------------------------------------------------------------------- records
    if ctx is not None:
        record["llm"] = ctx.llm.totals()
        record["llm"]["calls_detail"] = ctx.llm.calls
        record["skill_selection"] = ctx.selections
        record["executions"] = ctx.runner.history
        tf = ctx.sandbox.file(task.tests.generated_test_path)
        if tf.exists():
            write_text(out / "tests" / "final_test.py", tf.read_text(encoding="utf-8"))
    record["finished"] = now_iso()
    record["seconds"] = round(time.monotonic() - t0, 1)
    record["artifacts"] = sorted(str(p.relative_to(out)).replace("\\", "/") for p in out.rglob("*")
                                 if p.is_file() and "executions" not in p.parts)
    write_json(out / "run.json", record)
    write_text(out / "report.md", render_report(record, evaluation))
    log.emit("done", f"run {record['status']} in {record['seconds']}s", None, status=record["status"])
    if config.commit_shadow:
        try:
            sha = shadow.commit_experiment(run_id, f"Experiment {run_id}: {task.id} ({record['status']})")
            log.info(f"shadow repository commit {sha[:10] if sha else '(nothing to commit)'}")
        except Exception as exc:  # noqa: BLE001
            log.warn(f"shadow commit failed: {exc}")
    return out


class _StopAgent(Exception):
    pass


class TaskNotReady(Exception):
    """The task is a draft (or was rejected) and the run was not explicitly allowed."""


class _StageRecorder:
    def __init__(self, log: EventLog, record: dict, name: str, title: str, out: Path):
        self.log, self.record, self.name, self.title, self.out = log, record, name, title, out
        self._cm = None

    def __enter__(self):
        self._cm = self.log.stage(self.name, self.title)
        self.info = self._cm.__enter__()
        return self.info

    def __exit__(self, et, ev, tb):
        try:
            self._cm.__exit__(et, ev, tb)
        finally:
            if et is not None and not issubclass(et, _StopAgent):
                self.info["status"] = "error"
            self.record["stages"].append({k: self.info.get(k) for k in ("name", "title", "status", "seconds", "detail", "error")})
            write_json(self.out / "run.json", self.record)
        return False
