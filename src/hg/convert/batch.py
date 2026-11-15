"""Convert every challenge in a source and, when asked, assemble a contest."""

from pathlib            import Path
from hg.contest         import create_contest_tree
from hg.convert.agents  import write_agents
from hg.convert.convert import finish
from hg.errors          import CommandExit, ToolError, fail
from hg.convert.ingest  import IGNORE_DIRS, ingest, materialize
from hg.convert.slugs   import next_free, slug_part
from hg.convert.state   import convert_workspace_only, library_root, locate, read_json, run_directory
import fcntl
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
    if dest.exists() and (dest / "contest.yaml").is_file():
        write_agents(dest, kind="contest")
        return
    if dest.exists() and not convert_workspace_only(dest):
        fail(f"destination has no contest.yaml: {dest}")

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
            allow_convert_workspace = convert_workspace_only(dest),
        )
    except ToolError as exc:
        fail(str(exc))
    write_agents(dest, kind="contest")


def _append_challenge(dest: Path, run_id: str) -> None:
    """Add one challenge path. Concurrent resumes share one lock around the rewrite."""
    path = dest / "contest.yaml"
    lock = dest / "contest.yaml.lock"
    with lock.open("a+") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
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


def _stash_port(target: Path) -> tuple[Path | None, list[tuple[str, bytes]]]:
    """Copy a ported service tree and agent solver files out of the destination."""
    services = target / "services"
    held: Path | None = None
    if services.is_dir():
        held = Path(tempfile.mkdtemp())
        shutil.copytree(services, held / "services")

    private: list[tuple[str, bytes]] = []
    for name in ("solve.sh", "writeup.md"):
        path = target / "private" / name
        if path.is_file():
            private.append((name, path.read_bytes()))
    return held, private


def _restore_port(target: Path, services: Path | None, private: list[tuple[str, bytes]]) -> None:
    if services is not None:
        restored = target / "services"
        if restored.exists():
            shutil.rmtree(restored)
        shutil.copytree(services / "services", restored)
        shutil.rmtree(services)
    if private:
        folder = target / "private"
        folder.mkdir(parents=True, exist_ok=True)
        for name, payload in private:
            (folder / name).write_bytes(payload)


def _place(source: Path, dest: Path, run_id: str, *, preserve: bool = False) -> str:
    """
    Copy the tree into the contest. A previous challenge.yaml is replaced.
    .hg/convert is the snapshot and is left in place.

    When preserve is set, an existing services tree and an existing
    private/solve.sh or private/writeup.md stay. The manifest still comes
    from the new tree.
    """
    target = dest / run_id
    agents = target / "AGENTS.md"
    kept   = agents.read_text(encoding="utf-8") if agents.is_file() else None
    held, private = _stash_port(target) if preserve and target.is_dir() else (None, [])
    convert = target / ".hg" / "convert"
    if target.exists():
        if not (target / "challenge.yaml").is_file() and not convert.is_dir():
            if held is not None:
                shutil.rmtree(held)
            fail(f"destination already exists: {target}")
        for child in list(target.iterdir()):
            if child.name == ".hg":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        shutil.copytree(source, target, ignore=_ignore, dirs_exist_ok=True)
    else:
        shutil.copytree(source, target, ignore=_ignore)
    _restore_port(target, held, private)
    if kept is not None:
        (target / "AGENTS.md").write_text(kept, encoding="utf-8")
    else:
        write_agents(target, kind="challenge")
    _append_challenge(dest, run_id)
    return str(target)


def _accepted_tree(directory: Path, run_id: str) -> dict | None:
    """The tree already written for this run, when resume has no new decision."""
    tree     = directory / "tree"
    accepted = directory / "accepted.json"
    if not (tree / "challenge.yaml").is_file() or not accepted.is_file():
        return None

    recorded = read_json(accepted)
    solver   = recorded.get("solver", "absent")
    return {
        "id":       run_id,
        "status":   "ok",
        "slug":     recorded.get("slug", run_id),
        "tree":     str(tree),
        "solver":   solver   if solver in {"stub", "upstream"} else "absent",
        "writeup":  "copied" if recorded.get("writeup")        else "absent",
    }


def _review_body(run_id: str, exc: CommandExit) -> dict:
    body = {"id": run_id, "status": "review", "findings": exc.payload.get("findings") or []}
    decision = exc.payload.get("decision")
    if decision:
        body["decision"] = decision
    return body


def published_origin(user_origin: str, root: Path, leaf: Path) -> str:
    """The source recorded on the challenge. A git URL stays the URL."""
    text = user_origin.strip()
    if not text:
        return str(leaf)
    if "://" in text or text.endswith(".git") or text.startswith("git@"):
        return text

    try:
        relative = leaf.resolve().relative_to(root.resolve())
    except ValueError:
        return text

    if relative == Path("."):
        return text
    return str(Path(text) / relative)


def _convert_one(
    path:           Path,
    run_id:         str,
    *,
    author:         str     | None,
    contest:        str     | None,
    beside:         bool,
    beside_from:    str     | None,
    state:          str     | None,
    dest:           Path    | None,
    origin:         str     | None,
    force:          bool,
    auto:           bool,
    decision:       dict    | None,
    contest_run:    str     | None,
) -> dict:
    if dest is not None:
        directory = run_directory(run_id, dest=dest)
    else:
        directory = locate(run_id, state=state)
    existing = (directory / "ingest.json").is_file()
    if existing and not force and decision is None:
        previous = _accepted_tree(directory, run_id)
        if previous is not None:
            return previous
    try:
        if not existing or force:
            ingest(
                str(path),
                run_id,
                contest     = contest,
                author      = author,
                beside      = beside,
                beside_from = beside_from,
                state       = state,
                dest        = dest,
                origin      = origin,
                force       = force,
                contest_run = contest_run,
            )
            if dest is not None:
                directory = run_directory(run_id, dest=dest)
            else:
                directory = locate(run_id, state=state)
        result = finish(directory, decision, auto=auto)
    except CommandExit as exc:
        if exc.code == 2:
            return _review_body(run_id, exc)
        return {"id": run_id, "status": "error", "message": exc.payload.get("message", "conversion failed")}

    body = {"id": run_id, "status": "ok", "slug": result["slug"], "tree": result["path"]}
    body["solver"]  = result.get("solver",  "absent")
    body["writeup"] = result.get("writeup", "absent")
    if "preserve" in result:
        body["preserve"] = bool(result["preserve"])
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
    origin:         str     | None,
    contest_run:    str     | None,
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
                dest        = dest,
                origin      = origin,
                force       = force,
                auto        = auto,
                decision    = decision,
                contest_run = contest_run,
            )
            if body["status"] != "ok":
                return body
            tree = Path(body["tree"])
        if dest is not None:
            if "preserve" in body:
                keep = bool(body.pop("preserve")) and not force
            else:
                keep = not force and (tree.parent / "template.json").is_file()
            body["tree"] = _place(tree, dest, run_id, preserve=keep)
        return body
    except CommandExit as exc:
        if exc.code == 2:
            return _review_body(run_id, exc)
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
    *,
    preserve:       bool = False,
) -> str:
    """Copy one converted challenge into a contest that already exists."""
    require_existing_contest(dest, contest)
    return _place(tree, dest, run_id, preserve=preserve)


def _direct(path: Path) -> bool:
    names = ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml")
    return any((path / name).is_file() for name in names)


# A nested Dockerfile under one of these names belongs to the parent challenge.
_BUILD_DIRS = {"app", "build", "deploy", "docker", "service", "services", "source", "src"}
_META_NAMES = {
    "copying",
    "license",
    "license.md",
    "license.txt",
    "makefile",
    "readme",
    "readme.md",
}


def _visible_file(path: Path) -> bool:
    return path.is_file() and not path.name.startswith(".")


def _direct_files(path: Path) -> bool:
    return any(_visible_file(item) for item in path.iterdir())


def _body_files(path: Path) -> bool:
    """Files other than a README, license, or Makefile."""
    return any(_visible_file(item) and item.name.lower() not in _META_NAMES for item in path.iterdir())


def _identity_file(path: Path) -> bool:
    """A README marks a directory as its own challenge rather than an asset folder."""
    return any(item.is_file() and item.name.lower() in {"readme", "readme.md"} for item in path.iterdir())


def _marked_challenge(path: Path) -> bool:
    """True when this directory is a challenge, not an asset folder inside one."""
    return _identity_file(path) or _direct(path) or (path / "challenge.yaml").is_file()


def _contains_docker(path: Path) -> bool:
    """True when path or a descendant is a Dockerfile, compose file, or challenge.yaml."""
    if _direct(path) or (path / "challenge.yaml").is_file():
        return True

    for child in path.rglob("*"):
        if not child.is_dir():
            continue

        relative = child.relative_to(path)
        if any(part in IGNORE_DIRS or part.startswith(".") for part in relative.parts):
            continue
        if _direct(child) or (child / "challenge.yaml").is_file():
            return True
    return False


def _expand_static(path: Path) -> list[Path]:
    """One static challenge, or one item per nested handout when this directory is a category."""
    children: list[Path] = []
    for child in _child_dirs(path):
        children.extend(_expand(child))

    if children and _identity_file(path) and not any(_marked_challenge(child) for child in children):
        return [path]
    if len(children) >= 2:
        return children
    if len(children) == 1:
        leaf = children[0]
        if _body_files(path) or (_direct_files(path) and not _identity_file(leaf)):
            return [path]
        return children

    if any(_visible_file(item) for item in path.rglob("*")):
        return [path]
    return []


def _expand(path: Path) -> list[Path]:
    """The challenges inside path. A category directory expands to its children."""
    if (path / "challenge.yaml").is_file() or _direct(path):
        return [path]
    if not _contains_docker(path):
        return _expand_static(path)

    found: list[Path] = []
    for child in _child_dirs(path):
        found.extend(_expand(child))
    if len(found) == 1 and found[0].parent == path and found[0].name in _BUILD_DIRS:
        return [path]
    return found


def _record(leaf: Path) -> dict:
    kind = "ready" if (leaf / "challenge.yaml").is_file() else "convert"
    return {"kind": kind, "path": leaf, "name": leaf.name}


def discover(root: Path) -> list[dict]:
    """One item per challenge. A category expands, including when it holds one challenge."""
    if not root.is_dir():
        fail(f"source is not a directory: {root}")
    leaves = _expand(root)
    if not leaves:
        return [_record(root)]
    return [_record(leaf) for leaf in leaves]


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
    contest_run:    str     | None = None,
    origin:         str     | None = None,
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
            leaf = Path(item["path"])
            body = _one(
                item,
                author      = author,
                contest     = contest,
                beside      = beside if destination is None else False,
                beside_from = beside_from,
                state       = state if destination is None else None,
                force       = force,
                auto        = auto,
                decision    = chosen.get(item["id"]),
                dest        = destination,
                origin      = published_origin(origin, root, leaf) if origin else None,
                contest_run = contest_run,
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
