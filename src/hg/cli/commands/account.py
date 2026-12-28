"""Account, version, and environment check commands."""

from __future__ import annotations

from hg.api         import Session
from hg.config      import AUTH_API_TOKEN, config_home, load_profile
from hg.release     import (
    DISPLAY_NAME,
    PROG,
    __version__,
    installed_version,
    release_banner,
    release_dict,
)
from hg.update      import update_toolkit
from hg             import style
from hg.cli.common  import _session
from rich.text      import Text
import argparse
import getpass
import json
import shutil
import subprocess
import sys
from pathlib        import Path


def _cmd_login(args: argparse.Namespace) -> None:
    """Authenticate to the platform and store the credential for API access."""
    if args.token:
        token  = getpass.getpass("API token: ")
        prefix = Session.blank().login_token(args.url, token)
        style.ok("logged in with API token ", style.value(prefix))
        return

    password = getpass.getpass("Password: ")
    user     = Session.blank().login(args.url, args.email, password)
    style.ok("logged in as ", style.value(user.get("email") or args.email))


def _cmd_logout(_args: argparse.Namespace) -> None:
    """Revoke a staff session, or remove a stored API token from this machine."""
    if _session().logout() == AUTH_API_TOKEN:
        style.ok(
            "removed the stored API token; it remains valid on the server "
            "until revoked in the admin console"
        )
        return
    style.ok("logged out")


def _cmd_whoami(_args: argparse.Namespace) -> None:
    """Print the account information"""
    user = _session().whoami()
    if getattr(_args, "json", False):
        print(json.dumps(user, indent=2, sort_keys=True))
        return
    if user.get("auth") == "api token":
        style.table([
            (style.dim("auth"),   style.label(user["auth"])),
            (style.dim("prefix"), style.value(user.get("prefix", ""))),
        ])
        return
    style.table([
        (style.dim("email"),    style.value(user.get("email", ""))),
        (style.dim("username"), style.value(user.get("username", ""))),
        (style.dim("role"),     style.label(user.get("role", ""))),
    ])


def _cmd_version(args: argparse.Namespace) -> None:
    """Print the toolkit version and release metadata."""
    if getattr(args, "json", False):
        payload = release_dict(include_commit=True)
        payload["installed_version"] = installed_version()
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    if getattr(args, "short", False):
        style.say(style.value(f"{PROG} {__version__}"))
        return
    style.say(release_banner())


def _cmd_update(args: argparse.Namespace) -> None:
    """Pull the latest hg-toolkit code from GitHub and refresh the editable install."""
    result = update_toolkit(
        remote  = args.remote,
        branch  = args.branch,
        force   = args.force,
        check   = args.check,
        refresh = not args.skip_install,
    )
    if getattr(args, "json", False):
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
        return

    if args.check:
        if result.behind:
            style.say(style.value(result.message), style.dim(" — run hg update to install"))
        else:
            style.ok(result.message)
        return

    style.ok(result.message)
    if result.installed_refreshed:
        style.say(style.dim("refreshed editable install with "), style.value(sys.executable))


def _doctor_check(name: str, ok: bool, detail: str, *, warn_only: bool = False) -> dict:
    if ok:
        status = "ok"
    elif warn_only:
        status = "warn"
    else:
        status = "fail"
    return {"name": name, "status": status, "detail": detail}


def _run_probe(argv: list[str], timeout: float = 5.0) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return False, "not found"
    except subprocess.TimeoutExpired:
        return False, "timed out"
    except OSError as exc:
        return False, exc.strerror or str(exc)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip().splitlines()
        return False, detail[0] if detail else f"exit {completed.returncode}"
    detail = (completed.stdout or completed.stderr).strip().splitlines()
    return True, detail[0] if detail else "ok"


def _cmd_doctor(args: argparse.Namespace) -> None:
    """Check local prerequisites for authoring and publishing."""
    checks: list[dict] = []

    py_ok = sys.version_info >= (3, 11)
    checks.append(_doctor_check(
        "python",
        py_ok,
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
    ))

    docker_path = shutil.which("docker")
    checks.append(_doctor_check(
        "docker",
        bool(docker_path),
        docker_path or "docker not found on PATH (needed for image/scenario challenges)",
        warn_only=not bool(docker_path),
    ))
    if docker_path:
        ok, detail = _run_probe(["docker", "info", "--format", "{{.ServerVersion}}"])
        checks.append(_doctor_check("docker-daemon", ok, detail if ok else f"cannot connect: {detail}"))
        ok, detail = _run_probe(["docker", "buildx", "version"])
        checks.append(_doctor_check("docker-buildx", ok, detail))
    else:
        checks.append(_doctor_check("docker-daemon", False, "skipped (docker not installed)", warn_only=True))
        checks.append(_doctor_check("docker-buildx", False, "skipped (docker not installed)", warn_only=True))

    git_path = shutil.which("git")
    if git_path:
        ok, detail = _run_probe(["git", "--version"])
        checks.append(_doctor_check("git", ok, detail))
    else:
        checks.append(_doctor_check("git", False, "git not found on PATH", warn_only=True))

    keyring_ok = False
    try:
        from hg.credentials import keyring_available
        keyring_ok = keyring_available()
    except Exception:
        keyring_ok = False
    checks.append(_doctor_check(
        "keyring",
        keyring_ok,
        "OS keychain available" if keyring_ok else "no OS keychain; credentials will fall back to a local file",
        warn_only=True,
    ))

    profile = load_profile(config_home())
    if profile is None:
        checks.append(_doctor_check("login", False, "no stored profile (run `hg login --email <email>` when publishing)", warn_only=True))
    else:
        who = profile.email or profile.auth
        checks.append(_doctor_check("login", True, f"{who} @ {profile.url} ({profile.auth})"))

    cwd = Path.cwd()
    has_challenge = (cwd / "challenge.yaml").is_file()
    has_contest = (cwd / "contest.yaml").is_file()
    if has_challenge:
        checks.append(_doctor_check("workspace", True, "challenge.yaml found in current directory"))
    elif has_contest:
        checks.append(_doctor_check("workspace", True, "contest.yaml found in current directory"))
    else:
        checks.append(_doctor_check("workspace", False, "no challenge.yaml or contest.yaml in current directory", warn_only=True))

    report = {
        "version": __version__,
        "release": release_dict(),
        "ok": not any(item["status"] == "fail" for item in checks),
        "checks": checks,
    }

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        if not report["ok"]:
            sys.exit(1)
        return

    style.say(style.value(f"{DISPLAY_NAME} ({PROG}) {__version__}"), style.dim(" doctor"))
    rows = []
    for item in checks:
        status = item["status"]
        if status == "ok":
            mark = style.success("ok")
        elif status == "warn":
            mark = style.label("warn")
        else:
            mark = Text("fail", style="bold red")
        rows.append((mark, style.dim(item["name"]), style.dim(item["detail"])))
    style.table(rows, header=("STATUS", "CHECK", "DETAIL"))
    if not report["ok"]:
        sys.exit(1)
