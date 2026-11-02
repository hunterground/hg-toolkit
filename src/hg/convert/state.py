"""Run directories and the shared slug library live outside the program tree."""

from pathlib        import Path
from hg.errors      import fail
import json
import os


def _source(env: dict | None) -> dict:
    return os.environ if env is None else env


def _explicit_root(source: dict) -> Path | None:
    raw = source.get("HG_STATE_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return None


def library_root(env: dict | None = None) -> Path:
    """The known state root. The slug library always lives here."""
    source = _source(env)
    explicit = _explicit_root(source)
    if explicit is not None:
        return explicit

    xdg = source.get("XDG_STATE_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "hg" / "convert"
    return Path.home() / ".local" / "state" / "hg" / "convert"


def slugs_path(env: dict | None = None) -> Path:
    return library_root(env) / "slugs.json"


def _placed(root: Path, run_id: str, *, contest: bool) -> Path:
    if contest:
        return root / "contests" / run_id
    return root / run_id


def run_directory(
    run_id:     str,
    *,
    source:     str  | None = None,
    beside:     bool        = False,
    state:      str  | None = None,
    contest:    bool        = False,
    env:        dict | None = None,
) -> Path:
    """Where this run's snapshot, plan, and tree are stored."""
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


def _read_pointer(path: Path) -> Path | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Path(data["path"])


def locate(
    run_id:     str,
    *,
    state:      str  | None = None,
    contest:    bool        = False,
    env:        dict | None = None,
) -> Path:
    """Find a run created earlier. --state overrides the remembered path."""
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
