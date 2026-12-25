"""Contest commands."""

from __future__ import annotations

from hg.cli.commands import contests as cmd_contests
from hg.cli.parsers.common import _flag, _CONTEST_PATH, _CONTEST_TYPES, _PARTICIPATION
from hg.complete    import directories
from hg.convert.cli  import add_contest_text_flags
from hg.contest     import PARTICIPATIONS, contest_types
import argparse


def add_contest_commands(sub: argparse._SubParsersAction) -> argparse.ArgumentParser:  # type: ignore[type-arg]


        ## hg contest
        contest = sub.add_parser(
            "contest",
            help    = "Scaffold, check, and deploy a contest",
            summary = "Scaffold, check, and deploy a contest.",
            example = "hg contest scaffold --id spring-2026 --type open --dest ../spring-2026",
            section = "Contests",
        )
        contest_sub = contest.add_subparsers(dest="contest_command", required=True)

        ## hg contest create
        contest_create = contest_sub.add_parser(
            "create",
            help    = "Create a draft contest on the platform",
            summary = "Create a draft contest on the platform.",
            example = "\n".join((
                "hg contest create \\",
                "  --type private-competition \\",
                "  --slug acme-2026 \\",
                '  --title "Acme 2026" \\',
                "  --starts-at 2026-04-01T00:00:00Z \\",
                "  --ends-at 2026-04-03T00:00:00Z",
            )),
            section = "Platform",
        )
        contest_create.add_argument("--slug",        required=True, help="Contest slug")
        contest_create.add_argument("--title",       required=True, help="Contest title")
        contest_create.add_argument("--starts-at",   required=True, help="Start time, RFC 3339 (2026-04-01T00:00:00Z)")
        contest_create.add_argument("--ends-at",     required=True, help="End time, RFC 3339")
        contest_create.add_argument("--description", default="",    help="Contest description")
        contest_create.add_argument("--rules",       default="",    help="Contest rules")
        _flag(contest_create, "--type",
            dest      = "contest_type",
            required  = True,
            completer = tuple(contest_types()),
            help      = _CONTEST_TYPES,
        )
        _flag(contest_create, "--participation",
            completer = PARTICIPATIONS,
            help      = _PARTICIPATION,
        )
        contest_create.set_defaults(func=cmd_contests._cmd_contest_create)

        ## hg contest add-challenge
        contest_add = contest_sub.add_parser(
            "add-challenge",
            aliases = ["add"],
            help    = "Link a challenge that is already on the platform",
            summary = "Link a challenge that is already on the platform.",
            example = "hg contest add-challenge acme-2026 web-xss-01 --points 250",
            section = "Platform",
        )
        contest_add.add_argument("slug",      help="Contest slug")
        contest_add.add_argument("challenge", help="Platform challenge slug")
        _flag(contest_add, "--path", completer=directories,
              help="Local challenge tree. Points then default to metadata.value")
        contest_add.add_argument("--points",     type=int, help="Contest points. Required when --path is omitted")
        contest_add.add_argument("--sort-order", type=int, default=0, help="Position in the contest. Defaults to 0")
        contest_add.set_defaults(func=cmd_contests._cmd_contest_add)

        ## hg contest publish
        contest_publish = contest_sub.add_parser(
            "publish",
            help    = "Publish a contest so players can see it",
            summary = "Publish a contest so players can see it.",
            example = "hg contest publish spring-2026",
            section = "Platform",
        )
        contest_publish.add_argument("slug", help="Contest slug")
        contest_publish.set_defaults(func=cmd_contests._cmd_contest_publish)

        ## hg contest scaffold
        contest_scaffold = contest_sub.add_parser(
            "scaffold",
            aliases = ["new"],
            help    = "Write a contest tree from a type",
            summary = "Write a contest tree from a type.",
            example = "\n".join((
                "hg contest scaffold \\",
                "  --id spring-2026 \\",
                '  --title "Spring 2026" \\',
                "  --type open \\",
                "  --starts-at 2026-04-01T00:00:00Z \\",
                "  --ends-at 2026-04-03T00:00:00Z \\",
                "  --dest ../spring-2026",
            )),
            section = "Author",
        )
        contest_scaffold.add_argument("--id", required=True, help="Contest id, stored as metadata.id")
        add_contest_text_flags(contest_scaffold, type_required=True, when_required=True, flag=_flag)
        contest_scaffold.add_argument("--rules",       default="",    help="Contest rules")
        _flag(contest_scaffold, "--participation",
            completer = PARTICIPATIONS,
            help      = _PARTICIPATION,
        )
        _flag(contest_scaffold, "--dest", required=True, completer=directories, help="Directory to create")
        contest_scaffold.add_argument("--no-ci",
            action = "store_true",
            help   = "Skip the GitHub Actions build workflow",
        )
        contest_scaffold.set_defaults(func=cmd_contests._cmd_contest_scaffold)

        ## hg contest lint
        contest_lint = contest_sub.add_parser(
            "lint",
            help    = "Check contest.yaml and every challenge in it",
            summary = "Check contest.yaml and every challenge in it.",
            example = "hg contest lint --path ../spring-2026",
            section = "Author",
        )
        _flag(contest_lint, "--path", completer=directories, help=_CONTEST_PATH)
        contest_lint.add_argument("--strict",
            action = "store_true",
            help   = "Also run strict lint on every challenge",
        )
        contest_lint.set_defaults(func=cmd_contests._cmd_contest_lint)

        ## hg contest digest
        contest_digest = contest_sub.add_parser(
            "digest",
            help    = "Print the canonical contest manifest digest",
            summary = "Print the canonical contest manifest digest.",
            example = "hg contest digest --path ../spring-2026",
            section = "Author",
        )
        _flag(contest_digest, "--path", completer=directories, help=_CONTEST_PATH)
        contest_digest.set_defaults(func=cmd_contests._cmd_contest_digest)

        ## hg contest challenges
        contest_challenges = contest_sub.add_parser(
            "challenges",
            help    = "List discovered challenges, order, and points",
            summary = "List discovered challenges, order, and points.",
            example = "hg contest challenges --path ../spring-2026",
            section = "Author",
        )
        _flag(contest_challenges, "--path", completer=directories, help=_CONTEST_PATH)
        contest_challenges.add_argument("--json", action="store_true", help="Print challenges as JSON")
        contest_challenges.set_defaults(func=cmd_contests._cmd_contest_challenges)

        ## hg contest deploy
        contest_deploy = contest_sub.add_parser(
            "deploy",
            help    = "Push the contest, its challenges, and their handouts",
            summary = "Push the contest, its challenges, and their handouts.",
            example = "hg contest deploy --path ../spring-2026",
            section = "Platform",
        )
        _flag(contest_deploy, "--path", completer=directories, help=_CONTEST_PATH)
        contest_deploy.set_defaults(func=cmd_contests._cmd_contest_deploy)

        return contest_sub
