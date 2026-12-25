"""Contest administration and deployment commands."""

from __future__ import annotations

from hg.contest     import (
    contest_root,
    contest_type,
    create_contest_tree,
    digest_contest,
    discover_challenges,
    lint_contest,
)
from hg.errors      import ToolError
from hg.lint        import challenge_root
from hg.remote      import add_challenge, create_contest, deploy_contest, publish_contest
from hg             import style
from hg.cli.common  import _session
import argparse
import json
from pathlib        import Path


def _cmd_contest_create(args: argparse.Namespace) -> None:
    """
    Create a contest draft on platform via API.
    Contest must be published to be visible to the players.
    """
    resolved = contest_type(args.contest_type)
    participation = args.participation or resolved.default
    if participation not in resolved.allowed:
        allowed = ", ".join(resolved.allowed)
        raise ToolError(
            f"contest type {resolved.name!r} does not allow participation {participation!r} "
            f"(allowed: {allowed})"
        )
    data = create_contest(
        _session().client(),
        slug          = args.slug,
        title         = args.title,
        starts_at     = args.starts_at,
        ends_at       = args.ends_at,
        description   = args.description,
        rules         = args.rules,
        kind          = resolved.kind,
        mode          = resolved.mode,
        participation = participation,
    )
    style.ok("created ", style.value(data.get("slug", args.slug)))


def _cmd_contest_add(args: argparse.Namespace) -> None:
    """
    Link a challenge that is already on the platform.
    """
    root = challenge_root(Path(args.path)) if args.path else None
    linked = add_challenge(
        _session().client(),
        args.slug,
        args.challenge,
        root       = root,
        points     = args.points,
        sort_order = args.sort_order,
    )
    style.ok(
        "linked ",
        style.value(linked["challenge"]),
        " to ",
        style.value(linked["contest"]),
        " (",
        style.label(linked["points"]),
        " points)",
    )


def _cmd_contest_publish(args: argparse.Namespace) -> None:
    """
    Publish a contest
    """
    data = publish_contest(_session().client(), args.slug)
    style.ok("published ", style.value(data.get("slug") or args.slug))

## ---- Manifest Loading ----------------------------------------------------------------
def _cmd_contest_scaffold(args: argparse.Namespace) -> None:
    """
    Write a contest tree from a type.
    """
    dest = create_contest_tree(
        args.id,
        Path(args.dest),
        title         = args.title,
        kind          = args.contest_type,
        starts_at     = args.starts_at,
        ends_at       = args.ends_at,
        description   = args.description,
        rules         = args.rules,
        participation = args.participation,
        with_ci       = not args.no_ci,
    )
    style.ok("created ", style.value(dest))

def _cmd_contest_lint(args: argparse.Namespace) -> None:
    root   = contest_root(Path(args.path) if args.path else None)
    errors = lint_contest(root, strict=args.strict)
    if errors:
        raise ToolError("\n".join(errors))
    style.ok("lint passed")

def _cmd_contest_digest(args: argparse.Namespace) -> None:
    style.say(style.value(digest_contest(Path(args.path) if args.path else None)))

def _cmd_contest_challenges(args: argparse.Namespace) -> None:
    root = contest_root(Path(args.path) if args.path else None)
    lint_errors = lint_contest(root)
    if lint_errors:
        raise ToolError("\n".join(lint_errors))

    entries = discover_challenges(root)
    if getattr(args, "json", False):
        print(json.dumps([
            {
                "sort_order": entry.sort_order,
                "slug": entry.slug,
                "points": entry.points,
                "state": entry.state,
                "path": entry.path,
            }
            for entry in entries
        ], indent=2))
        return
    if not entries:
        style.say(style.dim("no challenges"))
        return
    style.table(
        [
            (
                style.dim(entry.sort_order),
                style.value(entry.slug),
                style.label(entry.points),
                style.dim(entry.state),
                style.dim(entry.path),
            )
            for entry in entries
        ],
        header = ("ORDER", "CHALLENGE", "POINTS", "STATE", "PATH"),
    )

def _cmd_contest_deploy(args: argparse.Namespace) -> None:
    root = contest_root(Path(args.path) if args.path else None)
    result = deploy_contest(_session().client(), root)
    if result["action"]:
        style.ok(style.value(result["action"]), " ", style.value(result["contest"]))

    for item in result["linked"]:
        style.ok(
            "linked ",
            style.value(item["challenge"]),
            " to ",
            style.value(item["contest"]),
            " (",
            style.label(item["points"]),
            " points)",
        )
        if item.get("handout"):
            style.ok(
                "uploaded ",
                style.value(item["handout"]),
                " (",
                style.label(item.get("handout_bytes", 0)),
                " bytes)",
            )
    if result["published"]:
        style.ok("published ", style.value(result["contest"]))
