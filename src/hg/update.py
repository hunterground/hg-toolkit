"""
Update a git checkout of HunterGround Toolkit with `git pull` from GitHub.

`hg update` finds the checkout `hg` was imported from, refuses to pull over
uncommitted local changes (unless `--force` is given), fast-forwards from
`origin` (or `--remote`/`--branch`), and refreshes the editable install with
`python -m pip install --no-deps -e .` so package metadata and entry points
match the pulled code. `--check` fetches and reports how far behind `HEAD` is
without merging or installing anything.
"""

from collections.abc    import Callable
from dataclasses        import dataclass, asdict
from pathlib            import Path
from hg.errors          import ToolError
from hg.release         import __version__, installed_version
import ast
import os
import shutil
import subprocess
import sys


GIT_TIMEOUT = 120.0
PIP_TIMEOUT = 300.0

# A runner receives the full argv (`git ...` or `python -m pip ...`) and returns
# (returncode, stdout, stderr). Tests substitute a fake runner.
Runner = Callable[[list[str]], tuple[int, str, str]]


@dataclass(frozen=True)
class UpdateResult:
    """What an update (or `--check`) found and did."""

    updated:            bool
    before:             str
    after:              str
    previous_version:   str
    version:            str
    remote:             str
    branch:             str
    behind:             int | None
    installed_refreshed: bool
    message:            str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def find_source_root(start: Path | None = None) -> Path:
    """Walk up from `src/hg` to the git checkout holding pyproject.toml."""
    here = (start or Path(__file__)).resolve()
    origin = here if here.is_dir() else here.parent
    for candidate in (origin, *origin.parents):
        if (candidate / "pyproject.toml").is_file():
            if (candidate / ".git").exists():
                return candidate
            raise ToolError(
                f"hg is installed from {candidate}, which is not a git checkout; "
                "hg update needs a git checkout to pull from GitHub. "
                "Update with: python3 -m pip install --upgrade --force-reinstall "
                "git+https://github.com/hunterground/hg-toolkit.git"
            )
    raise ToolError(
        "could not find the hg-toolkit git checkout on disk; "
        "clone https://github.com/hunterground/hg-toolkit and run pip install -e ."
    )


def source_version(root: Path) -> str:
    """Read `__version__` from the checkout on disk without importing it."""
    release_py = root / "src" / "hg" / "release.py"
    try:
        tree = ast.parse(release_py.read_text(encoding="utf-8"))
    except OSError:
        return __version__
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in node.targets
        ):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                return node.value.value
    return __version__


def _default_runner(cwd: Path) -> Runner:
    def run(argv: list[str]) -> tuple[int, str, str]:
        timeout = PIP_TIMEOUT if argv[1:3] == ["-m", "pip"] else GIT_TIMEOUT
        env = dict(os.environ)
        if argv and Path(argv[0]).name == "git":
            # Update runs unattended; never block waiting for a password prompt.
            env["GIT_TERMINAL_PROMPT"] = "0"
        try:
            completed = subprocess.run(
                argv,
                cwd            = cwd,
                check          = False,
                capture_output = True,
                text           = True,
                timeout        = timeout,
                stdin          = subprocess.DEVNULL,
                env            = env,
            )
        except FileNotFoundError:
            return 127, "", f"{argv[0]} not found on PATH"
        except subprocess.TimeoutExpired:
            return 124, "", f"{argv[0]} timed out after {timeout:g}s"
        except OSError as exc:
            return 1, "", str(exc)
        return completed.returncode, completed.stdout, completed.stderr
    return run


def _detail(stdout: str, stderr: str) -> str:
    lines = [line.strip() for line in (stderr or stdout).splitlines() if line.strip()]
    return "\n".join(lines[-5:]) if lines else "unknown error"


def _git(runner: Runner, argv: list[str]) -> tuple[int, str, str]:
    return runner(["git", *argv])


def update_toolkit(
    root:     Path | None = None,
    *,
    remote:   str         = "origin",
    branch:   str | None  = None,
    force:    bool        = False,
    check:    bool        = False,
    refresh:  bool        = True,
    runner:   Runner      | None = None,
) -> UpdateResult:
    """Pull from GitHub and refresh the editable install, or just check (`check=True`)."""
    root = (root or find_source_root()).resolve()
    if not (root / "pyproject.toml").is_file():
        raise ToolError(f"{root} does not contain pyproject.toml")

    if runner is None:
        if shutil.which("git") is None:
            raise ToolError("git is required for hg update but was not found on PATH")
        runner = _default_runner(root)

    code, out, err = _git(runner, ["rev-parse", "--is-inside-work-tree"])
    if code != 0 or out.strip() != "true":
        raise ToolError(f"{root} is not inside a git work tree: {_detail(out, err)}")

    if branch is None:
        code, out, err = _git(runner, ["symbolic-ref", "--short", "HEAD"])
        if code != 0 or not out.strip():
            raise ToolError(
                f"HEAD is detached in {root}; checkout a branch (e.g. git checkout main) before running hg update"
            )
        branch = out.strip()

    code, out, err = _git(runner, ["rev-parse", "HEAD"])
    if code != 0:
        raise ToolError(f"cannot read HEAD in {root}: {_detail(out, err)}")
    before = out.strip()
    before_short = before[:7]
    previous_version = source_version(root)

    if check:
        code, out, err = _git(runner, ["fetch", remote, branch])
        if code != 0:
            raise ToolError(f"git fetch {remote} {branch} failed:\n{_detail(out, err)}")
        target = f"{remote}/{branch}"
        code, out, err = _git(runner, ["rev-list", "--count", f"HEAD..{target}"])
        if code != 0:
            raise ToolError(f"cannot compare HEAD with {target}: {_detail(out, err)}")
        behind = int(out.strip() or "0")
        message = (
            f"{behind} commit(s) behind {target}"
            if behind
            else f"already up to date with {target} ({previous_version})"
        )
        return UpdateResult(
            updated            = False,
            before             = before,
            after              = before,
            previous_version   = previous_version,
            version            = previous_version,
            remote             = remote,
            branch             = branch,
            behind             = behind,
            installed_refreshed = False,
            message            = message,
        )

    if not force:
        code, out, err = _git(runner, ["status", "--porcelain"])
        if code != 0:
            raise ToolError(f"cannot read git status in {root}: {_detail(out, err)}")
        dirty = out.strip()
        if dirty:
            raise ToolError(
                f"uncommitted changes in {root}:\n{dirty}\n"
                "Commit or stash them first, or pass --force to pull anyway."
            )

    code, out, err = _git(runner, ["pull", "--ff-only", remote, branch])
    if code != 0:
        raise ToolError(f"git pull --ff-only {remote} {branch} failed:\n{_detail(out, err)}")

    code, out, err = _git(runner, ["rev-parse", "HEAD"])
    if code != 0:
        raise ToolError(f"cannot read HEAD after pull in {root}: {_detail(out, err)}")
    after = out.strip()
    version = source_version(root)
    updated = before != after

    # Refresh the editable install on a real pull, or when package metadata is
    # stale (e.g. version bumped in source after the editable install).
    install_refreshed = False
    installed = installed_version()
    metadata_stale = installed is not None and installed != version
    if refresh and (updated or force or metadata_stale):
        code, pout, perr = runner([
            sys.executable, "-m", "pip", "install", "--no-deps", "--no-input", "-e", str(root),
        ])
        if code != 0:
            raise ToolError(
                f"code updated to {after[:7]}, but refreshing the editable install failed:\n"
                f"{_detail(pout, perr)}\n"
                f"Run `{sys.executable} -m pip install --no-deps -e {root}` manually."
            )
        install_refreshed = True

    if updated:
        message = f"updated {previous_version} -> {version} ({before_short} -> {after[:7]})"
    else:
        message = f"already up to date ({version}, {after[:7]})"

    return UpdateResult(
        updated             = updated,
        before              = before,
        after               = after,
        previous_version    = previous_version,
        version             = version,
        remote              = remote,
        branch              = branch,
        behind              = 0,
        installed_refreshed = install_refreshed,
        message             = message,
    )
