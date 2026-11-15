"""The skill installer links the canonical skills into agent directories."""

from pathlib import Path
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
NAMES = ("hg-challenge", "hg-contest", "hg-convert", "hg-contest-convert")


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
