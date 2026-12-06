"""Small shared helpers: hashing, time, subprocess, secret redaction."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Iterable

_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.I)
_SECRET_VALUE_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(authorization:\s*bearer\s+)[A-Za-z0-9._\-]+"),
    re.compile(r"(?i)(x-api-key:\s*)[A-Za-z0-9._\-]+"),
]


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def run_id_now(task_id: str) -> str:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{task_id}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def short_hash(data: Any, n: int = 12) -> str:
    blob = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return sha256_text(blob)[:n]


def _secret_values() -> list[str]:
    vals = []
    for name, value in os.environ.items():
        if _SECRET_NAME.search(name) and value and len(value) >= 8:
            vals.append(value)
    return vals


def redact(text: str) -> str:
    """Remove secret values (by env var name and by well-known token shapes)."""
    if not text:
        return text
    for v in _secret_values():
        text = text.replace(v, "***REDACTED***")
    for pat in _SECRET_VALUE_PATTERNS:
        if pat.groups:
            text = pat.sub(lambda m: m.group(1) + "***REDACTED***", text)
        else:
            text = pat.sub("***REDACTED***", text)
    return text


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact(text), encoding="utf-8", newline="\n")
    return path


def write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact(json.dumps(data, indent=2, ensure_ascii=False, default=str)) + "\n",
                    encoding="utf-8", newline="\n")
    return path


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def run(cmd: list[str], cwd: Path | None = None, input: str | bytes | None = None,
        timeout: float | None = None, env: dict[str, str] | None = None,
        check: bool = False, text: bool = True) -> subprocess.CompletedProcess:
    kwargs: dict[str, Any] = dict(cwd=str(cwd) if cwd else None, input=input, timeout=timeout,
                                  capture_output=True, env=env)
    if text:
        kwargs.update(text=True, encoding="utf-8", errors="replace")
    proc = subprocess.run(cmd, **kwargs)
    if check and proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc


def git(*args: str, cwd: Path | None = None, check: bool = True, input: str | None = None) -> str:
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    proc = run(["git", *args], cwd=cwd, check=check, input=input, env=env)
    return proc.stdout


def tail(text: str, n: int = 40) -> str:
    lines = (text or "").rstrip().splitlines()
    return "\n".join(lines[-n:])


def unique(seq: Iterable[Any]) -> list[Any]:
    out, seen = [], set()
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
