"""
Run directories and the shared slug library.

A conversion with --dest keeps its snapshot under that tree's .hg/convert.
A conversion without --dest keeps it under the state root. The slug library
always lives under the state root.
"""

from pathlib        import Path
from hg.errors      import fail
import json
import os
import shutil


## Helper Functions ------------------------------------------------------------
def _source(env: dict | None) -> dict:
    return os.environ if env is None else env


def _explicit_root(source: dict) -> Path | None:
    raw = source.get("HG_STATE_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return None


def _placed(root: Path, run_id: str, *, contest: bool) -> Path:
    if contest:
        return root / "contests" / run_id
    return root / run_id


def _read_pointer(path: Path) -> Path | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Path(data["path"])


def _safe_run(run_id: str) -> None:
    if not run_id or run_id in {".", ".."} or "/" in run_id or "\\" in run_id:
        fail(f"cannot use run {run_id!r}")


def _marked(directory: Path, *, contest: bool) -> bool:
    name = "contest.json" if contest else "ingest.json"
    return (directory / name).is_file()


def library_root(env: dict | None = None) -> Path:
    """The known state root. The slug library always lives here."""
    source   = _source(env)
    explicit = _explicit_root(source)
    if explicit is not None:
        return explicit

    xdg = source.get("XDG_STATE_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "hg" / "convert"
    return Path.home() / ".local" / "state" / "hg" / "convert"


def slugs_path(env: dict | None = None) -> Path:
    return library_root(env) / "slugs.json"


def dest_workspace(dest: str | Path, run_id: str, *, contest: bool = False) -> Path:
    """The conversion workspace inside a destination tree."""
    root = Path(dest).expanduser().resolve()
    if contest:
        return root / ".hg" / "convert"
    _safe_run(run_id)
    return root / run_id / ".hg" / "convert"


def convert_workspace_only(dest: Path) -> bool:
    """True when dest holds a conversion workspace and nothing else."""
    if not dest.is_dir():
        return False

    entries = list(dest.iterdir())
    if len(entries) != 1 or entries[0].name != ".hg" or not entries[0].is_dir():
        return False

    inside = list(entries[0].iterdir())
    return len(inside) == 1 and inside[0].name == "convert" and inside[0].is_dir()


def run_directory(
    run_id:     str,
    *,
    source:     str         | None = None,
    beside:     bool               = False,
    state:      str         | None = None,
    contest:    bool               = False,
    dest:       str  | Path | None = None,
    env:        dict        | None = None,
) -> Path:
    """
    Where this run's snapshot, plan, and tree are stored.

    --dest wins. --beside and --state apply only when there is no destination.
    """
    if dest:
        return dest_workspace(dest, run_id, contest=contest)
    if beside and state:
        fail("--beside and --state cannot both be set")
    if beside:
        if not source or "://" in source or source.endswith(".git"):
            fail("--beside needs a local source directory")

        path = Path(source).expanduser()
        if not path.is_dir():
            fail(f"source is not a directory: {source}")
        return _placed(path.resolve().parent / ".hg" / "convert", run_id, contest=contest)

    if state:
        return _placed(Path(state).expanduser(), run_id, contest=contest)
    return _placed(library_root(env), run_id, contest=contest)


def pointer_path(run_id: str, env: dict | None = None, *, contest: bool = False) -> Path:
    root = library_root(env) / "runs"
    if contest:
        root = root / "contests"
    return root / f"{run_id}.json"


def remember(run_id: str, directory: Path, env: dict | None = None, *, contest: bool = False) -> None:
    path = pointer_path(run_id, env, contest=contest)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"id": run_id, "path": str(directory)}, indent=2) + "\n",
        encoding="utf-8",
    )


def forget(
    run_id:     str,
    *,
    state:      str  | None = None,
    contest:    bool        = False,
    env:        dict | None = None,
) -> None:
    """Remove a finished run and its pointer. The destination tree is left alone."""
    _safe_run(run_id)

    directory = locate(run_id, state=state, contest=contest, env=env)
    if directory.exists():
        shutil.rmtree(directory)

    pointer = pointer_path(run_id, env, contest=contest)
    if pointer.is_file():
        pointer.unlink()


def _drop_pointer(run_id: str, *, contest: bool, env: dict | None) -> None:
    """A destination run is found from --dest, so the state pointer is dropped."""
    pointer = pointer_path(run_id, env, contest=contest)
    if pointer.is_file():
        pointer.unlink()


def adopt(
    directory:  Path,
    dest:       str | Path,
    run_id:     str,
    *,
    contest:    bool        = False,
    env:        dict | None = None,
) -> Path:
    """Move an external run under the destination. A run already there stays."""
    target = dest_workspace(dest, run_id, contest=contest)
    if directory.resolve() == target.resolve():
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    shutil.move(str(directory), str(target))
    _drop_pointer(run_id, contest=contest, env=env)
    return target


def release_convert(directory: Path) -> None:
    """Remove one .hg/convert directory. Leave .hg/run.json in place."""
    if directory.name != "convert" or directory.parent.name != ".hg":
        fail(f"cannot release {directory}")
    if directory.exists():
        shutil.rmtree(directory)


def release_challenge(dest: str | Path, run_id: str, env: dict | None = None) -> Path:
    """Remove one challenge snapshot from a destination tree."""
    directory = dest_workspace(dest, run_id)
    if not directory.is_dir():
        fail(f"no convert workspace for {run_id}", path=str(directory))
    release_convert(directory)
    _drop_pointer(run_id, contest=False, env=env)
    return directory


def release_contest(dest: str | Path, workspace: str, env: dict | None = None) -> Path:
    """Remove the contest snapshot and the challenge snapshots it created."""
    root = Path(dest).expanduser().resolve()
    directory = dest_workspace(root, workspace, contest=True)
    if not _marked(directory, contest=True):
        fail(f"no contest snapshot for {workspace}", path=str(directory))
    if read_json(directory / "contest.json").get("id") != workspace:
        fail(f"no contest snapshot for {workspace}", path=str(directory))

    for child in sorted(root.iterdir(), key=lambda item: item.name):
        if not child.is_dir() or child.name.startswith("."):
            continue
        ingest = child / ".hg" / "convert" / "ingest.json"
        if not ingest.is_file():
            continue
        if read_json(ingest).get("contestRun") == workspace:
            release_convert(child / ".hg" / "convert")
            _drop_pointer(child.name, contest=False, env=env)

    release_convert(directory)
    _drop_pointer(workspace, contest=True, env=env)
    return directory


def locate(
    run_id:     str,
    *,
    state:      str         | None = None,
    contest:    bool               = False,
    dest:       str  | Path | None = None,
    env:        dict        | None = None,
) -> Path:
    """Find a run created earlier. A destination workspace wins, then --state, then the pointer."""
    if dest:
        placed = dest_workspace(dest, run_id, contest=contest)
        if _marked(placed, contest=contest):
            if contest and read_json(placed / "contest.json").get("id") != run_id:
                fail(f"no contest snapshot for {run_id}", path=str(placed))
            return placed

        remembered = _read_pointer(pointer_path(run_id, env, contest=contest))
        if remembered is not None and _marked(remembered, contest=contest):
            return remembered
        return placed

    if state:
        return _placed(Path(state).expanduser(), run_id, contest=contest)

    remembered = _read_pointer(pointer_path(run_id, env, contest=contest))
    if remembered is not None:
        return remembered
    return _placed(library_root(env), run_id, contest=contest)


def read_json(path: Path) -> dict:
    if not path.is_file():
        fail(f"missing {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        fail(f"{path} must be a JSON object")
    return data


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
