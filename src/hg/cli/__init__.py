"""CLI package for the `hg` command."""

from hg.cli.parsers import build_parser
from hg.cli.main    import main

__all__ = ["build_parser", "main"]
