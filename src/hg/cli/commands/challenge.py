"""Local challenge authoring, validation, run, and inspection commands."""

from __future__ import annotations

from dataclasses    import asdict
from hg.build       import build_challenge
from hg.clean       import clean_challenge
from hg.compose     import load_compose, parse_services
from hg.digest      import digest_challenge
from hg.errors      import ToolError
from hg.fmt         import format_manifest
from hg.lint        import (
    MANIFEST_NAME,
    _relative_inside,
    challenge_root,
    check_challenge,
    load_manifest,
    require_lint,
)
from hg.run         import run_challenge, stop_challenge
from hg.scaffold    import create_challenge
from hg.solve       import solve_challenge
from hg.state       import read_state, write_state
from hg.status      import status_challenge
from hg.verify      import verify_challenge
from hg             import style
import argparse
import json
import subprocess
import sys
from pathlib        import Path


def _cmd_scaffold(args: argparse.Namespace) -> None:
    dest = create_challenge(
        base_name    = args.base,
        challenge_id = args.id,
        dest         = Path(args.dest),
        title        = args.title,
        author       = args.author,
        category     = args.category,
        with_ci      = not args.no_ci,
    )
    style.ok("created ", style.value(dest))


def _cmd_lint(args: argparse.Namespace) -> None:
    root   = challenge_root(Path(args.path) if args.path else None)
    result = check_challenge(root, strict=args.strict)

    if getattr(args, "json", False):
        print(json.dumps({
            "ok":       not result.errors,
            "errors":   list(result.errors),
            "warnings": list(result.warnings),
        }, indent=2, sort_keys=True))
        if result.errors:
            sys.exit(1)
        return

    for warning in result.warnings:
        style.warn(warning)
    if result.errors:
        raise ToolError("\n".join(result.errors))
    style.ok("lint passed")


def _cmd_fmt(args: argparse.Namespace) -> None:
    root   = challenge_root(Path(args.path) if args.path else None)
    result = format_manifest(root, check=args.check)
    if args.check:
        if result.changed:
            raise ToolError("challenge.yaml is not formatted; run hg challenge fmt")
        style.ok("challenge.yaml is formatted")
        return
    if result.changed:
        style.ok("formatted ", style.value(str(root / MANIFEST_NAME)))
    else:
        style.ok("challenge.yaml is already formatted")


def _cmd_digest(args: argparse.Namespace) -> None:
    style.say(style.value(digest_challenge(Path(args.path) if args.path else None)))


def _cmd_build(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    tags = build_challenge(root)
    for tag in tags:
        style.say(style.dim("built"), "  ", style.value(tag))


def _cmd_run(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    result = run_challenge(root, timeout=args.timeout)
    write_state(
        root,
        {
            "connection":           result.connection,
            "host":                 result.host,
            "port":                 result.port,
            "entry_container":      result.entry_container,
            "entry_container_port": result.entry_container_port,
            "flags":                [asdict(flag)      for flag      in result.flags],
            "users":                [asdict(user)      for user      in result.users],
            "containers":           [asdict(container) for container in result.containers],
        },
    )
    rows: list[tuple[object, ...]] = []
    if result.connection:
        rows.append((style.dim("connection"), style.value(result.connection)))
    for flag in result.flags:
        rows.append((style.dim("flag"), style.label(flag.id), style.value(flag.content)))
    for user in result.users:
        who = f"{user.member} {user.name}".strip()
        rows.append((style.dim("user"), style.dim(who), style.value(user.password)))
    for container in result.containers:
        rows.append((style.dim("container"), style.dim(container.name), style.dim(container.image)))
    if rows:
        style.table(rows)


def _cmd_solve(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    timeout = args.timeout if args.timeout and args.timeout > 0 else None
    outcome = solve_challenge(
        root,
        args.script,
        host    = args.host,
        port    = args.port,
        timeout = timeout,
    )
    env = outcome.env
    for warning in outcome.warnings:
        style.warn(warning)
    if outcome.stdout:
        # Solver output is raw and must reach the pipe byte for byte, so it is
        # written straight through rather than rendered.
        sys.stdout.write(outcome.stdout)
        if not outcome.stdout.endswith("\n"):
            sys.stdout.write("\n")
    if outcome.stderr:
        sys.stderr.write(outcome.stderr)
        if not outcome.stderr.endswith("\n"):
            sys.stderr.write("\n")
    if env and env.port:
        style.dim_err(f"# target {env.connection}")
    if not outcome.ok:
        if outcome.timed_out:
            reason = f"solver timed out after {args.timeout:g}s" if args.timeout else "solver timed out"
        elif outcome.code != 0:
            reason = "solver exited non-zero"
        else:
            reason = "solver did not print the flag"
        style.fail(reason)
        sys.exit(1)


def _cmd_verify(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    solver_timeout = args.solver_timeout if args.solver_timeout and args.solver_timeout > 0 else None
    verify_challenge(
        root,
        timeout        = args.timeout,
        clean          = not args.keep,
        solver_timeout = solver_timeout,
    )
    if args.keep:
        style.ok("verified ", style.dim("(image kept)"))
    else:
        style.ok("verified")

def _cmd_status(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    report = status_challenge(root)
    if getattr(args, "json", False):
        payload = {
            "summary": report.summary,
            "challenge_id": report.challenge_id,
            "connection": report.connection,
            "flags": [{"id": flag_id, "content": content} for flag_id, content in report.flags],
            "users": [{"name": who, "password": password} for who, password in report.users],
            "containers": [
                {
                    "name": container.name,
                    "image": container.image,
                    "state": container.state,
                    "detail": container.detail,
                    "ports": container.ports,
                }
                for container in report.containers
            ],
            "networks": [{"name": name, "present": present} for name, present in report.networks],
            "health": report.health,
            "warnings": list(report.warnings),
            "ok": report.ok,
        }
        print(json.dumps(payload, indent=2))
        if not report.ok:
            sys.exit(1)
        return
    rows: list[tuple[object, ...]] = [
        (style.dim("status"), style.value(report.summary), style.dim(report.challenge_id)),
    ]
    if report.connection:
        rows.append((style.dim("connection"), style.value(report.connection)))
    for flag_id, content in report.flags:
        rows.append((style.dim("flag"), style.label(flag_id), style.value(content)))
    for who, password in report.users:
        rows.append((style.dim("user"), style.dim(who), style.value(password)))
    for container in report.containers:
        state = style.success(container.state) if container.state == "running" else style.dim(container.state)
        rows.append((
            style.dim("container"),
            style.dim(container.name),
            style.dim(container.image),
            state,
            style.dim(container.detail),
            style.dim(container.ports),
        ))
    for name, present in report.networks:
        rows.append((style.dim("network"), style.dim(name), style.dim("present" if present else "missing")))
    if report.health:
        health = style.success(report.health) if report.health == "ok" else style.dim(report.health)
        rows.append((style.dim("health"), health))
    if rows:
        style.table(rows)
    for warning in report.warnings:
        style.warn(warning)
    if not report.ok:
        sys.exit(1)


def _cmd_stop(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    for name in stop_challenge(root):
        style.say(style.dim("stopped"), "  ", style.dim(name))


def _cmd_clean(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    for tag in clean_challenge(root):
        style.say(style.dim("removed"), "  ", style.value(tag))


def _cmd_logs(args: argparse.Namespace) -> None:
    """Show logs for challenge containers from the recorded run or manifest graph."""
    root = challenge_root(Path(args.path) if args.path else None)
    from hg.state import read_state
    from hg.lint import load_manifest, _relative_inside
    from hg.compose import load_compose, parse_services
    state = read_state(root)
    names: list[str] = []
    if isinstance(state, dict):
        for container in state.get("containers") or []:
            if isinstance(container, dict) and isinstance(container.get("name"), str):
                names.append(container["name"])
    if not names:
        # Fall back to manifest-derived names.
        data = require_lint(root)
        spec = data["spec"]
        if spec.get("runtime") == "static":
            raise ToolError("a static challenge has no container logs")
        challenge_id = data["metadata"]["id"]
        if spec.get("spawn") == "compose":
            compose = spec.get("compose") if isinstance(spec.get("compose"), dict) else {}
            rel = compose.get("file") or "compose.yaml"
            path = _relative_inside(root, rel)
            if path is None:
                raise ToolError(f"compose file {rel!r} must stay inside the challenge root")
            services, errors = parse_services(load_compose(path))
            if errors:
                raise ToolError("\n".join(errors))
            names = [f"hg-{challenge_id}-{item.name}" for item in services]
        else:
            members = spec.get("hosts") if spec.get("runtime") == "scenario" else spec.get("services")
            names = [f"hg-{challenge_id}-{m['name']}" for m in (members or []) if isinstance(m, dict) and isinstance(m.get("name"), str)]

    if args.container:
        wanted = args.container
        # Allow short member name.
        if wanted not in names:
            prefixed = f"hg-{load_manifest(root).get('metadata', {}).get('id', '')}-{wanted}"
            if prefixed in names:
                wanted = prefixed
            else:
                raise ToolError(f"container {args.container!r} is not part of this challenge")
        names = [wanted]

    if not names:
        raise ToolError("no challenge containers found")

    argv = ["docker", "logs"]
    if args.follow:
        argv.append("--follow")
    if args.tail is not None:
        argv.extend(["--tail", str(args.tail)])

    failures = 0
    for name in names:
        if len(names) > 1:
            style.dim_err(f"==> {name} <==")
        completed = subprocess.run([*argv, name], check=False)
        if completed.returncode != 0:
            failures += 1
    if failures:
        raise ToolError("docker logs failed for one or more containers")
