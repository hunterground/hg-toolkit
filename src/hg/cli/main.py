"""Entry point for the `hg` command line."""

from __future__ import annotations

from hg.cli.commands.shell import _cmd_complete
from hg.cli.parsers    import build_parser
from hg.complete        import COMMAND as COMPLETE_COMMAND
from hg.convert.cli     import print_payload
from hg.errors          import CommandExit, ToolError
from hg                 import style
import sys


def main(argv: list[str] | None = None) -> None:
    # The private completion command is not in the tree, so it is handled
    # before the parser sees the line.
    words = list(sys.argv[1:] if argv is None else argv)
    if words[:1] == [COMPLETE_COMMAND]:
        _cmd_complete(words[1:])
        return

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except CommandExit as exc:
        print_payload(exc.payload)
        sys.exit(exc.code)
    except ToolError as exc:
        style.fail(exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
