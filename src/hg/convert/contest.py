"""Turn a repository of challenges into a HunterGround contest."""

from pathlib        import Path
from hg.catalog     import ID_HINT, ID_RE
from hg.contest     import contest_type, contest_types
from hg.convert.batch import convert_batch, require_existing_contest
from hg.convert.ingest import IGNORE_DIRS, materialize
from hg.convert.slugs import slug_part
from hg.convert.state import locate, read_json, remember, run_directory, write_json
from hg.errors      import ToolError, fail, review
import shutil


_DECISION_KEYS = {
    "challenges",
    "contest",
    "description",
    "endsAt",
    "participation",
    "startsAt",
    "title",
    "type",
}


def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in IGNORE_DIRS}


def _source_name(source: str) -> str:
    text = source.rstrip("/")
    if text.endswith(".git"):
        text = text[:-4]
    name = text.rsplit("/", 1)[-1]
    if ":" in name:
        name = name.rsplit(":", 1)[-1]
    return name or "contest"


def _blank(value: object) -> bool:
    return value is None or value == ""


def _choose(decision: dict, key: str, flag: object, stored: object, default: object = None) -> object:
    if key in decision and not _blank(decision[key]):
        return decision[key]
    if not _blank(flag):
        return flag
    if not _blank(stored):
        return stored
    return default


def _proposal(decision: dict, stored: dict, *, contest, title, kind, starts_at, ends_at, description, participation, source_name: str) -> tuple[dict, list[dict]]:
    unknown = sorted(set(decision) - _DECISION_KEYS)
    if unknown:
        fail(f"decision has unknown keys: {', '.join(unknown)}")

    contest_id = str(_choose(decision, "contest", contest, stored.get("contest"), slug_part(source_name)))
    chosen_title = str(_choose(decision, "title", title, stored.get("title"), contest_id))
    chosen_kind = str(_choose(decision, "type", kind, stored.get("type"), "open"))
    chosen_start = _choose(decision, "startsAt", starts_at, stored.get("startsAt"))
    chosen_end = _choose(decision, "endsAt", ends_at, stored.get("endsAt"))
    chosen_description = str(_choose(decision, "description", description, stored.get("description"), ""))
    chosen_participation = _choose(decision, "participation", participation, stored.get("participation"))

    body = {
        "contest": contest_id,
        "title": chosen_title,
        "type": chosen_kind,
        "startsAt": chosen_start or "",
        "endsAt": chosen_end or "",
        "description": chosen_description,
        "participation": chosen_participation or "",
    }
    findings: list[dict] = []
    if not ID_RE.fullmatch(contest_id):
        findings.append({
            "code": "contest-id",
            "message": f"contest id must match {ID_HINT}",
            "contest": contest_id,
        })

    resolved = None
    try:
        resolved = contest_type(chosen_kind)
    except ToolError:
        findings.append({
            "code": "contest-type",
            "message": f"unknown contest type {chosen_kind!r}",
            "choices": contest_types(),
        })

    if resolved is not None and chosen_participation and chosen_participation not in resolved.allowed:
        findings.append({
            "code": "contest-participation",
            "message": f"contest type {chosen_kind!r} does not allow participation {chosen_participation!r}",
            "choices": list(resolved.allowed),
        })

    missing = [name for name, value in (("startsAt", chosen_start), ("endsAt", chosen_end)) if _blank(value)]
    if missing:
        findings.append({
            "code": "contest-schedule",
            "message": "a contest needs a start and an end",
            "fields": missing,
        })
    return body, findings


def _drop_ignored(root: Path) -> None:
    found = [path for path in root.rglob("*") if path.is_dir() and path.name in IGNORE_DIRS]
    for path in sorted(found, key=lambda item: len(item.parts), reverse=True):
        if path.exists():
            shutil.rmtree(path)


def _snapshot(directory: Path, source: str, ref: str | None, subdir: str | None) -> None:
    """Clone or extract into snapshot/. A local directory is copied once."""
    snapshot = directory / "snapshot"
    if snapshot.exists():
        shutil.rmtree(snapshot)
    origin = materialize(source, ref, subdir, directory)
    if origin.resolve() == snapshot.resolve():
        _drop_ignored(snapshot)
        return
    staged = origin.parent == directory and origin.name in {"clone", "archive"}
    if staged:
        origin.rename(snapshot)
        _drop_ignored(snapshot)
        return
    shutil.copytree(origin, snapshot, ignore=_ignore)


def _challenge_decisions(decision: dict) -> dict:
    raw = decision.get("challenges") or {}
    if not isinstance(raw, dict):
        fail("decision challenges must be an object")
    chosen: dict = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            fail(f"decision challenges.{key} must be an object")
        chosen[str(key)] = value
    return chosen


def convert_contest(
    source:         str     | None,
    *,
    contest:        str     | None = None,
    run_id:         str     | None = None,
    author:         str     | None = None,
    dest:           str     | None = None,
    title:          str     | None = None,
    kind:           str     | None = None,
    starts_at:      str     | None = None,
    ends_at:        str     | None = None,
    description:    str     | None = None,
    participation:  str     | None = None,
    decision:       dict    | None = None,
    auto:           bool           = False,
    beside:         bool           = False,
    state:          str     | None = None,
    force:          bool           = False,
    ref:            str     | None = None,
    subdir:         str     | None = None,
    with_ci:        bool           = True,
) -> tuple[dict, int]:
    """Propose a contest, then convert each challenge into it once the schedule is known."""
    chosen = decision or {}
    if source:
        name = _source_name(source)
        workspace = run_id or contest or slug_part(name)
        directory = run_directory(workspace, source=source, beside=beside, state=state, contest=True)
        if directory.exists():
            if not force:
                fail(f"run already exists: {directory}", path=str(directory))
            shutil.rmtree(directory)
        directory.mkdir(parents=True, exist_ok=True)
        try:
            _snapshot(directory, source, ref, subdir)
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        stored = {
            "id": workspace,
            "name": name,
            "origin": source,
            "author": author or "",
            "contest": contest or "",
            "title": title or "",
            "type": kind or "",
            "startsAt": starts_at or "",
            "endsAt": ends_at or "",
            "description": description or "",
            "participation": participation or "",
        }
        write_json(directory / "contest.json", stored)
        remember(workspace, directory, contest=True)
    else:
        if not run_id:
            fail("hg contest convert needs a source or --id")
        workspace = run_id
        directory = locate(workspace, state=state, contest=True)
        if not (directory / "contest.json").is_file() or not (directory / "snapshot").is_dir():
            fail(f"no contest snapshot for {workspace}", path=str(directory))
        stored = read_json(directory / "contest.json")
        if author:
            stored["author"] = author
            write_json(directory / "contest.json", stored)

    source_name = str(stored.get("name") or workspace)
    proposed, findings = _proposal(
        chosen,
        stored,
        contest         = contest,
        title           = title,
        kind            = kind,
        starts_at       = starts_at,
        ends_at         = ends_at,
        description     = description,
        participation   = participation,
        source_name     = source_name,
    )
    destination = Path(dest).expanduser().resolve() if dest else None
    kept = False
    if destination is not None and destination.is_dir() and (destination / "contest.yaml").is_file():
        require_existing_contest(destination, proposed["contest"])
        kept = True
    if findings and not kept:
        write_json(directory / "contest-plan.json", proposed)
        review(findings, id=workspace, contest=proposed["contest"], scope="contest")

    if destination is None:
        fail("hg contest convert needs --dest")

    payload, code = convert_batch(
        str(directory / "snapshot"),
        author      = author or stored.get("author") or None,
        contest     = proposed["contest"],
        auto        = auto,
        dest        = str(destination),
        title       = proposed["title"],
        kind        = proposed["type"] or "open",
        starts_at   = proposed["startsAt"] or None,
        ends_at     = proposed["endsAt"] or None,
        description     = proposed["description"],
        participation   = proposed["participation"] or None,
        beside          = beside,
        beside_from     = (source or stored.get("origin") or None) if beside else None,
        state           = state,
        force           = force,
        decisions       = _challenge_decisions(chosen),
        with_ci         = with_ci,
    )
    payload["id"] = workspace
    payload["contest"] = proposed["contest"]
    payload["title"] = proposed["title"]
    payload["type"] = proposed["type"]
    if kept:
        payload["contestKept"] = True
    return payload, code
