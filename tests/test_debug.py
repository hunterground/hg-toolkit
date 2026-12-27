"""
    HunterGround Toolkit
    Tests for local debugging: lint --fix, exec, env, --flag, and verify --repeat
"""

from hg.cli         import build_parser, main
from hg.complete    import candidates
from hg.errors      import ToolError
from hg.fix         import fix_challenge
from hg.lint        import check_challenge, load_manifest
from hg.run         import inject_flags
from hg.scaffold    import create_challenge
from hg.state       import write_state
import json
import pytest
import subprocess


DIGEST = "sha256:" + ("ab" * 32)


def _static(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    (root / "dist").mkdir(exist_ok=True)
    (root / "dist" / "handout.txt").write_text("Handout.\n", encoding="utf-8")
    return root


def _container(tmp_path):
    return create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")


def _record(root, *, flag="flag{live}"):
    write_state(
        root,
        {
            "connection":           "http://127.0.0.1:32780",
            "host":                 "127.0.0.1",
            "port":                 32780,
            "entry_container":      "hg-web-xss-01-web",
            "entry_container_port": 80,
            "flags": [
                {
                    "id":      "flag",
                    "service": "web",
                    "path":    "/app/flag.txt",
                    "owner":   "nginx:nginx",
                    "mode":    "0400",
                    "content": flag,
                }
            ],
            "users": [],
            "containers": [
                {
                    "name":  "hg-web-xss-01-web",
                    "image": "challenges/web/web-xss-01:local",
                    "state": "running",
                    "detail": "",
                    "ports": {},
                }
            ],
        },
    )


## lint --fix ---------------------------------------------------------------------------------------
def test_fix_repairs_permissions_line_endings_and_shebang(tmp_path):
    root = _static(tmp_path)
    solve = root / "private" / "solve.sh"
    build = root / "private" / "build.sh"
    solve.write_bytes(b"echo hg{static}\r\n")
    solve.chmod(0o644)
    build.write_bytes(b"#! /bin/sh\r\nmake dist\r\n")
    build.chmod(0o600)

    result = fix_challenge(root)
    assert result.changed is True
    assert len(result.fixed) == 2
    assert solve.read_bytes() == b"#!/bin/sh\necho hg{static}\n"
    assert build.read_bytes() == b"#! /bin/sh\nmake dist\n"
    assert solve.stat().st_mode & 0o111
    assert build.stat().st_mode & 0o111
    assert check_challenge(root).warnings == ()
    assert fix_challenge(root).changed is False


def test_fix_check_reports_without_writing(tmp_path):
    root = _static(tmp_path)
    solve = root / "private" / "solve.sh"
    solve.write_bytes(b"echo hg{static}\r\n")
    solve.chmod(0o644)
    before = solve.read_bytes()
    before_mode = solve.stat().st_mode

    result = fix_challenge(root, check=True)
    assert result.changed is True
    assert solve.read_bytes() == before
    assert solve.stat().st_mode == before_mode


def test_lint_fix_command_and_json(tmp_path, capsys):
    root = _static(tmp_path)
    solve = root / "private" / "solve.sh"
    solve.write_bytes(b"echo hg{static}\r\n")
    solve.chmod(0o644)

    main(["challenge", "lint", "--fix", "--json", "--path", str(root)])
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["warnings"] == []
    assert len(report["fixed"]) == 1
    assert "executable bit" in report["fixed"][0]
    assert "LF line endings" in report["fixed"][0]
    assert "shebang" in report["fixed"][0]
    assert solve.read_bytes() == b"#!/bin/sh\necho hg{static}\n"

    main(["challenge", "lint", "--fix", "--path", str(root)])
    captured = capsys.readouterr()
    assert "lint passed" in captured.out
    assert "fixed" not in captured.out


## --flag overrides --------------------------------------------------------------------------------
def test_content_for_overrides_rejects_bad_flags_and_applies_good_ones(tmp_path):
    from hg.run import content_for_overrides

    root = _container(tmp_path)
    spec = load_manifest(root)["spec"]
    flag = spec["flags"][0]

    content = content_for_overrides(["flag=flag{canary}"], spec)
    assert content is not None
    assert inject_flags(spec, content)[0].content == "flag{canary}"
    assert content_for_overrides(None, spec) is None

    for bad, message in [
        ("flag", "<id>=<content>"),
        ("=flag{x}", "<id>=<content>"),
        ("other=flag{x}", "unknown dynamic flag"),
        ("flag=flag{a}\nflag{x}", "single line"),
    ]:
        with pytest.raises(ToolError, match=message):
            content_for_overrides([bad], spec)
    with pytest.raises(ToolError, match="duplicate --flag"):
        content_for_overrides(["flag=flag{a}", "flag=flag{b}"], spec)


def test_run_passes_flag_overrides_to_the_runner(tmp_path, monkeypatch):
    root = _container(tmp_path)
    seen = {}

    def fake_run(_root, **kwargs):
        from hg.run import RunResult
        seen.update(kwargs)
        return RunResult("", "127.0.0.1", 80, (), (), (), "", 80)

    monkeypatch.setattr("hg.cli.commands.challenge.run_challenge", fake_run)
    main(["challenge", "run", "--path", str(root), "--flag", "flag=flag{canary}"])
    assert seen["contents"](load_manifest(root)["spec"]["flags"][0]) == "flag{canary}"


def test_verify_repeat_and_flag_overrides(tmp_path, monkeypatch, capsys):
    root = _container(tmp_path)
    calls = []

    def fake_verify(_root, **kwargs):
        calls.append(kwargs)
        return None

    monkeypatch.setattr("hg.cli.commands.challenge.verify_challenge", fake_verify)
    main([
        "challenge", "verify", "--path", str(root),
        "--repeat", "3", "--flag", "flag=flag{canary}",
    ])
    out = capsys.readouterr().out
    assert len(calls) == 3
    assert all(call["contents"] is not None for call in calls)
    assert "verified 3/3" in out

    with pytest.raises(SystemExit) as exc:
        main(["challenge", "verify", "--path", str(root), "--repeat", "0"])
    assert exc.value.code == 1
    assert "at least 1" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "verify", "--path", str(root), "--keep", "--repeat", "2"])
    assert exc.value.code == 1
    assert "--keep cannot be used with --repeat" in capsys.readouterr().err


def test_verify_repeat_reports_which_run_failed(tmp_path, monkeypatch, capsys):
    root = _container(tmp_path)
    calls = 0

    def fake_verify(_root, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ToolError("solver did not produce the flag")

    monkeypatch.setattr("hg.cli.commands.challenge.verify_challenge", fake_verify)
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "verify", "--path", str(root), "--repeat", "3"])
    assert exc.value.code == 1
    assert "run 2/3 failed: solver did not produce the flag" in capsys.readouterr().err


## env ---------------------------------------------------------------------------------------------
def test_env_prints_only_challenge_variables(tmp_path, monkeypatch, capsys):
    root = _container(tmp_path)
    _record(root)
    monkeypatch.setattr("hg.solve._docker_cat", lambda _c, _p: "flag{live}")

    main(["challenge", "env", "--path", str(root)])
    out = capsys.readouterr().out
    assert "CHALLENGE_HOST" in out
    assert "CHALLENGE_CONNECTION" in out
    assert "CHALLENGE_FLAG_FLAG" in out
    assert "flag{live}" in out
    assert "PATH" not in out

    main(["challenge", "env", "--json", "--path", str(root)])
    values = json.loads(capsys.readouterr().out)
    assert values["CHALLENGE_HOST"] == "127.0.0.1"
    assert values["CHALLENGE_PORT"] == "32780"
    assert values["CHALLENGE_CONNECTION"] == "http://127.0.0.1:32780"
    assert values["CHALLENGE_FLAG_FLAG"] == "flag{live}"
    assert all(key.startswith("CHALLENGE_") for key in values)


def test_env_uses_the_same_plan_as_solve(tmp_path, monkeypatch):
    root = _container(tmp_path)
    _record(root)
    seen = {}
    real_plan_solve = __import__("hg.solve", fromlist=["plan_solve"]).plan_solve

    def spy(root, **kwargs):
        result = real_plan_solve(root, **kwargs)
        seen.update(result.env)
        return result

    monkeypatch.setattr("hg.solve._docker_cat", lambda _c, _p: "flag{live}")
    monkeypatch.setattr("hg.cli.commands.challenge.plan_solve", spy)
    main(["challenge", "env", "--path", str(root)])
    assert seen["CHALLENGE_FLAG_FLAG"] == "flag{live}"


def test_env_refuses_a_static_challenge(tmp_path, capsys):
    root = _static(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "env", "--path", str(root)])
    assert exc.value.code == 1
    assert "no runtime graph" in capsys.readouterr().err


## exec --------------------------------------------------------------------------------------------
def test_exec_resolves_member_and_runs_a_command(tmp_path, monkeypatch):
    root = _container(tmp_path)
    _record(root)
    seen = []

    def fake_run(argv, **kwargs):
        seen.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr("hg.cli.commands.challenge.subprocess.run", fake_run)
    main(["challenge", "exec", "--path", str(root), "web", "--", "ls", "-la", "/app"])
    assert seen[-1][0] == ["docker", "exec", "-it", "hg-web-xss-01-web", "ls", "-la", "/app"]
    assert "check" in seen[-1][1]

    main(["challenge", "exec", "--path", str(root), "web"])
    assert seen[-1][0] == ["docker", "exec", "-it", "hg-web-xss-01-web", "sh"]

    main(["challenge", "exec", "--path", str(root), "--no-tty", "web", "--", "id"])
    assert seen[-1][0] == ["docker", "exec", "hg-web-xss-01-web", "id"]

    # With just one container the member can be omitted for an interactive shell.
    main(["challenge", "exec", "--path", str(root)])
    assert seen[-1][0] == ["docker", "exec", "-it", "hg-web-xss-01-web", "sh"]


def test_exec_rejects_unknown_member_and_static_challenges(tmp_path, monkeypatch, capsys):
    root = _container(tmp_path)
    _record(root)
    monkeypatch.setattr(
        "hg.cli.commands.challenge.subprocess.run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0),
    )
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "exec", "--path", str(root), "db", "--", "sh"])
    assert exc.value.code == 1
    assert "not part of this challenge" in capsys.readouterr().err

    static = _static(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "exec", "--path", str(static), "web", "--", "sh"])
    assert exc.value.code == 1
    assert "no containers" in capsys.readouterr().err


def test_exec_propagates_the_container_command_status(tmp_path, monkeypatch):
    root = _container(tmp_path)
    _record(root)
    monkeypatch.setattr(
        "hg.cli.commands.challenge.subprocess.run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 7),
    )
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "exec", "--path", str(root), "web", "--", "false"])
    assert exc.value.code == 7


def test_exec_completes_recorded_member_names(tmp_path):
    root = _container(tmp_path)
    _record(root)
    parser = build_parser()
    assert candidates(parser, ["hg", "challenge", "exec", "--path", str(root)], "") == ["web"]
    assert candidates(parser, ["hg", "challenge", "exec", "--path", str(root)], "we") == ["web"]
    # Nothing is completed inside the container command after `--`.
    assert candidates(parser, ["hg", "challenge", "exec", "--path", str(root), "web", "--", "ls"], "") == []


def test_env_and_exec_are_not_confused_with_logs(tmp_path, capsys):
    """The new commands have their own help examples and summaries."""
    for command, expected in [
        ("env", "Show the CHALLENGE_* environment"),
        ("exec", "Run a command or open a shell"),
    ]:
        with pytest.raises(SystemExit) as exc:
            main(["challenge", command, "--help"])
        assert exc.value.code == 0
        assert expected in capsys.readouterr().out
