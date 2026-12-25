"""
Normalize challenge.yaml formatting without changing its meaning.

Comment-free manifests are re-emitted with the same canonical PyYAML dump that
`hg challenge scaffold` writes. Manifests containing `#` are normalized
surgically so comments and significant whitespace in block scalars are kept.
"""

from dataclasses        import dataclass
from pathlib            import Path
from hg.errors          import ToolError
from hg.lint            import MANIFEST_NAME, require_lint
import yaml


@dataclass(frozen=True)
class FormatResult:
    """Whether writing was needed, and the normalized manifest text."""

    changed: bool
    text:    str


def _same_yaml(text: str, data: object) -> bool:
    try:
        return yaml.safe_load(text) == data
    except yaml.YAMLError:
        return False


def normalize_manifest_text(text: str, data: object) -> str:
    """Return canonical YAML for `data` when safe, else minimal whitespace fixes."""
    if "#" not in text:
        canonical = yaml.safe_dump(data, sort_keys=False, default_flow_style=False)
        if _same_yaml(canonical, data):
            return canonical

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    stripped = [line.rstrip(" \t") for line in lines]
    while stripped and stripped[-1] == "":
        stripped.pop()
    normalized = "\n".join([*stripped, ""]) if stripped else ""
    if _same_yaml(normalized, data):
        return normalized

    # Trailing spaces are significant in a block scalar; only fix line endings.
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join([*lines, ""]) if lines else ""


def format_manifest(root: Path, *, check: bool = False) -> FormatResult:
    """
    Validate and normalize challenge.yaml in place.

    With `check=True` the file is left untouched; `changed` reports whether it
    would be rewritten. An invalid manifest never gets formatted.
    """
    data = require_lint(root)
    path = root / MANIFEST_NAME
    # Read bytes so CRLF endings are seen before Python's universal-newline
    # translation turns them into LF.
    text = path.read_bytes().decode("utf-8")
    normalized = normalize_manifest_text(text, data)
    changed = normalized != text
    if changed and not check:
        path.write_bytes(normalized.encode("utf-8"))
    return FormatResult(changed, normalized)


def require_formatted(root: Path) -> None:
    """Raise ToolError when challenge.yaml is not in normalized form."""
    if format_manifest(root, check=True).changed:
        raise ToolError(f"{MANIFEST_NAME} is not formatted; run hg challenge fmt")
