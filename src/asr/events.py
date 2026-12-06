"""Append-only event stream of one run (``events.jsonl``), consumed by the CLI and the web UI."""
from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from asr.util import now_iso, redact


class EventLog:
    def __init__(self, path: Path, echo: Callable[[str], None] | None = None):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq = 0
        if self.path.exists():
            self._seq = sum(1 for _ in self.path.open(encoding="utf-8"))
        self.echo = echo

    def emit(self, kind: str, message: str, stage: str | None = None, **data: Any) -> None:
        with self._lock:
            self._seq += 1
            ev = {"seq": self._seq, "ts": now_iso(), "kind": kind, "stage": stage,
                  "message": redact(message), "data": data}
            with self.path.open("a", encoding="utf-8") as f:
                f.write(redact(json.dumps(ev, ensure_ascii=False, default=str)) + "\n")
        if self.echo:
            prefix = f"[{stage}] " if stage else ""
            self.echo(f"{prefix}{message}")

    def info(self, message: str, stage: str | None = None, **data: Any) -> None:
        self.emit("info", message, stage, **data)

    def warn(self, message: str, stage: str | None = None, **data: Any) -> None:
        self.emit("warning", message, stage, **data)

    @contextmanager
    def stage(self, name: str, title: str) -> Iterator[dict]:
        info: dict[str, Any] = {"name": name, "title": title, "started": now_iso()}
        t0 = time.monotonic()
        self.emit("stage_start", title, name)
        try:
            yield info
        except Exception as exc:
            if info.get("status") in (None, "ok"):
                info["status"] = "error"
                info["error"] = f"{type(exc).__name__}: {exc}"
            self.emit("stage_end", f"{title}: {info['status']} ({exc})", name, status=info["status"],
                      seconds=round(time.monotonic() - t0, 1))
            raise
        else:
            info.setdefault("status", "ok")
            self.emit("stage_end", f"{title}: {info['status']}", name, status=info["status"],
                      seconds=round(time.monotonic() - t0, 1))
        finally:
            info["seconds"] = round(time.monotonic() - t0, 1)


def read_events(path: Path, after: int = 0) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("seq", 0) > after:
            out.append(ev)
    return out
