"""Shared flag and help text helpers for the parser modules."""

from __future__ import annotations

from hg.complete    import Completer, Value
import argparse


def _flag(
    parser:         argparse.ArgumentParser,
    *flags:         str,
    completer:      Completer   | None = None,
    help:           str         | None = None,
    **kwargs:       object,
) -> None:
    """
    Register a flag whose value the shell can complete.

    Every value that is a base name, a contest type, or a path on disk goes
    through here, so `hg __complete` offers the same list the command reads.
    """
    parser.add_argument(*flags, action=Value, completer=completer, help=help, **kwargs)


_CONTEST_TYPES  = "open, mini-open, public-competition, private-competition, or hiring-test"
_PARTICIPATION  = "individual or team. Defaults to the type's default"
_CONTEST_PATH   = "Contest directory. Defaults to the current directory"
_CHALLENGE_PATH = "Challenge directory. Defaults to the current directory"



