"""
Repair the script hygiene warnings reported by `hg challenge lint`.

`fmt` normalizes challenge.yaml; `fix` handles the three advisory warnings on
scripts declared in `spec.scripts`: missing executable bit, CRLF line endings,
and a missing `#!` shebang. All three repairs are deterministic and safe, so
`hg challenge lint --fix` can apply them without changing a challenge's meaning.
"""

from dataclasses        import dataclass
from pathlib            import Path
from hg.lint            import _relative_inside, require_lint


SHEBANG = b"#!/bin/sh\n"


@dataclass(frozen=True)
class FixResult:
    """The repairs applied (or needed), one description per script."""

    changed: bool
    fixed:   tuple[str, ...]


def _script_paths(root: Path) -> list[tuple[str, Path]]:
    data = require_lint(root)
    scripts = data.get("spec", {}).get("scripts")
    if not isinstance(scripts, dict):
        return []

    found: list[tuple[str, Path]] = []
    for key in ("test", "build"):
        raw = scripts.get(key)
        if not isinstance(raw, str) or not raw:
            continue
        path = _relative_inside(root, raw)
        if path is not None and path.is_file():
            found.append((f"scripts.{key} ({raw})", path))
    return found


def fix_challenge(root: Path, *, check: bool = False) -> FixResult:
    """
    Fix script permissions, line endings, and shebangs in place.

    With `check=True` nothing is written and `fixed` reports what would change.
    An invalid manifest is never touched.
    """
    fixed: list[str] = []
    for label, path in _script_paths(root):
        notes: list[str] = []
        data = path.read_bytes()
        normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        if normalized != data:
            notes.append("LF line endings")
        if not normalized.split(b"\n", 1)[0].startswith(b"#!"):
            normalized = SHEBANG + normalized
            notes.append("shebang")

        mode = path.stat().st_mode
        if not mode & 0o111:
            notes.append("executable bit")

        if not notes:
            continue
        if not check:
            if normalized != data:
                path.write_bytes(normalized)
            if not mode & 0o111:
                path.chmod(mode | 0o111)
        fixed.append(f"{label}: {', '.join(notes)}")
    return FixResult(bool(fixed), tuple(fixed))
