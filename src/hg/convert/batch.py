"""Convert every challenge in a source and, when asked, assemble a contest."""

from pathlib            import Path
from hg.contest         import create_contest_tree
from hg.convert.convert import finish
from hg.errors          import CommandExit, ToolError, fail
from hg.convert.ingest  import IGNORE_DIRS, candidates, ingest, materialize
from hg.convert.slugs   import next_free, slug_part
from hg.convert.state   import library_root, locate
import shutil
import tempfile
import yaml


## Helper Functions ------------------------------------------------------------
def _child_dirs(root: Path) -> list[Path]:
    children: list[Path] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name):
        if not child.is_dir() or child.name.startswith(".") or child.name in IGNORE_DIRS:
            continue
        children.append(child)
    return children


def _assign(items: list[dict]) -> list[dict]:
    taken: set[str] = set()
    for item in items:
        chosen = next_free(slug_part(item["name"]), taken)
        taken.add(chosen)
        item["id"] = chosen
    return items


def require_existing_contest(dest: Path, contest: str) -> None:
    """Place a challenge only into a contest that already exists and matches."""
    path = dest / "contest.yaml"
    if not path.is_file():
        fail(
            f"destination has no contest.yaml: {dest}; "
            "create it with hg contest scaffold or hg contest convert"
        )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    metadata = data.get("metadata") if isinstance(data, dict) else None
    found = metadata.get("id") if isinstance(metadata, dict) else None
    if found != contest:
        fail(f"destination contest is {found!r}, not {contest!r}")


def _prepare_dest(
    dest:           Path,
    contest:        str,
    *,
    title:          str     | None,
    kind:           str,
    starts_at:      str     | None,
    ends_at:        str     | None,
    description:    str,
    participation:  str     | None = None,
    with_ci:        bool           = True,
) -> None:
    if dest.exists():
        if not (dest / "contest.yaml").is_file():
            fail(f"destination has no contest.yaml: {dest}")
        return

    if not starts_at or not ends_at:
        fail("hg contest convert --dest needs --starts-at and --ends-at when the contest does not exist")

    try:
        create_contest_tree(
            contest,
            dest,
            title       = title,
            kind        = kind,
            starts_at   = starts_at,
            ends_at     = ends_at,
            description     = description,
            participation   = participation or None,
            with_ci         = with_ci,
        )
    except ToolError as exc:
        fail(str(exc))


def _append_challenge(dest: Path, run_id: str) -> None:
    path = dest / "contest.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        fail(f"{path} must be a mapping")

    spec = data.get("spec")
    if not isinstance(spec, dict):
        spec = {}
        data["spec"] = spec

    listed = spec.get("challenges")
    if not isinstance(listed, list):
        listed = []
        spec["challenges"] = listed

    for item in listed:
        if isinstance(item, dict) and item.get("path") == run_id:
            return

    orders = [
        item["sortOrder"]
        for item in listed
        if isinstance(item, dict) and isinstance(item.get("sortOrder"), int)
    ]
    listed.append({"path": run_id, "sortOrder": (max(orders) + 1) if orders else len(listed) + 1})
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )


def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in {".git", ".hg", ".hg-harness"}}


def _place(source: Path, dest: Path, run_id: str) -> str:
    """Copy the tree into the contest. A previous challenge.yaml is replaced."""
    target = dest / run_id
    if target.exists():
        if not (target / "challenge.yaml").is_file():
            fail(f"destination already exists: {target}")
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=_ignore)
    _append_challenge(dest, run_id)
    return str(target)


def _convert_one(
    path:           Path,
    run_id:         str,
    *,
    author:         str     | None,
    contest:        str     | None,
    beside:         bool,
    beside_from:    str     | None,
    state:          str     | None,
    force:          bool,
    auto:           bool,
    decision:       dict    | None,
) -> dict:
    try:
        ingest(
            str(path),
            run_id,
            contest     = contest,
            author      = author,
            beside      = beside,
            beside_from = beside_from,
            state       = state,
            force       = force,
        )
        result = finish(locate(run_id, state=state), decision, auto=auto)
    except CommandExit as exc:
        if exc.code == 2:
            return {"id": run_id, "status": "review", "findings": exc.payload.get("findings") or []}
        return {"id": run_id, "status": "error", "message": exc.payload.get("message", "conversion failed")}
    body = {"id": run_id, "status": "ok", "slug": result["slug"], "tree": result["path"]}
    if result.get("solver") == "stub":
        body["solver"] = "stub"
    return body


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _retain(source: Path, run_id: str, state: str | None) -> Path:
    """Copy a staged tree into the run state so it outlives the temporary clone."""
    root = Path(state).expanduser() if state else library_root()
    kept = root / run_id / "tree"
    if kept.exists():
        shutil.rmtree(kept)
    shutil.copytree(source, kept, ignore=_ignore)
    return kept


def _one(
    item:           dict,
    *,
    author:         str     | None,
    contest:        str     | None,
    beside:         bool,
    beside_from:    str     | None,
    state:          str     | None,
    force:          bool,
    auto:           bool,
    decision:       dict    | None,
    dest:           Path    | None,
) -> dict:
    run_id = item["id"]
    try:
        if item["kind"] == "ready":
            body: dict = {"id": run_id, "status": "ready", "tree": str(item["path"])}
            tree = item["path"]
        else:
            body = _convert_one(
                item["path"],
                run_id,
                author      = author,
                contest     = contest,
                beside      = beside,
                beside_from = beside_from,
                state       = state,
                force       = force,
                auto        = auto,
                decision    = decision,
            )
            if body["status"] != "ok":
                return body
            tree = Path(body["tree"])
        if dest is not None:
            body["tree"] = _place(tree, dest, run_id)
        return body
    except CommandExit as exc:
        if exc.code == 2:
            return {"id": run_id, "status": "review", "findings": exc.payload.get("findings") or []}
        return {"id": run_id, "status": "error", "message": exc.payload.get("message", "conversion failed")}


def _outcome(items: list[dict]) -> tuple[str, int]:
    if any(item["status"] == "error" for item in items):
        return "error", 1
    if any(item["status"] == "review" for item in items):
        return "review", 2
    return "ok", 0


## Main Functions --------------------------------------------------------------
def publish_tree(
    tree:           Path,
    dest:           Path,
    run_id:         str,
    contest:        str,
) -> str:
    """Copy one converted challenge into a contest that already exists."""
    require_existing_contest(dest, contest)
    return _place(tree, dest, run_id)


def _direct(path: Path) -> bool:
    names = ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml")
    return any((path / name).is_file() for name in names)


def _handout(path: Path) -> bool:
    """A directory of files with no challenge nested under it."""
    if (path / "challenge.yaml").is_file() or _direct(path):
        return False
    for child in _child_dirs(path):
        if _direct(child) or (child / "challenge.yaml").is_file() or _handout(child):
            return False
    return any(item.is_file() and not item.name.startswith(".") for item in path.rglob("*"))


def _expand(path: Path) -> list[Path]:
    """The challenges inside path. A category directory expands to its children."""
    if (path / "challenge.yaml").is_file() or _direct(path):
        return [path]
    found: list[Path] = []
    for child in _child_dirs(path):
        found.extend(_expand(child))
    if found:
        return found
    if _handout(path):
        return [path]
    return []


def discover(root: Path) -> list[dict]:
    """
    One item per challenge directory, or per nested candidate when the children are not the challenges.
    """
    if not root.is_dir():
        fail(f"source is not a directory: {root}")

    children = _child_dirs(root)
    if not _direct(root):
        leaves: list[Path] = []
        for child in children:
            leaves.extend(_expand(child))

        if (root / "contest.yaml").is_file() or len(leaves) >= 2:
            items: list[dict] = []
            for leaf in leaves:
                if (leaf / "challenge.yaml").is_file():
                    items.append({"kind": "ready", "path": leaf, "name": leaf.name})
                else:
                    items.append({"kind": "convert", "path": leaf, "name": leaf.name})
            if items:
                return items

    holders  = [child for child in children if candidates(child)]
    if (root / "contest.yaml").is_file() or len(holders) >= 2:
        items: list[dict] = []
        for child in children:
            if (child / "challenge.yaml").is_file():
                items.append({"kind": "ready", "path": child, "name": child.name})
            elif candidates(child):
                items.append({"kind": "convert", "path": child, "name": child.name})
        return items

    found = candidates(root)
    if len(found) > 1:
        items = []
        for candidate in found:
            if candidate["path"] == ".":
                items.append({"kind": "convert", "path": root, "name": root.name})
            else:
                path = root / candidate["path"]
                items.append({"kind": "convert", "path": path, "name": path.name})
        return items

    if (root / "challenge.yaml").is_file():
        return [{"kind": "ready", "path": root, "name": root.name}]
    return [{"kind": "convert", "path": root, "name": root.name}]


def convert_batch(
    source:         str,
    *,
    author:         str     | None = None,
    contest:        str     | None = None,
    auto:           bool           = False,
    dest:           str     | None = None,
    title:          str     | None = None,
    kind:           str            = "open",
    starts_at:      str     | None = None,
    ends_at:        str     | None = None,
    description:    str            = "",
    participation:  str     | None = None,
    beside:         bool           = False,
    beside_from:    str     | None = None,
    state:          str     | None = None,
    force:          bool           = False,
    ref:            str     | None = None,
    subdir:         str     | None = None,
    decisions:      dict    | None = None,
    with_ci:        bool           = True,
) -> tuple[dict, int]:
    """Convert each discovered challenge. Return the JSON body and the exit code."""
    destination = Path(dest).expanduser().resolve() if dest else None
    if destination is not None and not contest:
        fail("hg contest convert --dest needs --contest")
    chosen = decisions or {}

    with tempfile.TemporaryDirectory(prefix="hg-convert-batch-") as work:
        root  = materialize(source, ref, subdir, Path(work))
        items = _assign(discover(root))
        if not items:
            fail("no challenges found")
        unknown = sorted(set(chosen) - {item["id"] for item in items})
        if unknown:
            fail(f"decision challenges not in this source: {', '.join(unknown)}")
        if destination is not None:
            _prepare_dest(
                destination,
                contest or "",
                title       = title,
                kind        = kind,
                starts_at   = starts_at,
                ends_at     = ends_at,
                description     = description,
                participation   = participation,
                with_ci         = with_ci,
            )
        results = []
        staging = Path(work)
        for item in items:
            body = _one(
                item,
                author      = author,
                contest     = contest,
                beside      = beside,
                beside_from = beside_from,
                state       = state,
                force       = force,
                auto        = auto,
                decision    = chosen.get(item["id"]),
                dest        = destination,
            )
            tree = body.get("tree")
            if destination is None and isinstance(tree, str) and _inside(Path(tree), staging):
                body["tree"] = str(_retain(Path(tree), item["id"], state))
            results.append(body)

    status, code = _outcome(results)
    payload = {
        "status":  status,
        "contest": contest or "",
        "dest":    str(destination) if destination is not None else "",
        "items":   results,
    }
    if status == "review":
        payload["scope"] = "challenges"
    return payload, code
