"""
A decision skeleton written when a conversion stops for review.

The accepted record is decision.json. This file is decision.draft.json.
Blank values are not answers. An existing value the operator set is kept.
"""

from pathlib            import Path
from hg.convert.finding import annotate
from hg.convert.state   import read_json, write_json


DRAFT_NAME = "decision.draft.json"

_KEY = {
    "builder-base":          "base",
    "no-base":               "base",
    "multiple-bases":        "base",
    "multiple-builders":     "builder",
    "multiple-candidates":   "candidate",
    "category":              "category",
    "handout":               "handout",
    "player":                "player",
    "runtime-version":       "version",
    "slug-taken":            "slug",
    "platform-unknown":      "platform",
    "contest-id":            "contest",
    "contest-type":          "type",
    "contest-participation": "participation",
}


## Helper Functions ------------------------------------------------------------
def draft_path(directory: Path) -> Path:
    return directory / DRAFT_NAME


def _blank(value: object) -> bool:
    return value is None or value == ""


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    return read_json(path)


def _merge_sidecars(existing: object, fresh: object) -> list[dict]:
    """Keep a digest the operator already set. Add a service that is still open."""
    by_name: dict[str, dict] = {}
    order:   list[str]       = []
    items = []
    if isinstance(existing, list):
        items.extend(existing)
    if isinstance(fresh, list):
        items.extend(fresh)

    for item in items:
        if not isinstance(item, dict):
            continue

        name = item.get("name") or ""
        if not isinstance(name, str) or not name:
            continue
        if name not in by_name:
            order.append(name)
            by_name[name] = {"name": name, "digest": ""}

        digest = item.get("digest") or ""
        if isinstance(digest, str) and digest:
            by_name[name]["digest"] = digest
    return [by_name[name] for name in order]


def _merge(existing: dict, fresh: dict) -> dict:
    """Operator values win. A blank is filled only when the key is still open."""
    merged = dict(existing)
    for key, value in fresh.items():
        if key == "sidecars":
            merged["sidecars"] = _merge_sidecars(merged.get("sidecars"), value)
            continue

        if key == "challenges":
            continue

        if key not in merged or _blank(merged.get(key)):
            merged[key] = value
    return merged


def skeleton(findings: list[dict]) -> dict:
    """Keys a decision can close. Each one starts unanswered."""
    body:     dict       = {}
    sidecars: list[dict] = []
    for item in findings:
        if not isinstance(item, dict):
            continue

        annotate(item)
        if item.get("disposition") == "stop":
            continue

        code = item.get("code")
        if code == "contest-schedule":
            body.setdefault("startsAt", "")
            body.setdefault("endsAt", "")
            continue
        if code == "alpine-packages":
            if not item.get("opaque"):
                body.setdefault("packages", None)
            continue
        if code == "unpinned-sidecar":
            name = item.get("service") or ""
            if isinstance(name, str) and name:
                sidecars.append({"name": name, "digest": ""})
            continue

        key = _KEY.get(code) if isinstance(code, str) else None
        if key:
            body.setdefault(key, "")
    if sidecars:
        body["sidecars"] = sidecars
    return body


def _strip_sidecars(value: object) -> list:
    if not isinstance(value, list):
        return []

    kept = []
    for item in value:
        if isinstance(item, str) and item:
            kept.append(item)
            continue
        if isinstance(item, dict) and item.get("digest"):
            kept.append(item)
    return kept


def _strip_object(data: dict) -> dict:
    """Drop blanks. An empty package list is an answer and stays."""
    cleaned = {}
    for key, value in data.items():
        if key == "sidecars":
            sidecars = _strip_sidecars(value)
            if sidecars:
                cleaned["sidecars"] = sidecars
            continue
        if key == "packages":
            if value is None:
                continue
            cleaned["packages"] = value
            continue
        if _blank(value):
            continue
        cleaned[key] = value
    return cleaned


## Main Functions --------------------------------------------------------------
def save_draft(directory: Path, findings: list[dict]) -> Path:
    """Write the skeleton. A value already in the file is left as the operator set it."""
    path = draft_path(directory)
    write_json(path, _merge(_read(path), skeleton(findings)))
    return path


def save_contest_draft(directory: Path, findings: list[dict], reviews: list[dict]) -> Path:
    """Contest keys, plus one challenges object for each challenge still in review."""
    path     = draft_path(directory)
    merged   = _merge(_read(path), skeleton(findings))
    previous = merged.get("challenges") if isinstance(merged.get("challenges"), dict) else {}
    kept: dict = {}
    for item in reviews:
        if not isinstance(item, dict):
            continue

        run_id = str(item.get("id") or "")
        if not run_id:
            continue

        prior = previous.get(run_id) if isinstance(previous.get(run_id), dict) else {}
        kept[run_id] = _merge(prior, skeleton(item.get("findings") or []))

    if kept:
        merged["challenges"] = kept
    else:
        merged.pop("challenges", None)

    write_json(path, merged)
    return path


def load_draft(path: Path) -> dict | None:
    """The draft with blanks removed. None when the file is missing or nothing was answered."""
    if not path.is_file():
        return None

    data    = read_json(path)
    cleaned = _strip_object({key: value for key, value in data.items() if key != "challenges"})
    raw     = data.get("challenges")
    if isinstance(raw, dict):
        challenges = {}
        for run_id, body in raw.items():
            if not isinstance(body, dict):
                continue

            inner = _strip_object(body)
            if inner:
                challenges[str(run_id)] = inner
        if challenges:
            cleaned["challenges"] = challenges
    return cleaned or None
