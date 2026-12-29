"""Command tree for the `hg` CLI, grouped by domain."""

from __future__ import annotations

from hg.cli.common            import _HelpParser
from hg.cli.parsers.account   import add_account_commands
from hg.cli.parsers.challenge import add_challenge_commands
from hg.cli.parsers.contest   import add_contest_commands
from hg.cli.parsers.docs      import add_docs_commands
from hg.cli.parsers.images    import add_catalog_commands
from hg.cli.parsers.shell     import add_shell_commands
from hg.cli.parsers.common    import _flag
from hg.convert.cli           import add_commands
from hg.release               import DISPLAY_NAME, PROG, SUMMARY, __version__


def build_parser() -> _HelpParser:
    """
    Build the `hg` command tree.

    The tree is the single source of truth for the command line: parsing
    arguments and completing a partial line both read it, so a new command is
    completable as soon as it is added here.
    """
    parser = _HelpParser(
        prog    = PROG,
        title   = f"{DISPLAY_NAME} ({PROG}) {__version__}",
        summary = SUMMARY,
        example = "hg challenge run --path ../web-xss-01",
    )
    parser.add_argument(
        "--version",
        action  = "version",
        version = f"%(prog)s {__version__}",
        help    = "Show the toolkit version and exit",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    add_account_commands(sub)
    contest_sub = add_contest_commands(sub)
    add_catalog_commands(sub)
    challenge_sub = add_challenge_commands(sub)
    add_shell_commands(sub)
    add_docs_commands(sub)

    # Conversion commands are registered by the converter module itself.
    add_commands(challenge_sub, contest_sub, _flag)
    return parser



