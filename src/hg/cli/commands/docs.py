"""Handlers for ``hg docs`` (list, show, export, and serve documentation)."""

from __future__ import annotations

from hg.docsite.site import export_docs, find_docs_dir, load_docs, serve_docs
from hg.errors       import ToolError
from hg             import style
import argparse
import json
import sys
from pathlib        import Path


def _resolve_page_key(raw: str) -> str:
    value = raw.strip().replace("\\", "/")
    if value.endswith(".html"):
        value = value[:-5]
    if value.endswith(".md"):
        value = value[:-3]
    return value.strip("/") or "index"


def _cmd_docs_list(args: argparse.Namespace) -> None:
    """List the available documentation pages."""
    docset = load_docs(find_docs_dir(args.source))
    rows = [
        {
            "slug":   page.key,
            "title":  page.title,
            "path":   str(page.source),
            "source": page.rel_md,
        }
        for page in sorted(docset.pages, key=lambda p: (0 if p.key == "index" else 1, p.key))
    ]
    if args.json:
        sys.stdout.write(json.dumps(rows, indent=2) + "\n")
        return
    width = max([len(r["slug"]) for r in rows] + [4])
    for row in rows:
        sys.stdout.write(f"{row['slug'].ljust(width)}  {row['title']}\n")


def _cmd_docs_show(args: argparse.Namespace) -> None:
    """Print one documentation page's Markdown to stdout or a file."""
    docs_dir = find_docs_dir(args.source)
    docset = load_docs(docs_dir)
    key = _resolve_page_key(args.page)
    page = docset.by_key.get(key)
    if page is None and f"{key}/index" in docset.by_key:
        page = docset.by_key[f"{key}/index"]
    if page is None:
        known = ", ".join(sorted(docset.by_key))
        raise ToolError(f"unknown documentation page {args.page!r}. Available: {known}")

    text = page.source.read_text(encoding="utf-8")
    if args.out is not None:
        dest = args.out.expanduser()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        style.ok("wrote ", style.value(str(dest)))
    else:
        sys.stdout.write(text)


def _cmd_docs_export(args: argparse.Namespace) -> None:
    """Export the documentation to a static HTML site or single HTML file."""
    out = args.output
    if out is None:
        out = Path("hg-docs.html") if args.single_file else Path("site")
    report = export_docs(
        output=out,
        source=args.source,
        single_file=args.single_file,
        site_title=args.title,
        github_base=args.github_base,
        strict=args.strict,
    )
    for warning in report.warnings:
        style.warn(warning)
    if args.json:
        sys.stdout.write(
            json.dumps(
                {
                    "mode":     report.mode,
                    "output":   str(report.output),
                    "pages":    report.pages,
                    "files":    len(report.files),
                    "warnings": report.warnings,
                },
                indent=2,
            )
            + "\n"
        )
        return
    kind = "single HTML file" if report.mode == "single" else "static HTML site"
    style.ok(
        f"exported {report.pages} pages to {kind} at ",
        style.value(str(report.output)),
        f" ({len(report.files)} file(s))",
    )


def _cmd_docs_serve(args: argparse.Namespace) -> None:
    """Serve the documentation locally with live reload on browser refresh."""
    if args.port < 0 or args.port > 65535:
        raise ToolError(f"--port must be between 0 and 65535, got {args.port}")

    def _ready(url: str) -> None:
        sys.stderr.write(f"serving HunterGround Toolkit docs at {url} (rebuilt on refresh; Ctrl-C to stop)\n")
        sys.stderr.flush()

    serve_docs(
        source=args.source,
        host=args.host,
        port=args.port,
        site_title=args.title,
        github_base=args.github_base,
        open_browser=args.open,
        on_ready=_ready,
    )
