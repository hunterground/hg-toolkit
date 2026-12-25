"""Catalog and local image commands."""

from __future__ import annotations

from collections.abc    import Callable
from hg.catalog         import base_records, base_rows, builder_rows, search_bases
from hg.convert.cli     import print_payload
from hg.errors          import ToolError
from hg.images          import list_images, push_images
from hg.lint            import challenge_root
from hg.pull            import pull_bases, pull_builders
from hg.remove          import (
    ImageRemoveError,
    clean_bases,
    clean_builders,
    remove_bases,
    remove_builders,
)
from hg                 import style
import argparse
import json
from pathlib            import Path


def _cmd_bases(args: argparse.Namespace) -> None:
    rows = [
        {
            "name": name,
            "status": status,
            "listen": listen,
            "note": note,
        }
        for name, status, listen, note in base_rows()
    ]
    if getattr(args, "json", False):
        print(json.dumps(rows, indent=2))
        return
    style.table(
        [
            (
                style.value(item["name"]),
                style.success(item["status"]) if item["status"] == "scaffold" else style.dim(item["status"]),
                style.dim(item["listen"]),
                style.dim(item["note"]),
            )
            for item in rows
        ],
        header = ("BASE", "STATUS", "LISTEN", "NOTE"),
    )


def _cmd_bases_describe(args: argparse.Namespace) -> None:
    print_payload(base_records(args.name))


def _cmd_bases_search(args: argparse.Namespace) -> None:
    print_payload(search_bases(args.query))


def _cmd_bases_pull(args: argparse.Namespace) -> None:
    result = pull_bases(args.name or None)
    for tag in result.pulled:
        style.say(style.dim("pulled"), "  ", style.value(tag))
    if result.missing:
        listed = ", ".join(result.missing)
        raise ToolError(f"cannot fetch base image(s): {listed}")


def _cmd_builders(args: argparse.Namespace) -> None:
    rows = [
        {"name": name, "platforms": platforms, "note": note}
        for name, platforms, note in builder_rows()
    ]
    if getattr(args, "json", False):
        print(json.dumps(rows, indent=2))
        return
    style.table(
        [
            (style.value(item["name"]), style.dim(item["platforms"]), style.dim(item["note"]))
            for item in rows
        ],
        header = ("BUILDER", "PLATFORMS", "NOTE"),
    )


def _cmd_builders_pull(args: argparse.Namespace) -> None:
    result = pull_builders(args.name or None)
    for tag in result.pulled:
        style.say(style.dim("pulled"), "  ", style.value(tag))
    if result.missing:
        listed = ", ".join(result.missing)
        raise ToolError(f"cannot fetch builder image(s): {listed}")


def _say_removed(tags: tuple[str, ...]) -> None:
    for tag in tags:
        style.say(style.dim("removed"), "  ", style.value(tag))


def _finish_remove(action: Callable[[], tuple[str, ...]]) -> None:
    try:
        removed = action()
    except ImageRemoveError as exc:
        _say_removed(exc.removed)
        raise
    _say_removed(removed)


def _cmd_bases_remove(args: argparse.Namespace) -> None:
    _finish_remove(lambda: remove_bases(args.name))


def _cmd_bases_clean(_args: argparse.Namespace) -> None:
    _finish_remove(clean_bases)


def _cmd_builders_remove(args: argparse.Namespace) -> None:
    _finish_remove(lambda: remove_builders(args.name))


def _cmd_builders_clean(_args: argparse.Namespace) -> None:
    _finish_remove(clean_builders)


def _cmd_images_list(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    rows = list_images(root)
    if getattr(args, "json", False):
        print(json.dumps([
            {
                "member": row.member,
                "local": row.local,
                "present": row.present,
                "reference": row.reference,
            }
            for row in rows
        ], indent=2))
        return
    style.table(
        [
            (
                style.value(row.member),
                style.value(row.local) if row.present else style.dim(row.local),
                style.value(row.reference) if row.reference else style.dim("-"),
            )
            for row in rows
        ],
        header = ("MEMBER", "LOCAL", "REFERENCE"),
    )


def _cmd_images_push(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    for item in push_images(root, args.namespace):
        style.say(style.dim(item.member), "  ", style.value(item.reference))
