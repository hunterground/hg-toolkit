"""Parser registration for ``hg docs`` (documentation reader and HTML exporter)."""

from __future__ import annotations

from hg.cli.commands import docs as cmd_docs
from hg.docsite.site import DEFAULT_GITHUB_BASE, DEFAULT_SITE_TITLE
import argparse
from pathlib import Path


def add_docs_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]

    ## hg docs
    docs = sub.add_parser(
        "docs",
        help    = "Read, export, or serve the toolkit documentation",
        title   = "Documentation",
        summary = "Read the bundled docs, export a static HTML site, or serve a local preview.",
        example = "\n".join((
            "hg docs list",
            "hg docs export --output ./docs-site",
            "hg docs export --single-file --output toolkit-docs.html",
            "hg docs serve --port 8080",
        )),
        section = "Toolkit",
    )
    docs_sub = docs.add_subparsers(dest="docs_command", required=True)

    list_cmd = docs_sub.add_parser(
        "list",
        help    = "List the available documentation pages",
        summary = "List the available documentation pages.",
        example = "\n".join((
            "hg docs list",
            "hg docs list --json",
        )),
    )
    list_cmd.add_argument("--source", type=Path, metavar="dir", help="Documentation directory override (must contain index.md)")
    list_cmd.add_argument("--json", action="store_true", help="Print the page list as JSON")
    list_cmd.set_defaults(func=cmd_docs._cmd_docs_list)

    show = docs_sub.add_parser(
        "show",
        help    = "Print a documentation page as Markdown",
        summary = "Print a documentation page as Markdown.",
        example = "\n".join((
            "hg docs show manifest",
            "hg docs show examples/challenge",
            "hg docs show cli --out ./cli.md",
        )),
    )
    show.add_argument("page", nargs="?", default="index", help="Page slug such as index, manifest, or examples/challenge (default: index)")
    show.add_argument("--source", type=Path, metavar="dir", help="Documentation directory override (must contain index.md)")
    show.add_argument("--out", type=Path, metavar="file", help="Write the Markdown to a file instead of stdout")
    show.set_defaults(func=cmd_docs._cmd_docs_show)

    export = docs_sub.add_parser(
        "export",
        help    = "Export Markdown docs to a static HTML site or one HTML file",
        summary = "Export Markdown docs to a static HTML site or one self-contained HTML file.",
        example = "\n".join((
            "hg docs export --output ./docs-site",
            "hg docs export --single-file --output toolkit-docs.html",
            "hg docs export --output ./public --strict --json",
        )),
    )
    export.add_argument("-o", "--output", type=Path, metavar="dir", help="Output directory, or .html file with --single-file (default: site, or hg-docs.html)")
    export.add_argument("--single-file", action="store_true", help="Bundle every page into one self-contained HTML file")
    export.add_argument("--source", type=Path, metavar="dir", help="Documentation directory override (must contain index.md)")
    export.add_argument("--title", default=DEFAULT_SITE_TITLE, help=f"Site title shown in header and page titles. Default: {DEFAULT_SITE_TITLE}")
    export.add_argument("--github-base", default=DEFAULT_GITHUB_BASE, help="Base URL for links to files outside docs/. Default: toolkit GitHub main tree")
    export.add_argument("--strict", action="store_true", help="Exit with an error if any internal link or anchor is broken")
    export.add_argument("--json", action="store_true", help="Print the export result as JSON")
    export.set_defaults(func=cmd_docs._cmd_docs_export)

    serve = docs_sub.add_parser(
        "serve",
        help    = "Serve the documentation locally with live rebuild",
        summary = "Serve the documentation locally, rebuilding from Markdown on each request.",
        example = "\n".join((
            "hg docs serve",
            "hg docs serve --port 8080 --open",
        )),
    )
    serve.add_argument("--host", default="127.0.0.1", metavar="host", help="Bind address. Default: 127.0.0.1")
    serve.add_argument("--port", type=int, default=8000, help="Bind port (0 picks a free port). Default: 8000")
    serve.add_argument("--source", type=Path, metavar="dir", help="Documentation directory override (must contain index.md)")
    serve.add_argument("--title", default=DEFAULT_SITE_TITLE, help=f"Site title shown in header and page titles. Default: {DEFAULT_SITE_TITLE}")
    serve.add_argument("--github-base", default=DEFAULT_GITHUB_BASE, help="Base URL for links to files outside docs/. Default: toolkit GitHub main tree")
    serve.add_argument("--open", action="store_true", help="Open the preview URL in the default browser")
    serve.set_defaults(func=cmd_docs._cmd_docs_serve)
