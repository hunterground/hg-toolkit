"""Release identity and metadata for the HunterGround Toolkit.

``__version__`` is a plain literal so setuptools can read it statically from
``pyproject.toml`` without importing the package during a wheel build.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib    import Path
import importlib.metadata
import platform
import subprocess
import sys


PROG         = "hg"
DISPLAY_NAME = "HunterGround Toolkit"
SUMMARY      = "Author, run, and publish HunterGround challenges and contests."
HOMEPAGE     = "https://hunterground.io"
DISTRIBUTION = "hg-toolkit"

__version__   = "0.2.0"
RELEASE_NAME  = "Authoring Loop"
RELEASE_DATE  = "2026-12-25"


@dataclass(frozen=True)
class ReleaseInfo:
    """Human- and machine-readable facts about this toolkit build."""

    name:      str
    prog:      str
    version:   str
    release:   str
    date:      str
    python:    str
    platform:  str
    commit:    str | None
    homepage:  str


def _git_commit() -> str | None:
    """Best-effort short commit hash; absent in a wheel or tarball install."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check    = False,
            capture_output = True,
            text     = True,
            timeout  = 2,
            cwd      = Path(__file__).resolve().parent,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip() if result.returncode == 0 else ""
    return commit or None


def release_info(*, include_commit: bool = False) -> ReleaseInfo:
    """Collect release metadata for ``hg version`` and ``hg doctor``."""
    return ReleaseInfo(
        name     = DISPLAY_NAME,
        prog     = PROG,
        version  = __version__,
        release  = RELEASE_NAME,
        date     = RELEASE_DATE,
        python   = platform.python_version(),
        platform = f"{platform.system().lower()} {platform.machine()}",
        commit   = _git_commit() if include_commit else None,
        homepage = HOMEPAGE,
    )


def release_dict(*, include_commit: bool = False) -> dict[str, object]:
    return asdict(release_info(include_commit=include_commit))


def release_banner(info: ReleaseInfo | None = None) -> str:
    """A friendly one-screen summary of what ``hg`` is and what is installed."""
    info = info or release_info(include_commit=True)
    lines = [
        f"{info.name} ({info.prog}) {info.version} - {info.release} ({info.date})",
        f"Python {info.python} | {info.platform}" + (f" | commit {info.commit}" if info.commit else ""),
        f"Docs: {info.homepage}",
    ]
    return "\n".join(lines)


def installed_version() -> str | None:
    """The version recorded by the package manager, when installed as a wheel."""
    try:
        return importlib.metadata.version(DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        return None
