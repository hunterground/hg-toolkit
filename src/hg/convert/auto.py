"""Defaults for findings that do not need a reviewed decision."""


SAFE = {
    "drops-privilege",
    "missing-solver",
    "slug-truncated",
}


def resolve_auto(plan: dict, decision: dict | None = None) -> dict:
    """
    Fill a decision from safe findings. Keys already set are left as given.
    Other findings stay for the decision gate.
    """
    chosen = dict(decision or {})
    for item in plan.get("findings") or []:
        code = item.get("code")
        if code in SAFE and code == "missing-solver" and "solver" not in chosen:
            chosen["solver"] = "stub"
    return chosen
