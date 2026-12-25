"""Shell completion and the private completion engine command."""

from __future__ import annotations

from hg.complete        import COMMAND as COMPLETE_COMMAND, answer, script
import argparse
import sys


def _cmd_completion(args: argparse.Namespace) -> None:
    """Print the shell script, so the caller can eval or source it."""
    sys.stdout.write(script(args.shell))

# The arguments of the private command, parsed on its own.
#
# The command is not in the parser tree on purpose: it is not a command a user
# runs, so it stays out of the command list and out of the usage line. The
# scripts the toolkit prints are the only callers.
_COMPLETE = argparse.ArgumentParser(prog=f"hg {COMPLETE_COMMAND}", add_help=False)
_COMPLETE.add_argument("--current", default="")
# Everything after `--` is the line, passed through verbatim.
_COMPLETE.add_argument("tokens", nargs=argparse.REMAINDER)

def _cmd_complete(argv: list[str]) -> None:
    """
    Print the candidates for a partial line, one per line.

    A shell script calls this on every completion, so every failure prints
    nothing: a completion that cannot answer must not write over the prompt.
    """
    args   = _COMPLETE.parse_args(argv)
    tokens = args.tokens[1:] if args.tokens[:1] == ["--"] else args.tokens
    try:
        from hg.cli import build_parser
        sys.stdout.write(answer(build_parser(), tokens, args.current))
    except Exception:
        return
    sys.stdout.flush()
