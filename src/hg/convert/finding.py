"""
Decision metadata on a conversion finding.

choose: the agent sets one key to one of choices.
map: the agent supplies a value the schema checks.
stop: no decision key can close it.
note: recorded, and already accepted without a decision.
"""


CHOOSE = {
    "category":              "category",
    "contest-id":            "contest",
    "contest-participation": "participation",
    "contest-schedule":      "startsAt",
    "contest-type":          "type",
    "handout":               "handout",
    "builder-base":          "base",
    "multiple-bases":        "base",
    "multiple-builders":     "builder",
    "multiple-candidates":   "candidate",
    "no-base":               "base",
    "platform-unknown":      "platform",
    "player":                "player",
    "runtime-version":       "version",
    "slug-taken":            "slug",
}
MAP = {
    "unpinned-sidecar": "sidecars",
}
STOP = {
    "flag-format",
    "flag-in-source",
    "host-mount",
    "missing-flag",
    "no-candidate",
    "unsupported-runtime",
}
NOTE = {
    "drops-privilege",
    "missing-solver",
    "needs-builder",
    "runtime-default",
    "runtime-locked",
    "slug-truncated",
}
_DEBIAN = {
    "build-base":  "build-essential",
    "openssl-dev": "libssl-dev",
}


def debian_suggestions(names: object) -> dict[str, str]:
    """Known Alpine-to-Debian renames. Unmapped names are left out."""
    if not isinstance(names, list):
        return {}

    suggested: dict[str, str] = {}
    for name in names:
        if not isinstance(name, str):
            continue
        if name in _DEBIAN:
            suggested[name] = _DEBIAN[name]
            continue
        if name.startswith("py3-") and len(name) > 4:
            suggested[name] = "python3-" + name[4:]
    return suggested


def sole_dependency_base(finding: dict) -> str | None:
    """
    The one base backed by a dependency file when every other choice is prose.
    A source, image, or binary signal on any other choice is a real tie.
    """
    evidence = finding.get("evidence")
    choices  = finding.get("choices")
    if not isinstance(evidence, dict) or not isinstance(choices, list) or len(choices) < 2:
        return None

    backed: list[str] = []
    for name in choices:
        signals = evidence.get(name) or []
        if not isinstance(signals, list) or not signals:
            return None

        kinds = {
            signal.get("kind")
            for signal in signals
            if isinstance(signal, dict) and signal.get("kind")
        }
        if "dependency" in kinds:
            backed.append(name)
            continue
        if kinds != {"prose"}:
            return None
    if len(backed) == 1:
        return backed[0]
    return None


def annotate(item: dict) -> dict:
    """Add disposition and the decision key. A second call leaves the item as it is."""
    if item.get("disposition"):
        return item

    code = item.get("code")
    if code == "alpine-packages":
        if item.get("opaque"):
            item["disposition"] = "stop"
            return item
        item["disposition"] = "map"
        item["key"]          = "packages"
        item["suggestions"]  = debian_suggestions(item.get("alpine") or [])
        return item

    if code in STOP:
        item["disposition"] = "stop"
        return item
    if code in NOTE:
        item["disposition"] = "note"
        return item
    if code in MAP:
        item["disposition"] = "map"
        item["key"]         = MAP[code]
        item.setdefault("evidence", [])
        return item
    if code in CHOOSE:
        item["disposition"] = "choose"
        item["key"]         = CHOOSE[code]
        item.setdefault("evidence", [])
        if code == "platform-unknown":
            item["choices"]  = ["unchecked"]
            item["proposal"] = "unchecked"
        elif code == "multiple-bases":
            picked = sole_dependency_base(item)
            if picked:
                item["proposal"] = picked
        elif code == "slug-taken":
            choices = item.get("choices") or []
            if isinstance(choices, list) and choices:
                item["proposal"] = choices[0]
        return item

    item["disposition"] = "stop"
    return item
