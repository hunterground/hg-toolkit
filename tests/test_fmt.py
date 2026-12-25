"""
    HunterGround Toolkit
    Tests for manifest normalization and lint warnings on the CLI
"""

from hg.cli         import main
from hg.errors      import ToolError
from hg.fmt         import format_manifest, require_formatted
from hg.lint        import check_challenge
from hg.scaffold    import create_challenge
import json
import pytest
import yaml


def _static(tmp_path):
    return create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )


def _path(root):
    return root / "challenge.yaml"


def test_fmt_normalizes_a_comment_free_manifest_idempotently(tmp_path):
    root = _static(tmp_path)
    path = _path(root)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_bytes(
        ("apiVersion: hg.challenge/v1\r\nkind: Challenge   \r\n\r\n" + yaml.safe_dump(data, sort_keys=False)).encode()
    )

    result = format_manifest(root)
    assert result.changed is True
    assert "\r" not in result.text
    assert result.text.endswith("\n")
    assert yaml.safe_load(result.text) == data
    assert format_manifest(root).changed is False


def test_fmt_check_reports_without_writing(tmp_path):
    root = _static(tmp_path)
    path = _path(root)
    text = path.read_text(encoding="utf-8")
    path.write_bytes((text.rstrip("\n") + "\r\n").encode())
    before = path.read_bytes()

    with pytest.raises(ToolError, match="not formatted"):
        require_formatted(root)
    assert path.read_bytes() == before

    format_manifest(root)
    require_formatted(root)


def test_fmt_preserves_comments_and_fixes_trailing_spaces(tmp_path):
    root = _static(tmp_path)
    path = _path(root)
    text = "# Authoring notes\r\n" + path.read_text(encoding="utf-8").replace(
        "title: forensic-note-01",
        "title: forensic-note-01   # inline",
        1,
    )
    path.write_bytes(text.encode())

    result = format_manifest(root)
    assert result.changed is True
    assert "# Authoring notes\n" in result.text
    assert "# inline\n" in result.text
    assert "\r" not in result.text
    assert not any(line.endswith("   ") for line in result.text.splitlines())


def test_fmt_keeps_significant_whitespace_in_block_scalars(tmp_path):
    root = _static(tmp_path)
    path = _path(root)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["metadata"]["description"] = "line one  \nline two  \n"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    result = format_manifest(root)
    assert yaml.safe_load(result.text) == data


def test_fmt_refuses_an_invalid_manifest(tmp_path):
    root = _static(tmp_path)
    _path(root).write_text("apiVersion: hg.challenge/v1\n", encoding="utf-8")

    with pytest.raises(ToolError):
        format_manifest(root)
    assert _path(root).read_text(encoding="utf-8") == "apiVersion: hg.challenge/v1\n"


def test_fmt_command_formats_and_checks(tmp_path, capsys):
    root = _static(tmp_path)
    path = _path(root)
    path.write_bytes(path.read_bytes() + b"\r\n")

    with pytest.raises(SystemExit) as exc:
        main(["challenge", "fmt", "--check", "--path", str(root)])
    assert exc.value.code == 1
    assert "not formatted" in capsys.readouterr().err

    main(["challenge", "fmt", "--path", str(root)])
    assert "formatted" in capsys.readouterr().out
    main(["challenge", "fmt", "--check", "--path", str(root)])
    assert "is formatted" in capsys.readouterr().out


def test_lint_json_reports_errors_and_warnings(tmp_path, capsys):
    root = _static(tmp_path)
    (root / "private" / "solve.sh").chmod(0o644)

    main(["challenge", "lint", "--json", "--path", str(root)])
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["errors"] == []
    assert any("not executable" in w for w in report["warnings"])

    (root / "private" / "solve.sh").unlink()
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "lint", "--json", "--path", str(root)])
    assert exc.value.code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert report["errors"] == ["scripts.test is missing"]
    assert report["warnings"]


def test_lint_prints_warnings_on_stderr_and_succeeds(tmp_path, capsys):
    root = _static(tmp_path)
    (root / "private" / "solve.sh").chmod(0o644)

    main(["challenge", "lint", "--path", str(root)])
    captured = capsys.readouterr()
    assert "lint passed" in captured.out
    assert "not executable" in captured.err
    assert check_challenge(root).errors == ()
