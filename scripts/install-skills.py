#!/usr/bin/env python3
"""Link skills/<name> into an agent's skill directory."""

from pathlib import Path
import argparse
import os
import shutil
import sys


TOOLS = {
    "cursor":   ".cursor/skills",
    "claude":   ".claude/skills",
    "codex":    ".codex/skills",
    "agents":   ".agents/skills",
    "opencode": ".config/opencode/skills",
}

# OpenCode reads skills from the user config directory, not the project tree.
USER_TOOLS = {"opencode"}


## Helper Functions ------------------------------------------------------------
def _skills(project: Path) -> list[Path]:
    root = project / "skills"
    if not root.is_dir():
        sys.stderr.write(f"no skills directory: {root}\n")
        return []
    found = [path for path in sorted(root.iterdir()) if path.is_dir() and (path / "SKILL.md").is_file()]
    if not found:
        sys.stderr.write(f"no skills in {root}\n")
    return found


def _destination(project: Path, tool: str, scope: str) -> Path:
    relative = Path(TOOLS[tool])
    if scope == "user" or tool in USER_TOOLS:
        return Path.home() / relative
    return project / relative


def _place(source: Path, dest: Path, *, copy: bool, force: bool) -> str | None:
    """Link or copy one skill. Return an error message when the destination is occupied."""
    if dest.is_symlink():
        dest.unlink()
    elif dest.exists():
        if not force:
            return f"refusing to replace {dest}"
        if dest.is_dir():
            shutil.rmtree(dest)
        else:
            dest.unlink()

    dest.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        shutil.copytree(source, dest)
        return None

    dest.symlink_to(Path(os.path.relpath(source, dest.parent)))
    return None


## Main Function ---------------------------------------------------------------
def install(project: Path, tools: list[str], *, scope: str, copy: bool, force: bool) -> int:
    skills = _skills(project)
    if not skills:
        return 1

    for tool in tools:
        root = _destination(project, tool, scope)
        for source in skills:
            message = _place(source, root / source.name, copy=copy, force=force)
            if message:
                sys.stderr.write(message + "\n")
                return 1
            print(f"{root / source.name} -> {source}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install skills/<name> for an agent.")
    parser.add_argument("--tool",   default="cursor",   choices=[*TOOLS, "all"])
    parser.add_argument("--scope",  default="project",  choices=["project", "user"])
    parser.add_argument("--copy",                       action="store_true", help="copy each skill instead of linking it")
    parser.add_argument("--force",                      action="store_true", help="replace a real directory at the destination")
    parser.add_argument("--project",                    type=Path,           help="repository that contains skills/. Defaults to this repo")
    args = parser.parse_args(argv)

    project = (args.project or Path(__file__).resolve().parents[1]).expanduser().resolve()
    tools = list(TOOLS) if args.tool == "all" else [args.tool]
    return install(project, tools, scope=args.scope, copy=args.copy, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
