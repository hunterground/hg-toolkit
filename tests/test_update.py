"""
    HunterGround Toolkit
    Tests for hg version (update awareness) and hg update via git pull
"""

from hg.cli         import main
from hg.errors      import ToolError
from hg.update      import find_source_root, source_version, update_toolkit
import json
import subprocess
import pytest


def _run_git(cwd, *args):
    completed = subprocess.run(
        ["git", *args],
        cwd            = cwd,
        check          = True,
        capture_output = True,
        text           = True,
    )
    return completed.stdout.strip()


def _write_release(root, version):
    release = root / "src" / "hg" / "release.py"
    release.parent.mkdir(parents=True, exist_ok=True)
    release.write_text(f'__version__ = "{version}"\n', encoding="utf-8")


def _git_checkout(tmp_path):
    """Build a local bare origin, a seed repo with two commits, and a clone at commit 1."""
    origin = tmp_path / "origin.git"
    seed   = tmp_path / "seed"
    work   = tmp_path / "work"

    _run_git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    _run_git(tmp_path, "init", "-b", "main", str(seed))
    for repo in (seed,):
        _run_git(repo, "config", "user.email", "test@example.com")
        _run_git(repo, "config", "user.name", "Test")

    (seed / "pyproject.toml").write_text("[project]\nname = 'hg-toolkit'\n", encoding="utf-8")
    _write_release(seed, "0.1.0")
    _run_git(seed, "add", ".")
    _run_git(seed, "commit", "-m", "first")
    _run_git(seed, "remote", "add", "origin", str(origin))
    _run_git(seed, "push", "-u", "origin", "main")

    _run_git(tmp_path, "clone", str(origin), str(work))
    _run_git(work, "config", "user.email", "test@example.com")
    _run_git(work, "config", "user.name", "Test")

    _write_release(seed, "0.2.0")
    _run_git(seed, "add", "src/hg/release.py")
    _run_git(seed, "commit", "-m", "second")
    _run_git(seed, "push", "origin", "main")
    return work


def _real_runner(cwd):
    def run(argv):
        completed = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
        return completed.returncode, completed.stdout, completed.stderr
    return run


def test_check_fetches_and_reports_commits_behind_without_pulling(tmp_path):
    work = _git_checkout(tmp_path)
    head = _run_git(work, "rev-parse", "HEAD")

    result = update_toolkit(work, check=True, runner=_real_runner(work))
    assert result.updated is False
    assert result.behind == 1
    assert result.version == "0.1.0"
    assert result.before == head and result.after == head
    assert "1 commit(s) behind origin/main" in result.message
    assert _run_git(work, "rev-parse", "HEAD") == head


def test_update_pulls_latest_commit_and_reads_new_version_from_disk(tmp_path):
    work = _git_checkout(tmp_path)
    pip_calls = []

    def runner(argv):
        if argv[1:3] == ["-m", "pip"]:
            pip_calls.append(argv)
            return 0, "ok", ""
        return _real_runner(work)(argv)

    result = update_toolkit(work, runner=runner)
    assert result.updated is True
    assert result.previous_version == "0.1.0"
    assert result.version == "0.2.0"
    assert result.behind == 0
    assert result.installed_refreshed is True
    assert source_version(work) == "0.2.0"
    assert len(pip_calls) == 1
    assert pip_calls[0][:4] == [pip_calls[0][0], "-m", "pip", "install"]
    assert "-e" in pip_calls[0] and str(work) in pip_calls[0]


def test_update_is_idempotent_and_skips_pip_when_nothing_changed(tmp_path, monkeypatch):
    monkeypatch.setattr("hg.update.installed_version", lambda: None)
    work = _git_checkout(tmp_path)
    update_toolkit(work, refresh=False, runner=_real_runner(work))

    result = update_toolkit(work, runner=_real_runner(work))
    assert result.updated is False
    assert result.version == "0.2.0"
    assert result.installed_refreshed is False
    assert "already up to date" in result.message


def test_update_refuses_dirty_checkout_unless_forced(tmp_path):
    work = _git_checkout(tmp_path)
    pyproject = work / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'local-edit'\n", encoding="utf-8")

    with pytest.raises(ToolError, match="uncommitted changes"):
        update_toolkit(work, refresh=False, runner=_real_runner(work))

    # A dirty file untouched by upstream pulls cleanly with --force.
    result = update_toolkit(work, force=True, refresh=False, runner=_real_runner(work))
    assert result.updated is True
    assert result.version == "0.2.0"
    assert pyproject.read_text(encoding="utf-8") == "[project]\nname = 'local-edit'\n"


def test_update_rejects_detached_head_and_non_git_directories(tmp_path):
    work = _git_checkout(tmp_path)
    _run_git(work, "checkout", "--detach")
    with pytest.raises(ToolError, match="detached"):
        update_toolkit(work, refresh=False, runner=_real_runner(work))

    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(ToolError, match="pyproject.toml"):
        update_toolkit(plain, refresh=False, runner=_real_runner(work))


def test_find_source_root_walks_to_git_root_and_rejects_archives(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "pyproject.toml").write_text("", encoding="utf-8")
    nested = repo / "src" / "hg"
    nested.mkdir(parents=True)
    assert find_source_root(nested) == repo.resolve()

    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "pyproject.toml").write_text("", encoding="utf-8")
    with pytest.raises(ToolError, match="not a git checkout"):
        find_source_root(archive)


class _FakeRunner:
    def __init__(self, *, branch="main", pip_ok=True):
        self.branch = branch
        self.pip_ok = pip_ok
        self.calls = []
        self.head = "1" * 40

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[1:3] == ["-m", "pip"]:
            return (0, "ok", "") if self.pip_ok else (1, "", "pip blew up")
        sub = argv[1:]
        if sub[:2] == ["rev-parse", "--is-inside-work-tree"]:
            return 0, "true\n", ""
        if sub[:2] == ["symbolic-ref", "--short"]:
            return (0, self.branch + "\n", "") if self.branch else (128, "", "detached")
        if sub[:2] == ["rev-parse", "HEAD"]:
            return 0, self.head + "\n", ""
        if sub[0] == "status":
            return 0, "", ""
        if sub[0] == "pull":
            self.head = "2" * 40
            return 0, "updated", ""
        raise AssertionError(f"unexpected call: {argv}")


def test_update_cli_json_and_check(tmp_path, monkeypatch, capsys):
    work = tmp_path / "repo"
    work.mkdir()
    (work / "pyproject.toml").write_text("", encoding="utf-8")
    _write_release(work, "0.3.0")
    monkeypatch.setattr("hg.update.find_source_root", lambda: work)
    monkeypatch.setattr("hg.update.installed_version", lambda: "0.3.0")

    fake = _FakeRunner()
    monkeypatch.setattr("hg.update._default_runner", lambda _cwd: fake)

    main(["update", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["updated"] is True
    assert payload["version"] == "0.3.0"
    assert payload["installed_refreshed"] is True

    def fake_fetch_check(_cwd):
        def run(argv):
            if argv[1] == "fetch":
                return 0, "", ""
            if argv[1] == "rev-list":
                return 0, "0\n", ""
            return _FakeRunner().__call__(argv)
        return run
    monkeypatch.setattr("hg.update._default_runner", fake_fetch_check)

    main(["update", "--check", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["updated"] is False
    assert payload["behind"] == 0

    main(["update", "--check"])
    assert "already up to date" in capsys.readouterr().out


def test_update_cli_pip_failure_surfaces_manual_command(tmp_path, monkeypatch, capsys):
    work = tmp_path / "repo"
    work.mkdir()
    (work / "pyproject.toml").write_text("", encoding="utf-8")
    _write_release(work, "0.3.0")
    monkeypatch.setattr("hg.update.find_source_root", lambda: work)
    monkeypatch.setattr("hg.update.installed_version", lambda: "0.3.0")
    monkeypatch.setattr("hg.update._default_runner", lambda _cwd: _FakeRunner(pip_ok=False))

    with pytest.raises(SystemExit) as exc:
        main(["update"])
    assert exc.value.code == 1
    assert "pip install --no-deps -e" in capsys.readouterr().err


def test_version_command_still_reports_version(tmp_path, capsys):
    main(["version", "--short"])
    assert capsys.readouterr().out.strip().startswith("hg ")
