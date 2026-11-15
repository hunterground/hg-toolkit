"""Copy a local directory, git repository, or archive into an immutable snapshot."""

from pathlib            import Path
from hg.errors          import fail
from hg.convert.state   import read_json, remember, run_directory, write_json
import hashlib
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile



IGNORE_DIRS = {".git", ".hg-harness", "node_modules", ".hg"}
CANDIDATE_FILES = ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml")


## Helper Functions ------------------------------------------------------------
def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in IGNORE_DIRS}


def _hash_tree(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _contained(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _member_path(root: Path, name: str) -> Path:
    """The destination for one archive member. Names that leave root are refused."""
    text = name.replace("\\", "/")
    if text.startswith("/"):
        fail(f"archive member escapes the destination: {name}")

    parts = [part for part in text.split("/") if part not in {"", "."}]
    if ".." in parts:
        fail(f"archive member escapes the destination: {name}")
    if not parts:
        return root.resolve()

    target = root.joinpath(*parts).resolve()
    if not _contained(target, root):
        fail(f"archive member escapes the destination: {name}")
    return target


def _symlink_stays(root: Path, member: Path, linkname: str) -> None:
    """Refuse a symlink whose target resolves outside root."""
    if Path(linkname).is_absolute():
        fail(f"archive link escapes the destination: {linkname}")
    relative = member.resolve().relative_to(root.resolve()).parent / linkname
    _member_path(root, relative.as_posix())


def _write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)


def _extract_zip(archive: zipfile.ZipFile, destination: Path) -> None:
    links: list[tuple[Path, str]] = []
    for info in archive.infolist():
        name = info.filename
        if name.endswith("/"):
            _member_path(destination, name).mkdir(parents=True, exist_ok=True)
            continue

        target  = _member_path(destination, name)
        mode    = info.external_attr >> 16
        payload = archive.read(info)
        if stat.S_ISLNK(mode):
            linkname = payload.decode("utf-8", "surrogateescape")
            _symlink_stays(destination, target, linkname)
            links.append((target, linkname))
            continue
        _write_bytes(target, payload)

    for target, linkname in links:
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.symlink_to(linkname)
        except OSError:
            fail(f"archive link cannot be created: {target.name}")


def _extract_tar(archive: tarfile.TarFile, destination: Path) -> None:
    links: list[tuple[Path, tarfile.TarInfo]] = []
    for member in archive.getmembers():
        target = _member_path(destination, member.name)
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if member.issym():
            target.parent.mkdir(parents=True, exist_ok=True)
            _symlink_stays(destination, target, member.linkname or "")
            links.append((target, member))
            continue
        if member.islnk():
            _member_path(destination, member.linkname or "")
            links.append((target, member))
            continue
        if not member.isfile():
            fail(f"archive member is not a file or directory: {member.name}")

        reader = archive.extractfile(member)
        if reader is None:
            fail(f"archive member is not a file or directory: {member.name}")
        _write_bytes(target, reader.read())

    for target, member in links:
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            if member.issym():
                target.symlink_to(member.linkname)
                continue

            source = _member_path(destination, member.linkname or "")
            if not source.is_file():
                fail(f"archive link target is missing: {member.linkname}")
            os.link(source, target)
        except OSError:
            fail(f"archive link cannot be created: {target.name}")


def _git(source: str, ref: str | None, subdir: str | None, destination: Path) -> None:
    command = ["git", "clone", "--depth", "1"]
    if ref:
        command.extend(["--branch", ref])

    command.extend([source, str(destination)])
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "git clone failed").strip()
        fail(detail)

    if subdir:
        _take_subdir(destination, subdir)


def _take_subdir(destination: Path, subdir: str) -> None:
    """Keep one directory from the clone. The path must stay inside it."""
    parts = [part for part in subdir.replace("\\", "/").split("/") if part not in {"", "."}]
    if not parts or ".." in parts:
        fail(f"subdir {subdir} escapes the clone")

    root  = destination.resolve()
    inner = root.joinpath(*parts).resolve()
    try:
        inner.relative_to(root)
    except ValueError:
        fail(f"subdir {subdir} escapes the clone")
    if inner == root:
        fail("subdir must name a directory inside the clone")
    if not inner.is_dir():
        fail(f"subdir {subdir} is not in the clone")

    kept = destination.parent / f"{destination.name}-kept"
    inner.rename(kept)
    shutil.rmtree(destination)
    kept.rename(destination)


def _archive(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            _extract_zip(archive, destination)
        return

    if tarfile.is_tarfile(source):
        with tarfile.open(source) as archive:
            _extract_tar(archive, destination)
        return
    fail(f"not a tar or zip archive: {source}")


## Main Functions ------------------------------------------------------------
def candidates(snapshot: Path) -> list[dict]:
    found: list[dict] = []
    directories = [snapshot, *sorted(path for path in snapshot.rglob("*") if path.is_dir())]
    for directory in directories:
        if any(part in IGNORE_DIRS for part in directory.relative_to(snapshot).parts):
            continue

        names = {path.name for path in directory.iterdir() if path.is_file()}
        hits  = [name for name in CANDIDATE_FILES if name in names]
        if not hits:
            continue

        relative = directory.relative_to(snapshot).as_posix()
        found.append(
            {
                "id": "root" if relative == "." else relative,
                "path": relative if relative != "." else ".",
                "files": hits,
            }
        )
    return found


def materialize(source: str, ref: str | None, subdir: str | None, work: Path) -> Path:
    local = Path(source).expanduser()
    if local.exists():
        if local.is_dir():
            return local.resolve()

        staging = work / "archive"
        if staging.exists():
            shutil.rmtree(staging)
        _archive(local, staging)
        return staging

    if source.startswith(("http://", "https://", "git@", "ssh://")) or source.endswith(".git"):
        staging = work / "clone"
        if staging.exists():
            shutil.rmtree(staging)
        _git(source, ref, subdir, staging)
        return staging

    fail(f"source not found: {source}")
    return work


def ingest(
    source:         str,
    run_id:         str,
    *,
    contest:        str         | None = None,
    author:         str         | None = None,
    ref:            str         | None = None,
    subdir:         str         | None = None,
    beside:         bool               = False,
    beside_from:    str         | None = None,
    state:          str         | None = None,
    dest:           str  | Path | None = None,
    origin:         str         | None = None,
    force:          bool               = False,
    env:            dict        | None = None,
    contest_run:    str         | None = None,
) -> dict:
    directory = run_directory(
        run_id,
        source = beside_from or source,
        beside = beside,
        state  = state,
        dest   = dest,
        env    = env,
    )
    if directory.exists():
        if not force:
            fail(f"run already exists: {directory}", path=str(directory))
        shutil.rmtree(directory)
    directory.mkdir(parents=True, exist_ok=True)

    try:
        staged   = materialize(source, ref, subdir, directory)
        snapshot = directory / "snapshot"
        shutil.copytree(staged, snapshot, ignore=_ignore, dirs_exist_ok=True)
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise

    files = [path.relative_to(snapshot).as_posix() for path in snapshot.rglob("*") if path.is_file()]
    if any(path.startswith(".git/") or path == ".git" for path in files):
        fail("snapshot copied a .git directory")

    report = {
        "author":       author or "",
        "candidates":   candidates(snapshot),
        "contest":      contest or "",
        "files":        files,
        "hash":         _hash_tree(snapshot),
        "id":           run_id,
        "origin":       origin or source,
        "snapshot":     str(snapshot),
    }
    if contest_run:
        report["contestRun"] = contest_run

    write_json(directory / "ingest.json", report)
    if not dest:
        remember(run_id, directory, env)
    return {"status": "ok", "id": run_id, "path": str(directory), "candidates": report["candidates"], "hash": report["hash"]}


def load_ingest(directory: Path) -> dict:
    return read_json(directory / "ingest.json")
