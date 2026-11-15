"""Defaults for findings that do not need a reviewed decision."""

from hg.convert.finding import sole_dependency_base


SAFE = {
    "drops-privilege",
    "slug-truncated",
}


def resolve_auto(plan: dict, decision: dict | None = None) -> dict:
    """
    Fill a decision from safe findings. Keys already set are left as given.
    A multiple-bases tie is filled only when one choice is a dependency file
    and every other choice matched in prose.
    """
    chosen = dict(decision or {})
    if chosen.get("base"):
        return chosen

    for item in plan.get("findings") or []:
        if not isinstance(item, dict) or item.get("code") in SAFE:
            continue
        if item.get("code") != "multiple-bases":
            continue

        picked = sole_dependency_base(item)
        if picked and item.get("proposal", picked) == picked:
            chosen["base"] = picked
            break
    return chosen
