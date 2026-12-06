from asr.workspace import ShadowRepo, create_sandbox, ensure_mirror
from conftest import git


def make_repo(path):
    path.mkdir()
    git(path, "init", "-q")
    (path / "a.py").write_bytes(b"x = 1\n")  # bytes: write_text would produce CRLF on Windows
    git(path, "add", "-A"); git(path, "commit", "-qm", "base")
    base = git(path, "rev-parse", "HEAD")
    (path / "a.py").write_bytes(b"x = 2  # the fix\n")
    git(path, "commit", "-qam", "fix")
    return base, git(path, "rev-parse", "HEAD")


def test_sandbox_has_no_future_history(isolated_layout):
    base, fix = make_repo(isolated_layout / "up")
    m = ensure_mirror("toy", "https://example.invalid/toy.git", source=str(isolated_layout / "up"))
    assert m.has_commit(fix)
    sb = create_sandbox(m, base, isolated_layout / "sb")
    assert sb.read("a.py") == "x = 1\n"
    log = git(sb.path, "log", "--all", "--format=%s")
    assert log.splitlines() == [f"asr: snapshot of upstream revision {base[:12]} (history removed)"]
    import subprocess
    assert subprocess.run(["git", "cat-file", "-e", fix], cwd=sb.path).returncode != 0  # fix object absent
    sb.write("a.py", "x = 3\n"); sb.write("new.py", "y = 1\n")
    assert "+x = 3" in sb.diff() and "new.py" in sb.changed_files()
    sb.restore("base")
    assert sb.read("a.py") == "x = 1\n" and not sb.exists("new.py")
    # upstream untouched
    assert (isolated_layout / "up" / "a.py").read_text() == "x = 2  # the fix\n"


def test_shadow_repository_commits_experiments(isolated_layout):
    sh = ShadowRepo("toy").ensure("https://example.invalid/toy.git")
    d = sh.experiment_dir("run-1")
    (d / "run.json").write_text("{}")
    assert sh.commit_experiment("run-1", "exp") is not None
    assert sh.commit_experiment("run-1", "exp") is None


def test_snapshot_is_byte_identical_despite_autocrlf(isolated_layout, monkeypatch):
    base, _ = make_repo(isolated_layout / "up2")
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.autocrlf=true'")
    m = ensure_mirror("toy2", "https://example.invalid/t.git", source=str(isolated_layout / "up2"))
    sb = create_sandbox(m, base, isolated_layout / "sb2")
    assert sb.file("a.py").read_bytes() == b"x = 1\n"
    sb.write("a.py", "x = 5\n")
    assert sb.diff().endswith("@@ -1 +1 @@\n-x = 1\n+x = 5\n")  # one changed line, not the whole file
