"""Platform slugs. A contest prefix is the proposal; the library is the check."""

from urllib.parse       import quote
from hg.api             import NotFound, Session
from hg.catalog         import ID_RE
from hg.errors          import ToolError, fail
from hg.convert.state   import slugs_path
import json
import os
import re


PART_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")


## Helper Functions ------------------------------------------------------------
def _save_library(library: dict, env: dict | None) -> None:
    path = slugs_path(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(library, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


## Main Functions --------------------------------------------------------------
def slug_part(value: str) -> str:
    text = value.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    if not text:
        fail(f"cannot make a slug from {value!r}")
    if not text[0].isalpha():
        text = f"c-{text}"
    if not PART_RE.fullmatch(text):
        fail(f"cannot make a slug from {value!r}")
    return text


def propose_slug(challenge: str, contest: str | None) -> tuple[str, bool]:
    """Return the platform slug and whether the challenge part was cut to fit 64."""
    challenge_part = slug_part(challenge)
    if not contest:
        if not ID_RE.fullmatch(challenge_part):
            fail(f"challenge slug {challenge_part!r} must match the platform id rule")
        return challenge_part, False

    contest_part = slug_part(contest)
    if len(contest_part) > 62:
        fail(f"contest slug {contest_part!r} leaves no room for a challenge name")

    joined = f"{contest_part}-{challenge_part}"
    if len(joined) <= 64 and ID_RE.fullmatch(joined):
        return joined, False

    room = 64 - len(contest_part) - 1
    cut = challenge_part[:room].rstrip("-")
    if not cut:
        fail(f"contest slug {contest_part!r} leaves no room for a challenge name")
    slug = f"{contest_part}-{cut}"
    if not ID_RE.fullmatch(slug):
        fail(f"proposed slug {slug!r} is not a platform id")
    return slug, True


def load_library(env: dict | None = None) -> dict:
    path = slugs_path(env)
    if not path.is_file():
        return {}

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        fail(f"{path} must be a JSON object")
    return data


def next_free(slug: str, taken: set[str]) -> str:
    if slug not in taken and ID_RE.fullmatch(slug):
        return slug

    for number in range(2, 100):
        suffix = f"-{number}"
        stem = slug
        if len(stem) + len(suffix) > 64:
            stem = stem[: 64 - len(suffix)].rstrip("-")

        candidate = f"{stem}{suffix}"
        if candidate not in taken and ID_RE.fullmatch(candidate):
            return candidate
    fail(f"no free slug near {slug!r}")
    return ""


def default_platform_lookup(slug: str) -> str:
    """Return free, taken, or unknown. Unknown means the platform was not checked."""
    try:
        session = Session.open()
        client = session.client()
    except ToolError:
        return "unknown"

    encoded = quote(slug, safe="")
    try:
        client.request("GET", f"/api/v1/admin/challenges/{encoded}")
    except NotFound:
        return "free"
    except ToolError:
        return "unknown"
    return "taken"


def record_slug(
    slug:           str,
    *,
    contest:        str     | None,
    challenge:      str,
    origin:         str,
    run_id:         str,
    platform:       str,
    env:            dict    | None = None,
) -> None:
    library = load_library(env)
    current = library.get(slug)
    if isinstance(current, dict) and current.get("run_id") != run_id:
        fail(f"slug {slug} is already recorded")

    library[slug] = {
        "challenge": challenge,
        "contest":   contest or "",
        "origin":    origin,
        "platform":  platform,
        "run_id":    run_id,
    }
    _save_library(library, env)


def reserved(env: dict | None = None) -> set[str]:
    return set(load_library(env))
