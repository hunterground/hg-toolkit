"""
Generate ``docs/cli.md`` from the live ``hg`` argument parser tree.

Keeping the CLI reference generated from ``build_parser()`` means commands,
options, defaults, and examples in the documentation cannot drift from the
binary. ``tests/test_docs.py`` fails if the committed ``docs/cli.md`` is out
of date.

Regenerate from the repository root:

    PYTHONPATH=src python -m hg.docsite.cliref
"""

from __future__ import annotations

import argparse

from hg.help import (
    _help_text,
    _option_label,
    _options,
    _positional_token,
    _positionals,
    _shorts,
    _subparsers,
)


FRONTMATTER = """---
title: CLI reference
description: Every hg command, option, and example, generated from the argument parser.
order: 80
---
"""


def _cell(text: str) -> str:
    return text.replace("|", r"\|").replace("\n", " ").strip()


def _usage_line(parser: argparse.ArgumentParser) -> str:
    parts = [parser.prog]
    parts += [_positional_token(a) for a in _positionals(parser)]
    visible_opts = [a for a in _options(parser) if a.option_strings not in (["-h", "--help"], ["--help"])]
    if visible_opts:
        parts.append("[options]")
    return " ".join(parts)


def _default_note(action: argparse.Action) -> str:
    default = getattr(action, "default", None)
    if default in (None, "", False, argparse.SUPPRESS):
        return ""
    if isinstance(default, list):
        return ", ".join(str(d) for d in default)
    if isinstance(default, bool):
        return ""
    if isinstance(default, str) and len(default) > 40:
        return ""
    return str(default)


def _leaf_markdown(parser: argparse.ArgumentParser, heading_level: int) -> list[str]:
    lines: list[str] = []
    prefix = "#" * heading_level
    title = parser.prog
    lines.append(f"{prefix} `{title}`")
    lines.append("")
    summary = getattr(parser, "summary", "")
    if summary:
        lines.append(summary)
        lines.append("")
    lines.append("```sh")
    lines.append(_usage_line(parser))
    lines.append("```")
    lines.append("")

    positionals = _positionals(parser)
    if positionals:
        lines.append("| Argument | Description |")
        lines.append("| --- | --- |")
        for action in positionals:
            label = _positional_token(action)
            desc = _help_text(action.help)
            lines.append(f"| `{_cell(label)}` | {_cell(desc)} |")
        lines.append("")

    required: list[str] = []
    optional: list[str] = []
    pad_long = any(_shorts(a) for a in _options(parser))
    for action in _options(parser):
        if set(action.option_strings) <= {"-h", "--help"}:
            continue
        label = _option_label(action, pad_long=False).lstrip()
        desc = _help_text(action.help)
        default = _default_note(action)
        if default and default.lower() not in desc.lower():
            desc = f"{desc} Default: `{default}`." if desc else f"Default: `{default}`."
        if getattr(action, "required", False):
            required.append(f"| `{_cell(label)}` | {_cell(desc)} |")
        else:
            optional.append(f"| `{_cell(label)}` | {_cell(desc)} |")
    if required:
        lines.append("Required options:")
        lines.append("")
        lines.append("| Option | Description |")
        lines.append("| --- | --- |")
        lines += required
        lines.append("")
    if optional:
        lines.append("Options:")
        lines.append("")
        lines.append("| Option | Description |")
        lines.append("| --- | --- |")
        lines += optional
        lines.append("")

    example = getattr(parser, "example", "")
    if example:
        lines.append("```sh")
        lines += [line.strip() for line in example.splitlines() if line.strip()]
        lines.append("```")
        lines.append("")
    return lines


def render_cli_reference(parser: argparse.ArgumentParser | None = None) -> str:
    """Return the complete ``docs/cli.md`` Markdown for ``parser`` (or ``hg``)."""
    if parser is None:
        from hg.cli.parsers import build_parser
        parser = build_parser()

    lines: list[str] = [
        FRONTMATTER.rstrip(),
        "",
        "# CLI reference",
        "",
        "This page is generated from the `hg` argument parser (`src/hg/cli/parsers/`) by",
        "`src/hg/docsite/cliref.py`. Every command also accepts `-h` / `--help`, and `hg --version`",
        "prints the toolkit version. Shell completion is available via `hg completion`",
        "(see [Shell completion](toolkit.md#shell-completion)).",
        "",
        "## Command groups",
        "",
    ]

    root_sub = _subparsers(parser)
    assert root_sub is not None
    from hg.help import _SECTION_ORDER
    group_items: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for choice in root_sub._choices_actions:
        if choice.dest in seen or choice.dest.startswith("_"):
            continue
        seen.add(choice.dest)
        child = root_sub.choices[choice.dest]
        sub = _subparsers(child)
        if sub is None:
            continue
        group_items.append((getattr(child, "section", "") or "", child.prog, _help_text(choice.help)))
    section_rank = {s: i for i, s in enumerate(_SECTION_ORDER)}
    group_items.sort(key=lambda t: (section_rank.get(t[0], len(section_rank)), t[1]))
    for _sec, prog, help_text in group_items:
        lines.append(f"- [`{prog}`](#{_anchor(prog)}): {help_text}")

    # Direct top-level leaves in registration order, grouped by parser `section`.
    lines.append("")
    section_order: list[str] = []
    by_section: dict[str, list[argparse.ArgumentParser]] = {}
    groups: list[tuple[argparse.ArgumentParser, str]] = []
    for choice in root_sub._choices_actions:
        if choice.dest.startswith("_"):
            continue
        child = root_sub.choices[choice.dest]
        section = getattr(child, "section", "") or "Commands"
        if section not in by_section:
            by_section[section] = []
            section_order.append(section)
        if _subparsers(child) is None:
            by_section[section].append(child)
        else:
            groups.append((child, section))

    ordered_sections = [s for s in _SECTION_ORDER if s in section_order] + [
        s for s in section_order if s not in _SECTION_ORDER
    ]
    for section in ordered_sections:
        leaves = by_section[section]
        if not leaves:
            continue
        lines.append(f"### {section} commands")
        lines.append("")
        lines.append("| Command | Description |")
        lines.append("| --- | --- |")
        for child in leaves:
            lines.append(f"| [`{child.prog}`](#{_anchor(child.prog)}) | {_cell(_help_text(_short_help(child, root_sub)))} |")
        lines.append("")

    # Detailed entries: direct leaves first (grouped by section), then groups.
    for section in ordered_sections:
        leaves = by_section[section]
        if not leaves:
            continue
        lines.append(f"## {section}")
        lines.append("")
        for child in leaves:
            lines += _leaf_markdown(child, 3)

    for child, _section in groups:
        sub = _subparsers(child)
        assert sub is not None
        lines.append(f"## `{child.prog}`")
        lines.append("")
        summary = getattr(child, "summary", "")
        if summary:
            lines.append(summary)
            lines.append("")
        example = getattr(child, "example", "")
        if example:
            lines.append("```sh")
            lines += [line.strip() for line in example.splitlines() if line.strip()]
            lines.append("```")
            lines.append("")
        children_seen: set[str] = set()
        children: list[argparse.ArgumentParser] = []
        for choice in sub._choices_actions:
            if choice.dest.startswith("_") or choice.dest in children_seen:
                continue
            children_seen.add(choice.dest)
            children.append(sub.choices[choice.dest])
        children.sort(key=lambda p: p.prog)
        for leaf in children:
            if _subparsers(leaf) is None:
                lines += _leaf_markdown(leaf, 3)

    # The private completion engine command `hg __complete` is intentionally
    # omitted: it is hidden from help and used only by shell scripts.
    return "\n".join(lines).rstrip() + "\n"


def _short_help(child: argparse.ArgumentParser, root_sub: argparse._SubParsersAction) -> str:  # type: ignore[type-arg]
    leaf = child.prog.split()[-1]
    for choice in root_sub._choices_actions:
        if choice.dest == leaf:
            return _help_text(choice.help)
    return ""


def _anchor(prog: str) -> str:
    from hg.docsite.markdown import slugify
    return slugify(f"`{prog}`")


if __name__ == "__main__":
    import sys
    from pathlib import Path

    text = render_cli_reference()
    if "--stdout" in sys.argv[1:]:
        sys.stdout.write(text)
    else:
        target = Path(__file__).resolve().parents[3] / "docs" / "cli.md"
        target.write_text(text, encoding="utf-8")
        sys.stdout.write(f"wrote {target}\n")
