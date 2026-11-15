"""Decide which catalog tag a PHP upstream image should use."""

from pathlib    import Path
from hg.catalog import Base
import json
import re


_SKIP = {".git", ".hg", "build", "dist", "node_modules", "vendor"}
_PHP  = {".php", ".phtml", ".inc"}
_META = {"php.ini", ".user.ini", ".htaccess"}
_TEXT = 200_000
_RELEASE = re.compile(r"(\d+(?:\.\d+)?)")
_LOCKS = (
    ("create_function",        re.compile(r"\bcreate_function\s*\(")),
    ("each",                   re.compile(r"\beach\s*\(")),
    ("money_format",           re.compile(r"\bmoney_format\s*\(")),
    ("mbstring.func_overload", re.compile(r"mbstring\.func_overload")),
    ("assert-string",          re.compile(r"""\bassert\s*\(\s*(['"])""")),
)
_BELOW_EIGHT = (
    re.compile(r"<8(\.0)?(\D|$)"),
    re.compile(r"[\^~][57](\.|$|\|)"),
    re.compile(r"(^|\|)[57](\.\d+){0,2}(\.\*)?($|\|)"),
)


## Helper Functions ------------------------------------------------------------
def _php_family(image: str) -> bool:
    return image.split(":")[0].split("/")[-1] == "php"


def catalog_tag(base: Base, version: str) -> str:
    """The image tag conversion writes. An empty version keeps :latest."""
    if version and version != "latest":
        return f"{base.name}:{version}"
    return base.image


def php_release(image: str) -> str | None:
    """The major.minor of a php image tag. php:7.2.34-apache is 7.2."""
    if not _php_family(image):
        return None

    tag = image.rpartition(":")[2]
    match = _RELEASE.match(tag)
    if match is None:
        return None
    return match.group(1)


def _below_php8(constraint: str) -> bool:
    text = "".join(constraint.split())
    return any(pattern.search(text) for pattern in _BELOW_EIGHT)


def _composer_constraint(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""

    found: list[str] = []
    require = data.get("require")
    if isinstance(require, dict) and isinstance(require.get("php"), str):
        found.append(require["php"])
    config = data.get("config")
    if isinstance(config, dict):
        platform = config.get("platform")
        if isinstance(platform, dict) and isinstance(platform.get("php"), str):
            found.append(platform["php"])
    for item in found:
        if _below_php8(item):
            return item
    return ""


def _read(path: Path) -> str:
    if path.stat().st_size > _TEXT:
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _scan(context: Path) -> tuple[list[dict], str, str]:
    locks: list[dict] = []
    constraint = ""
    constraint_file = ""
    if not context.is_dir():
        return locks, constraint, constraint_file

    for path in context.rglob("*"):
        if not path.is_file():
            continue
        if any(part in _SKIP for part in path.relative_to(context).parts):
            continue

        relative = path.relative_to(context).as_posix()
        if path.name == "composer.json":
            found = _composer_constraint(path)
            if found and not constraint:
                constraint = found
                constraint_file = relative
            continue

        if path.suffix.lower() not in _PHP and path.name not in _META:
            continue

        text = _read(path)
        if not text:
            continue
        for name, pattern in _LOCKS:
            if pattern.search(text) is None:
                continue
            locks.append({"kind": "source", "file": relative, "signal": name})
    return locks, constraint, constraint_file


def _with_service(finding: dict, service: str) -> dict:
    if service:
        finding["service"] = service
    return finding


## Main Functions --------------------------------------------------------------
def resolve_php_version(context: Path, upstream: str, base: Base, *, service: str = "") -> dict:
    """
    The catalog tag for this PHP upstream.

    version is empty when the catalog default is used. open is true when the
    agent still has to choose between latest and the upstream release.
    """
    empty = {"version": "", "open": False, "findings": []}
    if not base.versions or not _php_family(upstream):
        return empty

    release = php_release(upstream) or ""
    locks, constraint, constraint_file = _scan(context)
    if locks:
        names = ", ".join(dict.fromkeys(item["signal"] for item in locks))
        pinned = release or "the catalog default"
        finding = {
            "code":     "runtime-locked",
            "message":  f"{upstream} stays on {pinned} because the source uses {names}",
            "evidence": locks,
        }
        if release:
            finding["version"] = release
        return {
            "version": release,
            "open":    False,
            "findings": [_with_service(finding, service)],
        }

    if constraint and release:
        return {
            "version": "",
            "open":    True,
            "findings": [_with_service({
                "code":     "runtime-version",
                "message":  f"{upstream} declares {constraint} and no version-specific construct was found",
                "choices":  ["latest", release],
                "evidence": [{"kind": "dependency", "file": constraint_file, "signal": constraint}],
            }, service)],
        }

    return {
        "version": "",
        "open":    False,
        "findings": [_with_service({
            "code":     "runtime-default",
            "message":  f"no version lock was found for {upstream}; the catalog default is used",
            "upstream": upstream,
        }, service)],
    }
