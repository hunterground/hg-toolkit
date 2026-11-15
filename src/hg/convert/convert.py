"""Accept a plan and write the tree. Auto fills safe findings first."""

from pathlib                import Path
from hg.convert.accept      import accept
from hg.convert.auto        import resolve_auto
from hg.convert.draft       import save_draft
from hg.errors              import CommandExit
from hg.convert.normalize   import normalize
from hg.convert.plan        import build_plan
from hg.convert.state       import read_json
from hg.convert.validate    import validate
from hg.convert             import slugs


def _reraise(directory: Path, exc: CommandExit) -> None:
    """A review writes decision.draft.json and names it on the JSON."""
    if exc.code == 2:
        exc.payload["decision"] = str(save_draft(directory, exc.payload.get("findings") or []))
    raise exc


def finish(directory: Path, decision: dict | None = None, *, auto: bool = False) -> dict:
    """
    Plan, accept, normalize, and validate one ingested run.

    Exit 2 with no decision and without auto is left to the caller. Auto
    fills safe defaults first. The decision gate then stops when a blocking
    finding is still unanswered.
    """
    lookup = slugs.default_platform_lookup
    try:
        build_plan(directory, platform_lookup=lookup)
    except CommandExit as exc:
        if exc.code != 2 or (decision is None and not auto):
            _reraise(directory, exc)

    if auto:
        decision = resolve_auto(read_json(directory / "plan.json"), decision)

    try:
        accepted = accept(directory, decision, platform_lookup=lookup)
    except CommandExit as exc:
        _reraise(directory, exc)

    written           = normalize(directory)
    result            = validate(directory)
    result["id"]      = accepted["id"]
    result["slug"]    = accepted["slug"]
    result["preserve"]= bool(written.get("preserve"))
    unpublished       = written.get("base-unpublished", [])
    if unpublished:
        result["base-unpublished"] = unpublished
    recorded          = read_json(directory / "accepted.json")
    solver            = recorded.get("solver", "absent")
    result["solver"]  = solver   if solver in {"stub", "upstream"} else "absent"
    result["writeup"] = "copied" if recorded.get("writeup")        else "absent"
    return result
