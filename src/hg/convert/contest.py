"""Turn a repository of challenges into a HunterGround contest."""

from datetime           import datetime
from pathlib            import Path
from hg.catalog         import ID_HINT, ID_RE
from hg.contest         import WindowError, contest_type, contest_types, contest_window
from hg.convert.batch   import convert_batch, require_existing_contest
from hg.convert.draft   import draft_path, load_draft, save_contest_draft, save_draft
from hg.convert.ingest  import IGNORE_DIRS, materialize
from hg.convert.slugs   import slug_part
from hg.convert.state   import locate, read_json, remember, run_directory, write_json
from hg.errors          import CommandExit, ToolError, fail, review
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


## Helper Functions ------------------------------------------------------------
def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in IGNORE_DIRS}


def _source_name(source: str) -> str:
    path = Path(source)
    if path.is_dir():
        return path.resolve().name or "contest"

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


def _proposal(decision: dict, stored: dict, *, contest, title, kind, starts_at, ends_at, description, participation, source_name: str, now: datetime | None = None) -> tuple[dict, list[dict]]:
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

    try:
        chosen_start, chosen_end = contest_window(
            None if _blank(chosen_start) else str(chosen_start),
            None if _blank(chosen_end) else str(chosen_end),
            now = now,
        )
        body["startsAt"] = chosen_start
        body["endsAt"]   = chosen_end
    except WindowError as exc:
        body["startsAt"] = exc.starts_at
        body["endsAt"]   = exc.ends_at
        findings.append({
            "code": "contest-schedule",
            "message": str(exc),
            "startsAt": exc.starts_at,
            "endsAt": exc.ends_at,
        })
    except ToolError as exc:
        findings.append({
            "code":     "contest-schedule",
            "message":  str(exc),
            "startsAt": "" if _blank(chosen_start) else str(chosen_start),
            "endsAt":   "" if _blank(chosen_end)   else str(chosen_end),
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


## Main Functions ------------------------------------------------------------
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
    resume:         bool           = False,
    now:            datetime | None = None,
) -> tuple[dict, int]:
    """Propose a contest, then convert each challenge into it once the schedule is known."""
    if source and resume:
        fail("a source starts a conversion; --resume continues one")
    if not source and not resume:
        fail("pass <source> to start, or --resume --id <workspace> to continue")

    chosen = decision or {}
    destination = Path(dest).expanduser().resolve() if dest else None
    if source:
        name = _source_name(source)
        workspace = run_id or contest or slug_part(name)
        directory = run_directory(
            workspace,
            source  = source,
            beside  = beside and destination is None,
            state   = state  if  destination is None else None,
            contest = True,
            dest    = destination,
        )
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
            "id":            workspace,
            "name":          name,
            "origin":        source,
            "author":        author         or "",
            "contest":       contest        or "",
            "title":         title          or "",
            "type":          kind           or "",
            "startsAt":      starts_at      or "",
            "endsAt":        ends_at        or "",
            "description":   description    or "",
            "participation": participation  or "",
        }
        write_json(directory / "contest.json", stored)
        if destination is None:
            remember(workspace, directory, contest=True)
    else:
        if not run_id:
            fail("hg contest convert --resume needs --id")

        workspace = run_id
        directory = locate(
            workspace,
            state   = state if destination is None else None,
            contest = True,
            dest    = destination,
        )
        if not (directory / "contest.json").is_file() or not (directory / "snapshot").is_dir():
            fail(
                f"no contest snapshot for {workspace}; start with hg contest convert <source> --contest {workspace}",
                path=str(directory),
            )

        stored = read_json(directory / "contest.json")
        if author:
            stored["author"] = author
            write_json(directory / "contest.json", stored)

    if decision is None:
        loaded = load_draft(draft_path(directory))
        if loaded is not None:
            chosen = loaded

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
        now             = now,
    )
    stored.update({
        "contest":       proposed["contest"],
        "title":         proposed["title"],
        "type":          proposed["type"],
        "description":   proposed["description"],
        "participation": proposed["participation"],
    })
    stored["startsAt"] = proposed["startsAt"]
    stored["endsAt"]   = proposed["endsAt"]
    write_json(directory / "contest.json", stored)

    kept = False
    if destination is not None and destination.is_dir() and (destination / "contest.yaml").is_file():
        require_existing_contest(destination, proposed["contest"])
        kept = True
        findings = [item for item in findings if item.get("code") != "contest-schedule"]
    if findings:
        write_json(directory / "contest-plan.json", proposed)
        try:
            review(findings, id=workspace, contest=proposed["contest"], scope="contest", path=str(directory))
        except CommandExit as exc:
            if exc.code == 2:
                exc.payload["decision"] = str(save_draft(directory, findings))
            raise

    if destination is None:
        fail("hg contest convert needs --dest")

    payload, code = convert_batch(
        str(directory / "snapshot"),
        author          = author or stored.get("author") or None,
        contest         = proposed["contest"],
        auto            = auto,
        dest            = str(destination),
        title           = proposed["title"],
        kind            = proposed["type"]          or "open",
        starts_at       = proposed["startsAt"]      or None,
        ends_at         = proposed["endsAt"]        or None,
        description     = proposed["description"],
        participation   = proposed["participation"] or None,
        beside          = beside and destination is None,
        beside_from     = (source or stored.get("origin") or None) if beside and destination is None else None,
        state           = state if destination is None else None,
        force           = force if source              else False,
        decisions       = _challenge_decisions(chosen),
        with_ci         = with_ci,
        contest_run     = workspace,
        origin          = str(stored.get("origin") or source or ""),
    )

    reviews = [item for item in payload.get("items") or [] if item.get("status") == "review"]
    if reviews:
        payload["decision"] = str(save_contest_draft(directory, [], reviews))

    payload["id"]      = workspace
    payload["contest"] = proposed["contest"]
    payload["title"]   = proposed["title"]
    payload["type"]    = proposed["type"]
    if kept:
        payload["contestKept"] = True
    return payload, code
