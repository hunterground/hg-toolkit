"""Publishing commands for challenges and handouts."""

from __future__ import annotations

from hg.errors      import ToolError
from hg.lint        import challenge_root
from hg.remote      import push_challenge, push_material, upload_handout
from hg             import style
from hg.cli.common  import _session
import argparse
from pathlib        import Path


def _cmd_push(args: argparse.Namespace) -> None:
    root = challenge_root(Path(args.path) if args.path else None)
    client = _session().client()
    action, data = push_challenge(
        client,
        root,
        image      = args.image,
        difficulty = args.difficulty,
        publish    = args.publish,
    )
    style.ok(
        style.value(action),
        " ",
        style.value(data.get("slug", "")),
        " ",
        style.dim(data.get("status", "")),
    )
    handout = Path(args.file) if args.file else None
    try:
        uploaded = upload_handout(client, root, handout, progress=_part_progress)
    except ToolError as exc:
        raise ToolError(f"{root.name}: challenge record {action}; {exc}") from exc
    if uploaded is not None:
        name, size = uploaded
        style.ok("uploaded ", style.value(name), " (", style.label(size), " bytes)")


def _part_progress(done: int, total: int) -> None:
    """Report a large handout part by part; a small one is one request and reports nothing."""
    style.dim_err(f"uploaded part {done}/{total}")


def _cmd_material(args: argparse.Namespace) -> None:
    name, size = push_material(
        _session().client(),
        challenge_root(Path(args.path)  if args.path else None),
        Path(args.file)                 if args.file else None,
        progress = _part_progress,
    )
    style.ok("uploaded ", style.value(name), " (", style.label(size), " bytes)")
