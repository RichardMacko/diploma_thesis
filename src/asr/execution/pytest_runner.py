"""Run pytest through an executor and turn JUnit XML into classified per-test outcomes."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from asr.execution.base import Executor
from asr.util import tail, write_json, write_text

# Failure kinds
ASSERTION = "assertion"      # the test's own check failed (AssertionError, DID NOT RAISE, pytest.fail)
TIMEOUT = "timeout"          # hang (pytest-timeout or executor timeout)
TEST_ERROR = "test-error"    # the test itself is broken (NameError, ImportError, missing fixture, ...)
EXCEPTION = "exception"      # some other exception escaped from the code under test

_TEST_BUG_TYPES = ("NameError", "ImportError", "ModuleNotFoundError", "SyntaxError",
                   "IndentationError", "TypeError", "fixture '")


@dataclass
class TestOutcome:
    nodeid: str
    outcome: str                 # passed | failed | error | skipped
    kind: str | None = None      # failure kind (see constants above)
    message: str = ""
    seconds: float = 0.0
    # extracted from the FULL failure text (``message`` keeps only its tail): every exception type
    # named in the traceback (leaves of exception groups included) and every frame as "path:line"
    exception_types: list[str] = field(default_factory=list)
    frames: list[str] = field(default_factory=list)


@dataclass
class PytestRun:
    label: str
    status: str                  # pass | fail | collection-error | no-tests | timeout | error
    returncode: int
    outcomes: list[TestOutcome] = field(default_factory=list)
    seconds: float = 0.0
    output_tail: str = ""
    log_dir: str = ""
    selection: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        c: dict[str, int] = {}
        for o in self.outcomes:
            c[o.outcome] = c.get(o.outcome, 0) + 1
        return c

    @property
    def failing(self) -> list[TestOutcome]:
        return [o for o in self.outcomes if o.outcome in ("failed", "error")]

    def outcome_map(self) -> dict[str, str]:
        return {o.nodeid: o.outcome for o in self.outcomes}

    def failure_kinds(self) -> set[str]:
        return {o.kind for o in self.failing if o.kind}

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["counts"] = self.counts
        return d

    def brief(self) -> str:
        c = self.counts
        parts = [f"{v} {k}" for k, v in sorted(c.items())]
        return f"{self.status} ({', '.join(parts) or 'no tests'}) in {self.seconds:.1f}s"


HANG_MARK = re.compile(r"^\+{5,} Timeout \+{5,}$", re.M)     # pytest-timeout (thread method) stack dump


def baseline_seconds(history: list[dict[str, Any]], selection: list[str]) -> float | None:
    """Duration of the slowest passing run of exactly this selection so far (for mutant run limits)."""
    times = [h["seconds"] for h in history if h.get("selection") == list(selection) and h.get("status") == "pass"]
    return max(times) if times else None


def classify_message(message: str, text: str = "") -> str:
    m = (message or "") + "\n" + (text or "")[-2000:]
    if "Timeout" in m and ("pytest-timeout" in m or "Timeout >" in m or "+++++ Timeout" in m):
        return TIMEOUT
    first = (message or "").strip()
    if first.startswith(("AssertionError", "assert ", "Failed: DID NOT RAISE", "Failed:")) or \
            "AssertionError" in first or first.startswith("DID NOT RAISE"):
        return ASSERTION
    if "fixture '" in m and "not found" in m:
        return TEST_ERROR
    exc = re.match(r"([A-Za-z_][\w.]*(?:Error|Exception|Exit|Group))\b", first)
    if exc and exc.group(1).split(".")[-1] in _TEST_BUG_TYPES:
        return TEST_ERROR
    return EXCEPTION


_PY_FRAME = re.compile(r'File "([^"]+)", line (\d+)')
_PYTEST_FRAME = re.compile(r"^\s*([\w./\\-]+\.py):(\d+):", re.M)
_EXC_LINE = re.compile(r"^(?:[\s|+>-]|E\s)*([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Cancelled|Warning|Group))"
                       r"(?:\(\))?(?::|\s*\[|\s*$)", re.M)
EXCEPTION_GROUPS = ("ExceptionGroup", "BaseExceptionGroup")


def _work_relative(path: str) -> str:
    p = path.replace("\\", "/")
    return p.split("/work/", 1)[1] if "/work/" in p else p


def failure_details(text: str) -> tuple[list[str], list[str]]:
    """(exception types, frames) named in a failure text, in order of appearance, without duplicates."""
    types = list(dict.fromkeys(m.group(1).split(".")[-1] for m in _EXC_LINE.finditer(text or "")))
    # both traceback styles, in order of appearance (validity checks look at the LAST frame of a file)
    found = sorted([*_PY_FRAME.finditer(text or ""), *_PYTEST_FRAME.finditer(text or "")], key=lambda m: m.start())
    frames = [f"{_work_relative(m.group(1))}:{m.group(2)}" for m in found]
    if len(frames) > 60:
        frames = frames[:30] + frames[-30:]
    return types, frames


def parse_junit(path: Path) -> tuple[list[TestOutcome], bool]:
    """Returns (outcomes, collection_error)."""
    if not path.exists():
        return [], False
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return [], False
    outcomes: list[TestOutcome] = []
    collection_error = False
    for case in root.iter("testcase"):
        cls, name = case.get("classname", ""), case.get("name", "")
        file_attr = case.get("file")
        nodeid = _nodeid(cls, name, file_attr)
        secs = float(case.get("time", "0") or 0)
        outcome, kind, msg, types, frames = "passed", None, "", [], []
        for child in case:
            tag = child.tag
            if tag in ("failure", "error"):
                msg = (child.get("message") or "").strip()
                text = child.text or ""
                if tag == "error" and ("collection failure" in msg or not cls):
                    collection_error = True
                outcome = "failed" if tag == "failure" else "error"
                kind = classify_message(msg, text)
                types, frames = failure_details(msg + "\n" + text)
                msg = (msg + "\n" + tail(text, 25)).strip()
                break
            if tag == "skipped":
                outcome, msg = "skipped", (child.get("message") or "").strip()
        outcomes.append(TestOutcome(nodeid, outcome, kind, msg[:4000], secs, types, frames))
    return outcomes, collection_error


def _nodeid(classname: str, name: str, file_attr: str | None) -> str:
    if not classname:
        return name
    parts = classname.split(".")
    # tests.test_x.TestCls -> tests/test_x.py::TestCls ; heuristics: module = longest prefix
    # whose last element starts with "test" or file attr if present.
    if file_attr:
        mod = file_attr.replace("\\", "/")
        modparts = mod[:-3].split("/") if mod.endswith(".py") else mod.split("/")
        rest = parts[len(modparts):]
        return "::".join([mod, *rest, name])
    for i in range(len(parts), 0, -1):
        if parts[i - 1].startswith("test") or parts[i - 1].endswith("_test"):
            return "::".join(["/".join(parts[:i]) + ".py", *parts[i:], name])
    return "::".join([classname, name])


class PytestRunner:
    def __init__(self, executor: Executor, log_root: Path, log=None):
        self.executor = executor
        self.log_root = log_root
        self.log = log
        self._n = 0
        self.history: list[dict[str, Any]] = []

    def run(self, workdir: Path, selection: list[str], label: str,
            extra_args: list[str] | None = None, timeout: float | None = None) -> PytestRun:
        self._n += 1
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", label)[:60]
        out_dir = self.log_root / f"{self._n:03d}-{safe}"
        env = self.executor.env
        argv = ["python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header", "-rfE",
                f"--junitxml={self.executor.out_path(out_dir)}/junit.xml", *env.pytest_args]
        if any(p.lower().startswith("pytest-timeout") for p in env.pip):
            # "thread": the signal method cannot interrupt a test whose event loop is blocked in select()
            # (asyncio, a deadlocked task): the run then hangs until the executor timeout. The thread
            # method dumps every stack and ends the process after per_test_timeout seconds.
            argv += ["--timeout", str(env.per_test_timeout), "--timeout-method=thread"]
        argv += list(extra_args or []) + list(selection)
        limit = min(env.timeout_seconds, timeout) if timeout else env.timeout_seconds
        res = self.executor.run(workdir, argv, out_dir, timeout=limit)
        outcomes, coll_err = parse_junit(out_dir / "junit.xml")
        text = res.stdout + ("\n" + res.stderr if res.stderr.strip() else "")
        if res.timed_out or HANG_MARK.search(text):
            status = "timeout"
        elif coll_err or res.returncode in (2, 3, 4) and not [o for o in outcomes if o.outcome != "error"]:
            status = "collection-error"
        elif res.returncode == 5 or (res.returncode == 0 and not outcomes):
            status = "no-tests"
        elif res.returncode == 0:
            status = "pass"
        elif res.returncode == 1:
            status = "fail"
        else:
            status = "error"
        run = PytestRun(label=label, status=status, returncode=res.returncode, outcomes=outcomes,
                        seconds=res.seconds, output_tail=tail(text, 60), log_dir=str(out_dir),
                        selection=list(selection))
        write_text(out_dir / "output.txt", text)
        write_json(out_dir / "result.json", {**run.to_dict(), "argv": argv,
                                             "executor": self.executor.name})
        self.history.append({"label": label, "status": status, "counts": run.counts,
                             "seconds": res.seconds, "log_dir": out_dir.name, "selection": list(selection)})
        if self.log:
            self.log(f"pytest [{label}] -> {run.brief()}")
        return run

    def run_repeated(self, workdir: Path, selection: list[str], label: str, n: int) -> list[PytestRun]:
        return [self.run(workdir, selection, f"{label}#{i + 1}") for i in range(n)]


def stability(runs: list[PytestRun]) -> dict[str, Any]:
    """Compare per-test outcomes across repeated runs."""
    maps = [r.outcome_map() for r in runs]
    ids = sorted(set().union(*maps)) if maps else []
    flaky = [t for t in ids if len({m.get(t) for m in maps}) > 1]
    statuses = [r.status for r in runs]
    return {"runs": len(runs), "statuses": statuses, "flaky_tests": flaky,
            "stable": not flaky and len(set(statuses)) <= 1}
