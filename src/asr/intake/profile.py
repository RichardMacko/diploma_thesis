"""Intake phase F2: detect the test environment of a project at one revision.

Everything is read from the bare mirror (``git show <rev>:<path>``); nothing is executed. The
profile is computed for the *buggy* revision, i.e. from files the agent sees anyway, so it never
carries information about the fix.

What is detected:
  * Python version: the highest supported ``Programming Language :: Python :: 3.X`` classifier
    that satisfies ``requires-python``;
  * dependencies: runtime dependencies + test dependencies (dependency groups / extras named
    test*, requirements files), self-references (``pkg[extra]``, ``-e .[extra]``) expanded;
  * date bound: dependencies are resolved as of the first day of the month after the revision's
    commit date (``uv --exclude-newer``), so old revisions get the library versions of their time
    and images are shared within a month;
  * layout (``src/`` or flat) and the project's own pytest plugins (``pytest11`` entry points);
  * install mode: ``pythonpath`` (default) or ``package`` (the code reads its own distribution
    metadata, which only an installed package provides);
  * blockers: native extensions, service containers in CI, unsatisfiable Python version;
    warnings: system packages installed in CI, no test dependencies found, ...

Blockers stop verification unless the curator accepts them (``asr repo add --accept-blocker``).
"""
from __future__ import annotations

import ast
import configparser
import fnmatch
import posixpath
import datetime as dt
import re
import tomllib
from dataclasses import asdict, dataclass, field
from typing import Any

from asr.util import git
from asr.workspace.mirror import Mirror

SUPPORTED_PYTHONS = ("3.9", "3.10", "3.11", "3.12", "3.13", "3.14")
DEFAULT_PYTHON = "3.12"
# first final release; a version counts as "mature" for a commit one year after its release, when
# wheels of the (date-bounded) dependencies can be expected to exist
PYTHON_RELEASES = {"3.9": "2020-10-05", "3.10": "2021-10-04", "3.11": "2022-10-24", "3.12": "2023-10-02",
                   "3.13": "2024-10-07", "3.14": "2025-10-07"}
NON_FEATURE_EXTRA = re.compile(r"^(doc|docs|documentation|lint|linting|typing|types|mypy|style|release|build)$", re.I)
FRAMEWORK_TEST_DEPS = ("pytest", "pytest-timeout")      # pytest-timeout: hang detection (per-test timeout)
NATIVE_BACKENDS = ("maturin", "scikit_build_core", "scikit-build-core", "mesonpy", "meson-python",
                   "setuptools_rust", "setuptools-rust", "cmake")
TEST_GROUP = re.compile(r"^(test|tests|testing|dev|develop)$", re.I)
REQ_FILES = re.compile(r"^(?:requirements(?:[-_](?:test|tests|testing|dev))?\.txt|test[-_]requirements\.txt|"
                       r"requirements/(?:test|tests|testing|dev)[\w.-]*\.txt|tests/requirements\.txt)$", re.I)
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]*)\])?")
INSTALL_MODES = ("pythonpath", "package")
# development tooling found in requirements files that the test run never needs (fewer resolution conflicts)
TOOLING = re.compile(r"^(mkdocs.*|mkdocstrings.*|sphinx.*|furo|black|flake8.*|isort|autoflake|ruff|pylint|"
                     r"mypy|pyright|types-.*|.*-stubs|trio-typing|twine|wheel|build|pre-commit|tox|nox|"
                     r"towncrier|bump.*|check-manifest|codespell|unasync)$", re.I)
BLOCKER_KINDS = ("native-extension", "services", "python-version", "no-metadata")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def req_name(req: str) -> tuple[str, list[str]]:
    m = _NAME.match(req)
    if not m:
        return "", []
    return norm(m.group(1)), [e.strip() for e in (m.group(2) or "").split(",") if e.strip()]


@dataclass
class Issue:
    kind: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class Profile:
    revision: str
    commit_date: str
    name: str | None = None
    python: str = DEFAULT_PYTHON
    python_reason: str = ""
    requires_python: str | None = None
    layout: str = "flat"                       # src | flat
    package_dirs: list[str] = field(default_factory=list)
    build_backend: str | None = None
    build_requires: list[str] = field(default_factory=list)
    runtime_deps: list[str] = field(default_factory=list)
    test_deps: list[str] = field(default_factory=list)
    test_dep_sources: list[str] = field(default_factory=list)
    pytest_plugins: list[str] = field(default_factory=list)   # modules of the project's own pytest11 entry points
    reads_own_metadata: bool = False
    install: str = "pythonpath"
    install_reason: str = ""
    exclude_newer: str = ""
    blockers: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    metadata_files: list[str] = field(default_factory=list)
    local_packages: list[str] = field(default_factory=list)   # uv workspace members / path sources

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["blockers"] = [b.to_dict() for b in self.blockers]
        d["warnings"] = [w.to_dict() for w in self.warnings]
        return d

    def unaccepted(self, accepted: list[str] | tuple[str, ...] = ()) -> list[Issue]:
        return [b for b in self.blockers if b.kind not in accepted]

    def environment(self, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        """The ``[environment]`` table for task.toml / :class:`asr.config.Environment`."""
        deps = _dedupe([*self.runtime_deps, *self.test_deps, *FRAMEWORK_TEST_DEPS]
                       + (self.build_requires if self.install == "package" else []))
        work = "{work}/src" if self.layout == "src" else "{work}"
        env: dict[str, Any] = {
            "executor": "docker", "base_image": f"python:{self.python}-slim", "installer": "uv",
            "exclude_newer": self.exclude_newer, "install": self.install, "pip": deps,
            "env": {"PYTHONPATH": work} if self.install == "pythonpath" else {},
            "pytest_args": [a for p in self.pytest_plugins for a in ("-p", p)] if self.install == "pythonpath" else [],
            "timeout_seconds": 600, "per_test_timeout": 30,
        }
        if self.local_packages:
            env["local_packages"] = list(self.local_packages)
        for k, v in (overrides or {}).items():
            env[k] = v
        return env


def _localize(p: Profile, mirror: Mirror, sha: str, fileset: set[str], uv: dict[str, Any],
              self_name: str | None) -> None:
    """Resolve ``[tool.uv.sources]``: workspace members and path sources are not on PyPI; they are
    installed from the repository copy (``local_packages``) and their own dependencies go to the image.
    Git and URL sources are not installed (the image has no git); a warning names them."""
    sources = {norm(k): v for k, v in uv.get("sources", {}).items() if isinstance(v, dict)}
    if not sources:
        return
    patterns = [m.strip("/") for m in uv.get("workspace", {}).get("members", [])]
    members: dict[str, str] = {}
    for f in sorted(fileset):
        d = f[: -len("/pyproject.toml")] if f.endswith("/pyproject.toml") else None
        if d and any(fnmatch.fnmatchcase(d, pat) for pat in patterns):
            name = _pyproject(mirror, sha, f).get("project", {}).get("name")
            if name:
                members[norm(name)] = d

    def localize(reqs: list[str]) -> list[str]:
        out = []
        for r in reqs:
            name = req_name(r)[0]
            src = sources.get(name)
            if name and name == self_name:
                continue
            if src is None or "index" in src:
                out.append(r)
            elif src.get("workspace") or src.get("path"):
                d = members.get(name) if src.get("workspace") else posixpath.normpath(str(src["path"]))
                if not d or f"{d}/pyproject.toml" not in fileset:
                    p.warnings.append(Issue("local-source", f"{name}: local source in [tool.uv.sources] not found"))
                elif d not in p.local_packages:
                    p.local_packages.append(d)
                    sub = _pyproject(mirror, sha, f"{d}/pyproject.toml")
                    p.build_requires = _dedupe(p.build_requires + list(sub.get("build-system", {}).get("requires", [])))
                    out += localize(list(sub.get("project", {}).get("dependencies", [])))
            else:
                p.warnings.append(Issue("unsupported-source", f"{name}: {'/'.join(sorted(src))} source in "
                                        "[tool.uv.sources] is not installed"))
        return out

    p.runtime_deps = _dedupe(localize(p.runtime_deps))
    p.test_deps = _dedupe(localize(p.test_deps))
    if p.local_packages:
        p.test_dep_sources.append(f"local packages: {', '.join(p.local_packages)}")


def _pyproject(mirror: Mirror, sha: str, path: str) -> dict[str, Any]:
    try:
        return tomllib.loads(_show(mirror, sha, path) or "")
    except tomllib.TOMLDecodeError:
        return {}


def _dedupe(reqs: list[str]) -> list[str]:
    seen, out = set(), []
    for r in reqs:
        key = " ".join(r.replace("\\\n", " ").split())   # multi-line TOML strings: continuation whitespace
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _show(mirror: Mirror, rev: str, path: str) -> str | None:
    try:
        return git("--git-dir", str(mirror.path), "show", f"{rev}:{path}")
    except Exception:  # noqa: BLE001 - missing file
        return None


def commit_date(mirror: Mirror, rev: str) -> str:
    return git("--git-dir", str(mirror.path), "log", "-1", "--format=%cI", rev).strip()


def month_bound(iso: str) -> str:
    """First day of the month after ``iso`` (dependency date bound, shared by all commits of a month)."""
    d = dt.date.fromisoformat(iso[:10])
    return (dt.date(d.year + 1, 1, 1) if d.month == 12 else dt.date(d.year, d.month + 1, 1)).isoformat()


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def python_satisfies(version: str, spec: str | None) -> bool:
    """Minimal PEP 440 check for ``requires-python`` (>=, >, <=, <, ==, !=, ~= with X.Y[.Z])."""
    if not spec:
        return True
    v = _version_tuple(version)
    for clause in spec.split(","):
        m = re.match(r"\s*(>=|<=|==|!=|~=|>|<)\s*([\d.*]+)", clause)
        if not m:
            continue
        op, raw = m.groups()
        if raw.endswith(".*"):
            want = _version_tuple(raw[:-2])
            same = v[:len(want)] == want
            if (op == "==" and not same) or (op == "!=" and same):
                return False
            continue
        want = _version_tuple(raw)
        n = max(len(want), 2)
        a, b = (v + (0,) * 3)[:n], (want + (0,) * 3)[:n]
        ok = {">=": a >= b, "<=": a <= b, ">": a > b, "<": a < b, "==": a == b, "!=": a != b,
              "~=": a >= b and a[:max(len(want) - 1, 1)] == b[:max(len(want) - 1, 1)]}[op]
        if not ok:
            return False
    return True


def mature(version: str, date: str) -> bool:
    rel = dt.date.fromisoformat(PYTHON_RELEASES[version])
    return dt.date(rel.year + 1, rel.month, min(rel.day, 28)).isoformat() <= date[:10]


def choose_python(classifiers: list[str], requires: str | None, date: str = "9999") -> tuple[str | None, str]:
    listed = sorted({m.group(1) for c in classifiers
                     if (m := re.match(r"Programming Language :: Python :: (3\.\d+)$", c.strip()))},
                    key=_version_tuple)
    usable = [v for v in listed if v in SUPPORTED_PYTHONS and python_satisfies(v, requires)]
    ripe = [v for v in usable if mature(v, date)]
    if ripe:
        return ripe[-1], (f"newest listed version released >= 1 year before the commit ({', '.join(listed)} listed)")
    if usable:
        return usable[0], f"oldest supported listed version ({', '.join(listed)} listed; none released >= 1 year before)"
    fallback = [v for v in reversed(SUPPORTED_PYTHONS) if python_satisfies(v, requires)]
    if DEFAULT_PYTHON in fallback:
        return DEFAULT_PYTHON, "no usable classifier; default version satisfies requires-python"
    if fallback:
        return fallback[0], f"no usable classifier; highest supported version satisfying {requires!r}"
    return None, f"no supported Python version ({', '.join(SUPPORTED_PYTHONS)}) satisfies {requires!r}"


def _requirements(mirror: Mirror, rev: str, path: str, files: set[str], seen: set[str],
                  self_name: str | None) -> tuple[list[str], list[str]]:
    """Requirement lines of a requirements file. Returns (requirements, self-extras from ``-e .[x]``)."""
    if path in seen or path not in files:
        return [], []
    seen.add(path)
    text = _show(mirror, rev, path) or ""
    reqs, extras = [], []
    base = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-r ", "--requirement ", "-c ", "--constraint ")):
            if line.startswith(("-c", "--constraint")):
                continue
            sub = line.split(None, 1)[1].strip()
            r, e = _requirements(mirror, rev, base + sub, files, seen, self_name)
            reqs += r
            extras += e
            continue
        if line.startswith(("-e ", "--editable ")) or line.startswith((".", "file:")):
            target = line.split(None, 1)[1].strip() if line.startswith("-") else line
            m = re.match(r"^\.(?:\[([^\]]*)\])?$", target)
            if m:
                extras += [e.strip() for e in (m.group(1) or "").split(",") if e.strip()]
            continue
        if line.startswith("-"):
            continue            # pip options (--index-url, ...)
        name, ex = req_name(line)
        if self_name and name == self_name:
            extras += ex
            continue
        reqs.append(line)
    return reqs, extras


def _expand_self(reqs: list[str], self_name: str | None, extras: dict[str, list[str]],
                 seen: set[str] | None = None) -> list[str]:
    """Replace ``<project>[a,b]`` by the project's own extras ``a`` and ``b`` (recursively)."""
    seen = seen if seen is not None else set()
    out = []
    for r in reqs:
        name, ex = req_name(r)
        if self_name and name == self_name:
            for e in ex:
                if e not in seen:
                    seen.add(e)
                    out += _expand_self(extras.get(e, []), self_name, extras, seen)
            continue
        out.append(r)
    return out


def _groups(groups: dict[str, list], name: str, seen: set[str] | None = None) -> list[str]:
    """PEP 735 dependency group with ``{include-group = ...}`` resolved."""
    seen = seen if seen is not None else set()
    if name in seen:
        return []
    seen.add(name)
    out = []
    for item in groups.get(name, []):
        if isinstance(item, dict) and "include-group" in item:
            out += _groups(groups, item["include-group"], seen)
        elif isinstance(item, str):
            out.append(item)
    return out


def setup_py_kwargs(text: str) -> tuple[dict[str, Any], list[str]]:
    """Literal keyword arguments of the ``setup(...)`` call in a setup.py (nothing is executed).
    Returns (kwargs, names of keywords whose value is not a literal)."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}, ["<syntax error>"]
    out: dict[str, Any] = {}
    unknown: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "setup":
            for kw in node.keywords:
                if kw.arg is None:
                    unknown.append("**kwargs")
                    continue
                try:
                    out[kw.arg] = ast.literal_eval(kw.value)
                except (ValueError, TypeError, SyntaxError, RecursionError):
                    unknown.append(kw.arg)
    return out, unknown


def detect(mirror: Mirror, rev: str, files: list[str] | None = None) -> Profile:
    sha = mirror.resolve(rev)
    if files is None:
        out = git("-c", "core.quotepath=false", "--git-dir", str(mirror.path), "ls-tree", "-r", "--name-only", sha)
        files = [f for f in out.splitlines() if f.strip()]
    fileset = set(files)
    date = commit_date(mirror, sha)
    p = Profile(revision=sha, commit_date=date, exclude_newer=month_bound(date))

    pyproject = tomllib.loads(_show(mirror, sha, "pyproject.toml") or "") if "pyproject.toml" in fileset else {}
    project = pyproject.get("project", {})
    cfg = configparser.ConfigParser(interpolation=None)
    if "setup.cfg" in fileset:
        try:
            cfg.read_string(_show(mirror, sha, "setup.cfg") or "")
        except configparser.Error as exc:
            p.warnings.append(Issue("setup-cfg", f"setup.cfg cannot be parsed: {exc}"))
    setup_py = _show(mirror, sha, "setup.py") if "setup.py" in fileset else None
    setup_kw, setup_unknown = setup_py_kwargs(setup_py) if setup_py else ({}, [])
    for k in ("install_requires", "extras_require"):
        if k in setup_unknown:
            p.warnings.append(Issue("setup-py", f"setup.py {k} is not a literal and was not read"))
    p.metadata_files = [f for f in ("pyproject.toml", "setup.cfg", "setup.py") if f in fileset]
    if not p.metadata_files:
        p.blockers.append(Issue("no-metadata", "no pyproject.toml, setup.cfg or setup.py at the repository root"))

    # name, python version, runtime dependencies
    p.name = project.get("name") or (cfg.get("metadata", "name", fallback=None) if cfg.has_section("metadata") else None)
    if not p.name and setup_py:
        m = re.search(r"\bname\s*=\s*['\"]([^'\"]+)['\"]", setup_py)
        p.name = setup_kw.get("name") if isinstance(setup_kw.get("name"), str) else (m.group(1) if m else None)
    self_name = norm(p.name) if p.name else None
    classifiers = list(project.get("classifiers", []))
    if cfg.has_option("metadata", "classifiers"):
        classifiers += cfg.get("metadata", "classifiers").splitlines()
    if setup_py:
        classifiers += re.findall(r"['\"](Programming Language :: Python :: 3\.\d+)['\"]", setup_py)
    p.requires_python = project.get("requires-python") or (
        cfg.get("options", "python_requires", fallback=None) if cfg.has_section("options") else None)
    if not p.requires_python and isinstance(setup_kw.get("python_requires"), str):
        p.requires_python = setup_kw["python_requires"]
    version, p.python_reason = choose_python(classifiers, p.requires_python, date)
    if version is None:
        p.blockers.append(Issue("python-version", p.python_reason))
    else:
        p.python = version

    extras: dict[str, list[str]] = {k: list(v) for k, v in project.get("optional-dependencies", {}).items()}
    runtime = list(project.get("dependencies", []))
    if cfg.has_section("options"):
        runtime += [l.strip() for l in cfg.get("options", "install_requires", fallback="").splitlines() if l.strip()]
    if cfg.has_section("options.extras_require"):
        for k, v in cfg.items("options.extras_require"):
            extras.setdefault(k, []).extend(l.strip() for l in v.splitlines() if l.strip())
    if isinstance(setup_kw.get("install_requires"), (list, tuple)):
        runtime += [str(r) for r in setup_kw["install_requires"]]
    elif isinstance(setup_kw.get("install_requires"), str):
        runtime += [l.strip() for l in setup_kw["install_requires"].splitlines() if l.strip()]
    if isinstance(setup_kw.get("extras_require"), dict):
        for k, v in setup_kw["extras_require"].items():
            extras.setdefault(str(k), []).extend([v] if isinstance(v, str) else [str(x) for x in v])
    tool = pyproject.get("tool", {})
    if "dependencies" in project.get("dynamic", []):
        # the one dynamic-dependencies hook read here: uv-dynamic-versioning (hatch metadata hook)
        hook = tool.get("hatch", {}).get("metadata", {}).get("hooks", {}).get("uv-dynamic-versioning", {})
        if isinstance(hook.get("dependencies"), list):
            runtime += [re.sub(r"\s*[=<>!~]=*\s*\{\{.*?\}\}", "", str(r)) for r in hook["dependencies"]]
            p.test_dep_sources.append("runtime deps from the uv-dynamic-versioning hook")
        else:
            p.warnings.append(Issue("dynamic-dependencies", "runtime dependencies are dynamic (not read)"))

    # test dependencies
    test: list[str] = []
    groups = pyproject.get("dependency-groups", {})
    for g in groups:
        if TEST_GROUP.match(g):
            test += _groups(groups, g)
            p.test_dep_sources.append(f"pyproject.toml [dependency-groups] {g}")
    for k in list(extras):
        if TEST_GROUP.match(k):
            test.append(f"{p.name}[{k}]" if p.name else "")
            p.test_dep_sources.append(f"extra [{k}]")
        elif not NON_FEATURE_EXTRA.match(k):
            # feature extras (e.g. anyio[trio]) are what the test suite exercises
            test.append(f"{p.name}[{k}]" if p.name else "")
            p.test_dep_sources.append(f"feature extra [{k}]")
    seen: set[str] = set()
    for f in sorted(f for f in files if REQ_FILES.match(f)):
        reqs, self_extras = _requirements(mirror, sha, f, fileset, seen, self_name)
        test += reqs + ([f"{p.name}[{','.join(self_extras)}]"] if self_extras and p.name else [])
        p.test_dep_sources.append(f)
    p.runtime_deps = _dedupe(_expand_self(runtime, self_name, extras))
    expanded = [r for r in _expand_self([t for t in test if t], self_name, extras)
                if req_name(r)[0] not in (self_name,)]
    tooling = sorted({req_name(r)[0] for r in expanded if TOOLING.match(req_name(r)[0])})
    if tooling:
        p.test_dep_sources.append(f"tooling not installed: {', '.join(tooling)}")
    p.test_deps = _dedupe([r for r in expanded if not TOOLING.match(req_name(r)[0])])
    _localize(p, mirror, sha, fileset, tool.get("uv", {}), self_name)
    if not p.test_deps:
        p.warnings.append(Issue("no-test-dependencies",
                                "no test dependency group, test extra or requirements file found; only pytest is installed"))

    # build system, native extensions
    build = pyproject.get("build-system", {})
    p.build_backend = build.get("build-backend") or ("setuptools.build_meta:__legacy__" if setup_py else None)
    p.build_requires = list(build.get("requires", [])) or (["setuptools", "wheel"] if setup_py else [])
    native = [r for r in p.build_requires if req_name(r)[0] in {norm(n) for n in NATIVE_BACKENDS}]
    if setup_py and re.search(r"\b(Extension\s*\(|ext_modules|cythonize)", setup_py):
        native.append("setup.py defines extension modules")
    pyx = [f for f in files if f.endswith((".pyx", ".pxd")) and not f.startswith(("tests/", "docs/"))]
    if pyx:
        native.append(f"Cython sources ({len(pyx)} file(s), e.g. {pyx[0]})")
    if "Cargo.toml" in fileset:
        native.append("Cargo.toml (Rust extension)")
    if native:
        p.blockers.append(Issue("native-extension", "; ".join(native) + " - needs a compiler toolchain and an "
                                "in-place build; not supported by the automatic environment"))

    # layout, own pytest plugins, own metadata
    src_pkgs = sorted({f.split("/")[1] for f in files if f.startswith("src/") and f.count("/") >= 2
                       and f.endswith("/__init__.py") and f.count("/") == 2})
    if src_pkgs:
        p.layout, p.package_dirs = "src", [f"src/{x}" for x in src_pkgs]
    else:
        p.package_dirs = sorted({f.split("/")[0] for f in files if f.count("/") == 1 and f.endswith("/__init__.py")
                                 and not f.startswith(("tests/", "test/", "docs/"))})
    eps = project.get("entry-points", {}).get("pytest11", {})
    if cfg.has_section("options.entry_points"):
        for line in cfg.get("options.entry_points", "pytest11", fallback="").splitlines():
            if "=" in line:
                eps[line.split("=", 1)[0].strip()] = line.split("=", 1)[1].strip()
    setup_eps = setup_kw.get("entry_points")
    if isinstance(setup_eps, dict):
        for line in setup_eps.get("pytest11", []) or []:
            if isinstance(line, str) and "=" in line:
                eps[line.split("=", 1)[0].strip()] = line.split("=", 1)[1].strip()
    p.pytest_plugins = sorted({v.split(":", 1)[0].strip() for v in eps.values()})
    pkg_code = [f for f in files if f.endswith(".py") and any(f.startswith(d + "/") for d in p.package_dirs)]
    reads = re.compile(r"(importlib[._]metadata|pkg_resources)[\s\S]{0,200}?(version|distribution|metadata)\(\s*['\"]"
                       + (re.escape(p.name) if p.name else "x^") + "['\"]", re.I)
    for f in pkg_code[:400]:
        text = _show(mirror, sha, f) or ""
        if reads.search(text):
            p.reads_own_metadata = True
            p.install_reason = f"{f} reads the installed distribution metadata of {p.name}"
            break
    if p.reads_own_metadata and p.build_backend:
        p.install = "package"
    else:
        p.install_reason = p.install_reason or "pure-Python package importable from the source tree"
    if p.local_packages and p.build_backend and p.install != "package":
        p.install = "package"
        p.install_reason = "local packages of the repository are installed with it"

    # CI: services and system packages
    for f in files:
        if not (f.startswith(".github/workflows/") and f.endswith((".yml", ".yaml"))):
            continue
        text = _show(mirror, sha, f) or ""
        if re.search(r"^\s+services:\s*$", text, re.M):
            images = sorted(set(re.findall(r"^\s+image:\s*['\"]?([\w./:-]+)", text, re.M)))
            p.blockers.append(Issue("services", f"{f} starts service containers ({', '.join(images) or 'unknown'}); "
                                    "tests may need them (service containers are not provided yet)"))
        pkgs = re.findall(r"(?:apt-get|apt)\s+install\s+(?:-\S+\s+)*([^\n&|;]+)", text)
        if pkgs:
            p.warnings.append(Issue("system-packages", f"{f} installs system packages: "
                                    + ", ".join(sorted({x for s in pkgs for x in s.split() if not x.startswith('-')}))[:300]))
    for f in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        if f in fileset:
            p.blockers.append(Issue("services", f"{f} at the repository root (tests may need service containers)"))
    return p
