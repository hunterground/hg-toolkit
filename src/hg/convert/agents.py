"""Write the conversion contract into a directory the agent will open."""

from importlib.resources    import files
from pathlib                import Path
from hg.errors              import fail


_KINDS = {"challenge", "contest"}


def agents_text(kind: str) -> str:
    if kind not in _KINDS:
        fail(f"unknown agents contract: {kind}")
    return (files("hg") / "templates" / "agents" / f"{kind}.md").read_text(encoding="utf-8")


def write_agents(directory: Path, *, kind: str) -> None:
    """Write AGENTS.md when the directory does not already have one."""
    path = directory / "AGENTS.md"
    if path.exists():
        return

    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(agents_text(kind), encoding="utf-8")
