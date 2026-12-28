"""Account, version, and toolkit diagnostic commands."""

from __future__ import annotations

from hg.cli.commands import account as cmd_account
import argparse


def add_account_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]


        ## hg login
        login = sub.add_parser(
            "login",
            help    = "Sign in with a password or store an API token",
            summary = "Sign in with a password or store an API token.",
            example = "\n".join((
                "hg login --email staff@example.com",
                "hg login --token",
            )),
            section = "Account",
        )
        login.add_argument("--url", help=argparse.SUPPRESS)
        account = login.add_mutually_exclusive_group(required=True)
        account.add_argument("--email", help="Account email")
        account.add_argument("--token", action="store_true", help="Prompt for an API token")
        login.set_defaults(func=cmd_account._cmd_login)

        ## hg logout
        logout = sub.add_parser(
            "logout",
            help    = "Sign out and remove the stored token",
            summary = "Sign out and remove the stored token.",
            example = "hg logout",
            section = "Account",
        )
        logout.set_defaults(func=cmd_account._cmd_logout)

        ## hg whoami
        whoami = sub.add_parser(
            "whoami",
            help    = "Show the signed-in account",
            summary = "Show the signed-in account.",
            example = "hg whoami",
            section = "Account",
        )
        whoami.add_argument("--json", action="store_true", help="Print the account as JSON")
        whoami.set_defaults(func=cmd_account._cmd_whoami)

        ## hg version
        version = sub.add_parser(
            "version",
            help    = "Show the toolkit version",
            summary = "Show the toolkit version.",
            example = "\n".join((
                "hg version",
                "hg version --short",
                "hg version --json",
            )),
            section = "Toolkit",
        )
        version.add_argument("--short", action="store_true", help="Print only the program name and version")
        version.add_argument("--json", action="store_true", help="Print release metadata as JSON")
        version.set_defaults(func=cmd_account._cmd_version)

        ## hg doctor
        doctor = sub.add_parser(
            "doctor",
            help    = "Check local authoring prerequisites",
            summary = "Check local authoring prerequisites and environment.",
            example = "hg doctor",
            section = "Toolkit",
        )
        doctor.add_argument("--json", action="store_true", help="Print the report as JSON")
        doctor.set_defaults(func=cmd_account._cmd_doctor)

        ## hg update
        update = sub.add_parser(
            "update",
            help    = "Update hg from GitHub with git pull",
            summary = "Update hg from GitHub with git pull and refresh the editable install.",
            example = "\n".join((
                "hg update",
                "hg update --check",
            )),
            section = "Toolkit",
        )
        update.add_argument("--check",
            action = "store_true",
            help   = "Fetch and report whether updates are available without pulling or installing",
        )
        update.add_argument("--remote", default="origin", help="Git remote to pull from. Defaults to origin")
        update.add_argument("--branch", help="Branch to pull. Defaults to the checkout's current branch")
        update.add_argument("--force",
            action = "store_true",
            help   = "Pull even when the toolkit checkout has uncommitted changes",
        )
        update.add_argument("--skip-install",
            action = "store_true",
            help   = "Skip the pip install -e refresh after git pull",
        )
        update.add_argument("--json", action="store_true", help="Print the update result as JSON")
        update.set_defaults(func=cmd_account._cmd_update)
