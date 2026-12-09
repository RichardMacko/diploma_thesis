"""Intake phase F2: environment detection (profile), date-bounded uv images, install modes and
blockers. Detection runs on real git repositories; nothing here needs Docker."""
import textwrap

import pytest

from asr.config import Environment, load_task
from asr.execution import make_executor
from asr.execution.docker import UV_VERSION, DockerExecutor
from asr.intake import profile, service
from asr.intake.repos import add_repo, load_repo
from asr.workspace import ensure_mirror
from conftest import git

PYPROJECT = textwrap.dedent('''\
    [build-system]
    requires = ["hatchling"]
    build-backend = "hatchling.build"

    [project]
    name = "Toy_Lib"
    requires-python = ">= 3.10"
    classifiers = [
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
    ]
    dependencies = ["idna >= 2.8"]

    [project.optional-dependencies]
    trio = ["trio >= 0.30"]
    doc = ["sphinx"]

    [project.entry-points]
    pytest11 = {toy = "toy_lib.plugin"}

    [dependency-groups]
    lint = ["ruff"]
    test = [
        {include-group = "base"},
        "toy-lib[trio]",
        """\\
        uvloop >= 0.21; platform_system != 'Windows' \\
        """,
    ]
    base = ["pytest >= 8", "hypothesis"]
''')


def _repo(root, files: dict[str, str], date="2025-03-10T12:00:00+00:00", message="initial"):
    root.mkdir(exist_ok=True)
    if not (root / ".git").exists():
        git(root, "init", "-q")
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, newline="\n")
    git(root, "add", "-A")
    import os
    os.environ["GIT_COMMITTER_DATE"] = date
    try:
        git(root, "commit", "-qm", message, "--date", date)
    finally:
        del os.environ["GIT_COMMITTER_DATE"]
    return git(root, "rev-parse", "HEAD")


def _mirror(isolated_layout, files, name="toy", **kw):
    up = isolated_layout / f"up-{name}"
    rev = _repo(up, files, **kw)
    return ensure_mirror(name, up.as_posix()), rev, up


BASE_FILES = {"pyproject.toml": PYPROJECT, "src/toy_lib/__init__.py": "", "src/toy_lib/plugin.py": "",
              "tests/test_x.py": "def test_x():\n    pass\n"}


def test_detect_pyproject_profile(isolated_layout):
    m, rev, _ = _mirror(isolated_layout, BASE_FILES)
    p = profile.detect(m, rev)
    assert p.name == "Toy_Lib" and p.layout == "src" and p.package_dirs == ["src/toy_lib"]
    # 3.13 was released 2024-10: not yet "mature" for a commit of 2025-03 -> 3.12
    assert p.python == "3.12" and "1 year" in p.python_reason
    assert p.exclude_newer == "2025-04-01"
    assert p.pytest_plugins == ["toy_lib.plugin"]
    assert p.install == "pythonpath" and not p.blockers
    # include-group resolved, self-extra expanded, multi-line requirement normalised, no lint/doc deps
    assert "pytest >= 8" in p.test_deps and "hypothesis" in p.test_deps and "trio >= 0.30" in p.test_deps
    assert "uvloop >= 0.21; platform_system != 'Windows'" in p.test_deps
    assert not any("ruff" in d or "sphinx" in d or "toy-lib" in d.lower() for d in p.test_deps)
    env = Environment(**p.environment())
    assert env.installer == "uv" and env.exclude_newer == "2025-04-01" and env.base_image == "python:3.12-slim"
    assert env.env == {"PYTHONPATH": "{work}/src"} and env.pytest_args == ["-p", "toy_lib.plugin"]
    assert "pytest-timeout" in env.pip and "idna >= 2.8" in env.pip
    assert "hatchling" not in env.pip          # build backend only needed for install = package


def test_requirements_files_and_setup_cfg(isolated_layout):
    files = {
        "setup.cfg": "[metadata]\nname = flatlib\nclassifiers =\n    Programming Language :: Python :: 3.9\n"
                     "[options]\ninstall_requires =\n    attrs\n[options.extras_require]\nhttp2 =\n    h2\n",
        "setup.py": "from setuptools import setup\nsetup()\n",
        "flatlib/__init__.py": "",
        "requirements.txt": "-e .[http2]\n-r requirements/extra.txt\npytest==8.1.0  # pinned\n--index-url x\n",
        "requirements/extra.txt": "anyio\n",
    }
    m, rev, _ = _mirror(isolated_layout, files, date="2024-12-31T10:00:00+00:00")
    p = profile.detect(m, rev)
    assert p.layout == "flat" and p.package_dirs == ["flatlib"] and p.python == "3.9"
    assert p.exclude_newer == "2025-01-01"
    assert p.runtime_deps == ["attrs"]
    assert {"h2", "anyio", "pytest==8.1.0"} <= set(p.test_deps)
    assert p.environment()["env"] == {"PYTHONPATH": "{work}"}


def test_blockers_and_warnings(isolated_layout):
    files = {
        "setup.py": "from setuptools import setup, Extension\nsetup(name='fast', ext_modules=[Extension('fast._c', ['c.c'])])\n",
        "fast/__init__.py": "",
        ".github/workflows/ci.yml": "jobs:\n  test:\n    services:\n      redis:\n        image: redis:7\n"
                                    "    steps:\n      - run: sudo apt-get install -y libpq-dev\n",
    }
    m, rev, _ = _mirror(isolated_layout, files)
    p = profile.detect(m, rev)
    kinds = {b.kind for b in p.blockers}
    assert kinds == {"native-extension", "services"}
    assert "redis:7" in next(b.detail for b in p.blockers if b.kind == "services")
    assert any(w.kind == "system-packages" and "libpq-dev" in w.detail for w in p.warnings)
    assert [b.kind for b in p.unaccepted(["services"])] == ["native-extension"]


def test_reads_own_metadata_selects_package_install(isolated_layout):
    files = dict(BASE_FILES)
    files["src/toy_lib/__init__.py"] = 'from importlib.metadata import version\n__version__ = version("Toy_Lib")\n'
    m, rev, _ = _mirror(isolated_layout, files)
    p = profile.detect(m, rev)
    assert p.install == "package" and "metadata" in p.install_reason
    env = p.environment()
    assert env["env"] == {} and env["pytest_args"] == [] and "hatchling" in env["pip"]


def test_python_selection_rules():
    assert profile.python_satisfies("3.12", ">=3.9, <4")
    assert not profile.python_satisfies("3.8", ">=3.9")
    assert profile.python_satisfies("3.11", "~=3.10")
    assert not profile.python_satisfies("3.12", "!=3.12.*")
    v, _ = profile.choose_python([], ">=3.13", "2026-12-01")
    assert v == "3.14"
    v, reason = profile.choose_python([], ">=4")
    assert v is None and "no supported" in reason
    assert profile.month_bound("2026-12-15T00:00:00+01:00") == "2027-01-01"


def test_spec_compatibility_and_uv_image():
    old = Environment(pip=["pytest"])
    assert old.spec() == {"base_image": "python:3.12-slim", "pip": ["pytest"]}       # unchanged for F0/F1 tasks
    new = Environment(pip=["pytest"], installer="uv", exclude_newer="2025-04-01")
    assert new.spec()["installer"] == f"uv=={UV_VERSION}" and new.spec()["exclude_newer"] == "2025-04-01"
    d = DockerExecutor(new)
    assert d.image != DockerExecutor(old).image
    df = d.dockerfile()
    assert f'"uv=={UV_VERSION}"' in df and '"--exclude-newer", "2025-04-01"' in df and '"--system"' in df
    assert d.wrap(["python", "-m", "pytest"]) == ["python", "-m", "pytest"]


def test_package_install_wraps_command_and_needs_docker():
    env = Environment(pip=["pytest"], installer="uv", install="package")
    argv = DockerExecutor(env).wrap(["python", "-m", "pytest", "-q"])
    assert argv[:2] == ["sh", "-c"] and argv[3:] == ["asr-run", "python", "-m", "pytest", "-q"]
    script = argv[2]
    # never installs into the sandbox itself (no build artefacts in the agent's diff), offline, no deps
    assert "cp -a /work/. /tmp/asr-pkg/" in script and "--no-deps" in script and "--offline" in script
    assert script.rstrip().endswith('exec "$@"')
    with pytest.raises(ValueError, match="docker"):
        make_executor(Environment(executor="local", install="package")).prepare()


def test_task_rejects_unknown_install_mode(isolated_layout):
    d = isolated_layout / "tasks" / "t1"
    d.mkdir()
    (d / "task.toml").write_text('id = "t1"\nproject = "p"\n[repository]\nurl = "u"\nrevision = "r"\n'
                                 '[bug]\ntitle = "t"\nreport = "r"\n[environment]\ninstall = "editable"\n')
    with pytest.raises(ValueError, match="install"):
        load_task("t1")


def test_environment_is_detected_from_the_buggy_revision(isolated_layout):
    """The fix adds a test dependency; the detected environment (agent-visible in task.toml) must
    come from the buggy revision and never reflect the fix."""
    m, buggy, up = _mirror(isolated_layout, BASE_FILES)
    _repo(up, {"pyproject.toml": PYPROJECT.replace('"hypothesis"]', '"hypothesis", "fixonly-dep"]'),
               "src/toy_lib/core.py": "X = 1\n", "tests/test_x.py": "def test_x():\n    assert True\n"},
          date="2025-05-02T00:00:00+00:00", message="Fix cancellation leak")
    add_repo(up.as_posix(), project="toy", fetch=True)
    assert load_repo("toy").environment_source == "detect"
    fix = git(up, "rev-parse", "HEAD")
    env, prof = service.environment_for("toy", buggy)
    assert prof.revision == buggy and env.exclude_newer == "2025-04-01"
    assert not any("fixonly" in d for d in env.pip)
    env_fix, _ = service.detect_environment("toy", fix)
    assert any("fixonly" in d for d in env_fix.pip)        # sanity: detection does see revision differences


def test_unaccepted_blocker_blocks_verification_without_execution(isolated_layout):
    files = dict(BASE_FILES)
    files["docker-compose.yml"] = "services:\n  db:\n    image: postgres\n"
    m, _, up = _mirror(isolated_layout, files)
    _repo(up, {"src/toy_lib/core.py": "X = 2\n", "tests/test_x.py": "def test_x():\n    assert 1\n"},
          message="Fix cancel")
    add_repo(up.as_posix(), project="toy", fetch=True)
    v = service.verify_commit("toy", "HEAD")
    assert v["verdict"] == "blocked" and "services" in v["reason"]
    assert "full_runs" not in v and v["environment_profile"]["blockers"][0]["kind"] == "services"
    add_repo(up.as_posix(), project="toy", accept_blockers=["services"])
    assert load_repo("toy").accepted_blockers == ["services"]
    with pytest.raises(ValueError, match="unknown blocker"):
        add_repo(up.as_posix(), project="toy", accept_blockers=["gpu"])


def test_setup_py_literals_and_tooling_filter(isolated_layout):
    files = {
        "setup.py": "from setuptools import setup\nDEPS = ['x']\n"
                    "setup(name='oldlib', python_requires='>=3.9', install_requires=['h11>=0.11', 'anyio==3.*'],\n"
                    "      extras_require={'http2': ['h2>=3']}, tests_require=DEPS,\n"
                    "      entry_points={'pytest11': ['old = oldlib.plugin']})\n",
        "oldlib/__init__.py": "",
        "requirements.txt": "-e .[http2]\npytest==7.0\nblack==23.1\nmkdocs-material==9\ntypes-certifi\n",
    }
    m, rev, _ = _mirror(isolated_layout, files)
    p = profile.detect(m, rev)
    assert p.name == "oldlib" and p.requires_python == ">=3.9"
    assert p.runtime_deps == ["h11>=0.11", "anyio==3.*"]
    assert set(p.test_deps) == {"h2>=3", "pytest==7.0"}
    assert p.pytest_plugins == ["oldlib.plugin"]
    assert any("black" in s and "mkdocs-material" in s for s in p.test_dep_sources)
    kw, unknown = profile.setup_py_kwargs(files["setup.py"])
    assert unknown == ["tests_require"] and kw["name"] == "oldlib"


def test_uv_workspace_members_dynamic_dependencies_and_git_sources(isolated_layout):
    root = textwrap.dedent('''\
        [build-system]
        requires = ["hatchling", "uv-dynamic-versioning"]
        build-backend = "hatchling.build"

        [project]
        name = "toy"
        requires-python = ">=3.11"
        dynamic = ["version", "dependencies"]

        [tool.hatch.metadata.hooks.uv-dynamic-versioning]
        dependencies = ["anyio>=4", "toy-types=={{ version }}"]

        [dependency-groups]
        dev = ["pytest>=8", "toy-stories", "strict-no-cover"]

        [tool.uv.workspace]
        members = ["src/toy-types", "examples"]

        [tool.uv.sources]
        toy = { workspace = true }
        toy-types = { workspace = true }
        toy-stories = { workspace = true }
        strict-no-cover = { git = "https://example.invalid/strict-no-cover" }
    ''')
    files = {"pyproject.toml": root, "src/toy/__init__.py": "", "tests/test_x.py": "",
             "src/toy-types/pyproject.toml": '[project]\nname = "toy-types"\ndependencies = ["pydantic>=2"]\n'
                                             '[build-system]\nrequires = ["hatchling"]\n',
             "examples/pyproject.toml": '[project]\nname = "toy-stories"\ndependencies = ["toy", "rich"]\n'}
    m, rev, _ = _mirror(isolated_layout, files)
    p = profile.detect(m, rev)
    assert p.local_packages == ["src/toy-types", "examples"]
    assert "anyio>=4" in p.runtime_deps and "pydantic>=2" in p.runtime_deps
    assert "rich" in p.test_deps and "pytest>=8" in p.test_deps
    deps = p.runtime_deps + p.test_deps
    assert not any(d.startswith(("toy", "strict-no-cover")) for d in deps)
    assert any(w.kind == "unsupported-source" and "strict-no-cover" in w.detail for w in p.warnings)
    assert not any(w.kind == "dynamic-dependencies" for w in p.warnings)
    assert p.install == "package"
    env = Environment(**p.environment())
    assert env.local_packages == ["src/toy-types", "examples"]
    script = DockerExecutor(env).wrap(["pytest"])[2]
    assert "/tmp/asr-pkg/src/toy-types /tmp/asr-pkg/examples /tmp/asr-pkg >" in script
