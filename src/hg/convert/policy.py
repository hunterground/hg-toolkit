"""Authoritative checks on an accepted plan. Advisors cannot override these."""

from pathlib            import Path
from hg.catalog         import CATEGORIES, find_base
from hg.errors          import ToolError, fail, review
from hg.convert.rewrite import alpine_finding, debian_packages, flag_in_source, php_major
from hg.convert.slugs   import load_library, next_free
import re


ALLOWED_DECISION_KEYS = {
    "author",
    "base",
    "candidate",
    "category",
    "description",
    "entry",
    "flag",
    "install",
    "packages",
    "platform",
    "player",
    "sidecars",
    "slug",
    "solver",
    "title",
}
FORBIDDEN_KEYS = {"entrypoint", "from", "user"}
_NO_ANSWER = {
    "flag-format",
    "flag-in-source",
    "host-mount",
    "no-candidate",
    "unsupported-runtime",
}
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


## Helper Functions ----------------------------------------------------------------------------------------------
def _choice(finding: dict, decision: dict, key: str) -> bool:
    """True when the decision sets key, and the value is one of the finding's choices."""
    if key not in decision:
        return False

    choices = finding.get("choices")
    if not isinstance(choices, list) or not choices:
        return True
    return decision[key] in choices


def _coerce_sidecars(value: object) -> list[dict]:
    """Normalize sidecar pins to objects. A string is service@sha256:<64 hex>."""
    if not isinstance(value, list):
        fail("sidecars must be a list")

    chosen: list[dict] = []
    for item in value:
        if isinstance(item, str):
            name, sep, digest = item.partition("@")
            if not sep or not name or _DIGEST.fullmatch(digest) is None:
                fail("sidecar must be name@sha256:<64 hex>")
            chosen.append({"name": name, "digest": digest})
            continue

        if not isinstance(item, dict):
            fail("sidecar must be name@sha256:<64 hex> or an object")

        name = item.get("name")
        if not isinstance(name, str) or not name:
            fail("sidecar name is required")

        record = dict(item)
        digest = record.get("digest") or ""
        image  = str(record.get("image") or "")
        if isinstance(digest, str) and digest:
            if _DIGEST.fullmatch(digest) is None:
                fail("sidecar digest must be sha256:<64 hex>")
        elif "@" in image:
            image_name, sep, image_digest = image.partition("@")
            if not sep or _DIGEST.fullmatch(image_digest) is None:
                fail("sidecar digest must be sha256:<64 hex>")
            record["image"] = image_name
            record["digest"] = image_digest
        chosen.append(record)
    return chosen


def _sidecar_pinned(finding: dict, decision: dict) -> bool:
    """True when sidecars carries a digest for the finding's service."""
    if "sidecars" not in decision:
        return False

    service = finding.get("service")
    for item in decision["sidecars"]:
        if not isinstance(item, dict) or item.get("name") != service:
            continue

        digest = item.get("digest") or ""
        if isinstance(digest, str) and _DIGEST.fullmatch(digest):
            return True
    return False


def _answered(finding: dict, decision: dict) -> bool:
    """True when this finding needs nothing more from the decision file."""
    code = finding.get("code")
    if code in {"drops-privilege", "slug-truncated"}:
        return True
    if code in _NO_ANSWER:
        return False
    if code == "missing-solver":
        return decision.get("solver") in {"stub", "upstream"}
    if code in {"multiple-bases", "no-base"}:
        return _choice(finding, decision, "base")
    if code == "multiple-candidates":
        return _choice(finding, decision, "candidate")
    if code == "player":
        return _choice(finding, decision, "player")
    if code == "slug-taken":
        return _choice(finding, decision, "slug")
    if code == "platform-unknown":
        return decision.get("platform") == "unchecked"
    if code == "alpine-packages":
        if finding.get("opaque"):
            return False
        return "packages" in decision
    if code == "unpinned-sidecar":
        return _sidecar_pinned(finding, decision)
    return False


def _open_findings(plan: dict, decision: dict) -> list[dict]:
    open_items = []
    for item in plan.get("findings") or []:
        if isinstance(item, dict) and _answered(item, decision):
            continue
        open_items.append(item if isinstance(item, dict) else {"code": "unknown", "message": "unreadable finding"})
    return open_items


def check_decision(decision: dict, plan: dict, snapshot: Path, *, env: dict | None, platform_lookup) -> dict:
    unknown = sorted(set(decision) - ALLOWED_DECISION_KEYS)
    if unknown:
        fail(f"unknown decision keys: {', '.join(unknown)}")

    forbidden = sorted(FORBIDDEN_KEYS & set(decision))
    if forbidden:
        fail(f"decision cannot set {', '.join(forbidden)}")

    if "sidecars" in decision:
        decision = {**decision, "sidecars": _coerce_sidecars(decision["sidecars"])}

    open_items = _open_findings(plan, decision)
    if open_items:
        review(open_items, slug=plan.get("slug") or plan.get("id") or "")

    kind = plan.get("kind") or "container"
    flag = decision.get("flag") or plan.get("flag") or {}
    if not isinstance(flag, dict):
        fail("flag must be an object")
    accepted = {
        "author":       decision.get("author")      or plan.get("author")       or "",
        "base":         decision.get("base")        or plan.get("base")         or "",
        "candidate":    decision.get("candidate")   or plan.get("candidate")    or "",
        "category":     decision.get("category")    or plan.get("category")     or "",
        "contest":      plan.get("contest")                                     or "",
        "description":  decision.get("description") or plan.get("description")  or "",
        "entry":        decision.get("entry")       or plan.get("entry")        or {},
        "flag":         flag,
        "flag_path":    flag.get("path")            or plan.get("flag_path")    or "/app/flag.txt",
        "handouts":     plan.get("handouts")                                    or [],
        "id":           plan["id"],
        "install":      decision.get("install") if "install" in decision else (plan.get("install") or []),
        "kind":         kind,
        "members":      plan.get("members")                                     or [],
        "origin":       plan.get("origin")                                      or "",
        "platform":     decision.get("platform")    or plan.get("platform")     or "unknown",
        "player":       decision.get("player")      or plan.get("player")       or "",
        "sidecars":     decision.get("sidecars")    or plan.get("sidecars")     or [],
        "slug":         decision.get("slug")        or plan.get("slug")         or "",
        "solver":       decision.get("solver") if "solver" in decision else ("upstream" if plan.get("solver") else ""),
        "solver_source": plan.get("solver")                                     or "",
        "title":        decision.get("title")       or plan.get("title")        or plan["id"],
        "upstream":     plan.get("upstream")                                    or "",
    }

    _check_entry(accepted["entry"])
    if not accepted["author"]:
        fail("author is required")
    if not accepted["slug"]:
        fail("slug is required")
    _check_install(accepted["install"])

    if kind == "static":
        if accepted["category"] not in CATEGORIES:
            fail(f"category {accepted['category']!r} is not a platform category")
        if not (accepted["flag"].get("content") or ""):
            fail("a static challenge needs a flag")
        return _solver_and_slug(accepted, decision, plan, snapshot, env=env, platform_lookup=platform_lookup)

    if kind == "graph" and not accepted["base"]:
        if accepted["category"] not in CATEGORIES:
            fail(f"category {accepted['category']!r} is not a platform category")
        return _solver_and_slug(accepted, decision, plan, snapshot, env=env, platform_lookup=platform_lookup)

    try:
        base = find_base(accepted["base"])
    except ToolError as exc:
        fail(str(exc))
        raise

    accepted["base"] = base.name
    packages = _accept_packages(decision, plan, accepted["base"])
    if packages is not None:
        accepted["packages"] = packages
    if accepted["category"] not in CATEGORIES:
        accepted["category"] = base.category if base.category in CATEGORIES else ""
    if accepted["category"] not in CATEGORIES:
        fail(f"category {accepted['category']!r} is not a platform category")

    if php_major(accepted["upstream"]) is not None and php_major(accepted["upstream"]) < 8 and base.name.startswith("base/web-php"):
        fail(f"{accepted['upstream']} cannot run on {base.name}")
    for member in accepted["members"]:
        upstream = member.get("upstream") or ""
        member_base = member.get("base") or ""
        if php_major(upstream) is not None and php_major(upstream) < 8 and str(member_base).startswith("base/web-php"):
            fail(f"{upstream} cannot run on {member_base}")

    candidate = next(
        (item for item in (read_candidates(snapshot, plan)) if item["id"] == accepted["candidate"]),
        None,
    )
    if candidate is None:
        fail(f"unknown candidate {accepted['candidate']!r}")

    context = snapshot if candidate["path"] == "." else snapshot / candidate["path"]
    flags   = flag_in_source(context)
    if flags:
        review(
            [{"code": "flag-in-source", "message": "a flag literal is inside application source", "files": flags}],
            slug=accepted["slug"],
        )

    if kind == "graph" and not accepted["player"]:
        published = [item["name"] for item in accepted["members"] if item.get("ports")]
        if len(published) > 1:
            review(
                [{"code": "player", "message": "several services publish a port", "choices": published}],
                slug=accepted["slug"],
            )
    return _solver_and_slug(accepted, decision, plan, snapshot, env=env, platform_lookup=platform_lookup, done=True)


_INSTALL_KINDS = {"apt", "composer", "npm", "pip"}


def _check_entry(value: object) -> None:
    if not value:
        return
    if not isinstance(value, dict):
        fail("entry must be an object")
    objects = [value] if "to" in value or "file" in value else list(value.values())
    for item in objects:
        if not isinstance(item, dict) or not isinstance(item.get("to"), str) or not item["to"].startswith("/"):
            fail("entry.to must be an absolute path")


def _check_install(value: object) -> None:
    groups = value.values() if isinstance(value, dict) else [value]
    for group in groups:
        if not isinstance(group, list):
            fail("install must be a list")
        for item in group:
            if not isinstance(item, dict) or item.get("kind") not in _INSTALL_KINDS:
                fail("install kind must be pip, npm, composer, or apt")


def _solver_and_slug(accepted, decision, plan, snapshot, *, env, platform_lookup, done=False) -> dict:
    by_name = {
        item.get("name"): item
        for item in accepted.get("sidecars") or []
        if isinstance(item, dict)
    }
    for member in accepted.get("members") or []:
        if member.get("role") != "sidecar":
            continue
        chosen = by_name.get(member.get("name"))
        if not isinstance(chosen, dict):
            continue
        if chosen.get("image"):
            member["image"] = chosen["image"]
        if chosen.get("digest"):
            member["digest"] = chosen["digest"]
    if accepted["solver"] not in {"stub", "upstream"}:
        review(
            [{"code": "missing-solver", "message": "set solver to stub or upstream"}],
            slug=accepted["slug"],
        )
    if accepted["solver"] == "upstream" and not accepted["solver_source"]:
        fail("solver upstream was requested but no solver file was found")

    library = load_library(env)
    current = library.get(accepted["slug"])
    if isinstance(current, dict) and current.get("run_id") != accepted["id"]:
        review(
            [{
                "code":     "slug-taken",
                "message":  f"{accepted['slug']} is already recorded",
                "choices":  [next_free(accepted["slug"], set(library))],
            }],
            slug=accepted["slug"],
        )

    status = platform_lookup(accepted["slug"])
    if status == "taken":
        review(
            [{
                "code":     "slug-taken",
                "message":  f"{accepted['slug']} is already on the platform",
                "choices":  [next_free(accepted["slug"], set(library))],
            }],
            slug=accepted["slug"],
        )
    if status == "unknown" and accepted["platform"] != "unchecked":
        review(
            [{
                "code":     "platform-unknown",
                "message":  f"the platform was not checked for {accepted['slug']}",
                "slug":     accepted["slug"],
            }],
            slug=accepted["slug"],
        )
    accepted["platform"] = "unchecked" if status == "unknown" else status

    for sidecar in accepted["sidecars"]:
        if not isinstance(sidecar, dict):
            fail("sidecar must be name@sha256:<64 hex> or an object")
        image  = sidecar.get("image",  "")
        digest = sidecar.get("digest", "")
        pinned = isinstance(digest, str) and _DIGEST.fullmatch(digest) is not None
        if "@sha256:" not in str(image) and not pinned:
            review(
                [{
                    "code":     "unpinned-sidecar",
                    "message":  f"sidecar {sidecar.get('name')} has no digest",
                    "service":  sidecar.get("name"),
                }],
                slug = accepted["slug"],
            )

    return accepted


def _accept_packages(decision: dict, plan: dict, base: str) -> list[str] | None:
    """The Debian packages chosen for an Alpine last stage, when one was asked for."""
    apk    = plan.get("apk") or {}
    extra  = apk.get("extra") or []
    opaque = bool(apk.get("opaque"))
    asked  = bool(extra) and not opaque
    if opaque and "packages" in decision:
        fail("apk command cannot be rewritten")
    if opaque:
        review([alpine_finding(apk, base)])
    if "packages" in decision and not asked:
        fail("packages was not requested")
    if asked and "packages" not in decision:
        review([alpine_finding(apk, base)])
    if "packages" not in decision:
        return None
    return debian_packages(decision["packages"])


def read_candidates(snapshot: Path, plan: dict) -> list[dict]:
    ingest_candidates = []
    for item_id in plan.get("candidates") or []:
        path = "." if item_id == "root" else item_id
        ingest_candidates.append({"id": item_id, "path": path})
    return ingest_candidates
