"""The skill installer links the canonical skills into agent directories."""

from pathlib import Path
import contextlib
import importlib.util
import io
import re

import yaml

from hg.cli import build_parser


ROOT = Path(__file__).resolve().parents[1]
NAMES = ("hg-challenge", "hg-contest", "hg-convert", "hg-contest-convert", "hg-solve")


def _installer():
    path = ROOT / "scripts" / "install-skills.py"
    spec = importlib.util.spec_from_file_location("install_skills", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    for name in NAMES:
        skill = project / "skills" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
    return project


def test_install_links_cursor_and_all(tmp_path: Path, monkeypatch):
    project = _project(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    install = _installer().main
    assert install(["--project", str(project), "--tool", "cursor"]) == 0
    link = project / ".cursor" / "skills" / "hg-challenge"
    assert link.is_symlink()
    assert link.resolve() == (project / "skills" / "hg-challenge").resolve()

    assert install(["--project", str(project), "--tool", "cursor"]) == 0
    assert link.is_symlink()
    assert link.resolve() == (project / "skills" / "hg-challenge").resolve()

    assert install(["--project", str(project), "--tool", "all"]) == 0
    for folder in (".cursor/skills", ".claude/skills", ".codex/skills", ".agents/skills"):
        for name in NAMES:
            installed = project / folder / name
            assert installed.is_symlink()
            assert installed.resolve() == (project / "skills" / name).resolve()
    for name in NAMES:
        installed = home / ".config" / "opencode" / "skills" / name
        assert installed.is_symlink()
        assert installed.resolve() == (project / "skills" / name).resolve()


def test_install_opencode_uses_user_config(tmp_path: Path, monkeypatch):
    project = _project(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    install = _installer().main
    assert install(["--project", str(project), "--tool", "opencode", "--scope", "project"]) == 0
    link = home / ".config" / "opencode" / "skills" / "hg-challenge"
    assert link.is_symlink()
    assert link.resolve() == (project / "skills" / "hg-challenge").resolve()
    assert not (project / ".config").exists()


## Canonical skills -------------------------------------------------------------------------------
def _canonical() -> list[Path]:
    return sorted(path for path in (ROOT / "skills").iterdir() if (path / "SKILL.md").is_file())


def test_installer_discovers_every_canonical_skill():
    assert {path.name for path in _canonical()} == set(NAMES)
    assert [path.name for path in _installer()._skills(ROOT)] == [path.name for path in _canonical()]


def test_skill_frontmatter_is_valid_yaml():
    for path in _canonical():
        text = (path / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith("---\n"), path.name
        frontmatter = text.split("---\n", 2)[1]
        data = yaml.safe_load(frontmatter)
        assert isinstance(data, dict), path.name
        assert data.get("name") == path.name, path.name
        assert isinstance(data.get("description"), str) and data["description"].strip(), path.name


def _shell_hg_commands(text: str):
    lines = text.splitlines()
    in_shell = False
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            in_shell = line[3:].strip() in ("sh", "shell", "bash")
            index += 1
            continue
        if in_shell and re.match(r"^\s*hg\s", line):
            start = index + 1
            command = line.strip()
            while command.endswith("\\") and index + 1 < len(lines):
                index += 1
                command = command[:-1].strip() + " " + lines[index].strip()
            tokens = [re.sub(r"<[^>]*>", "10", token) for token in command.split()[1:]]
            yield start, command, tokens
        index += 1


def test_skill_examples_use_valid_cli_commands():
    parser = build_parser()
    checked = 0
    for path in _canonical():
        text = (path / "SKILL.md").read_text(encoding="utf-8")
        for line_no, command, tokens in _shell_hg_commands(text):
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                try:
                    parser.parse_args(tokens)
                except SystemExit as exc:
                    raise AssertionError(
                        f"{path.name}:{line_no}: {command}\n{errors.getvalue().strip()}"
                    ) from exc
            checked += 1
    assert checked >= 40
