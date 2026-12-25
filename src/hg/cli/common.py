"""Shared parser, help rendering, and session helpers for the `hg` CLI."""

from __future__ import annotations

from hg.api     import Session
from hg.help    import error_body, humanize, render, terminal_width
from hg         import style
import argparse
import sys


class _HelpParser(argparse.ArgumentParser):
    """
    Argument parser with a short usage line, grouped commands, and an example.

    `summary` is the sentence at the top of `--help`. `example` is the
    trailing examples block. `section` is the heading this command is listed
    under in its parent's help. A missing or unknown command repeats the
    summary and the example, so the error still shows what to run.
    """

    _leaf: "_HelpParser"

    def __init__(self,
        *args:      object,
        title:      str = "",
        summary:    str = "",
        example:    str = "",
        section:    str = "",
        **kwargs:   object,
    ) -> None:
        kwargs.setdefault("formatter_class", argparse.RawDescriptionHelpFormatter)
        super().__init__(*args, **kwargs)
        self.title = title
        self.summary = summary
        self.example = example
        self.section = section

    def parse_known_args(self, args=None, namespace=None):  # type: ignore[no-untyped-def]
        _HelpParser._leaf = self
        return super().parse_known_args(args, namespace)

    def parse_args(self, args=None, namespace=None):  # type: ignore[no-untyped-def]
        args, argv = self.parse_known_args(args, namespace)
        if argv:
            _HelpParser._leaf.error("unrecognized arguments: " + " ".join(argv))
        return args

    def format_help(self) -> str:
        return render(self, width=terminal_width(sys.stdout))

    def print_help(self, file: object = None) -> None:
        stream = sys.stdout if file is None else file
        text = render(self, width=terminal_width(stream))
        _write_help(stream, text)

    def error(self, message: str) -> None:
        style.fail(f"{self.prog}: {humanize(message)}")
        sys.stderr.write(error_body(self, width=terminal_width(sys.stderr)))
        self.exit(2)


def _session() -> Session:
    return Session.open()


def _write_help(stream: object, text: str) -> None:
    """Write help, with section headings in bold when the stream is a terminal."""
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty) or not isatty():
        stream.write(text)  # type: ignore[attr-defined]
        return

    from rich.console import Console
    from rich.text    import Text

    console = Console(file=stream, markup=False, highlight=False, soft_wrap=True)
    first = True
    for line in text.splitlines():
        if first and line.strip():
            console.print(Text(line, style="bold"))
            first = False
            continue
        if line.endswith(":") and line == line.lstrip() and line.strip():
            console.print(Text(line, style="bold"))
            continue
        console.print(line)



