"""Challenge authoring and publishing commands."""

from __future__ import annotations

from hg.catalog     import CATEGORIES, scaffold_bases
from hg.cli.commands import challenge as cmd
from hg.cli.commands import publish as cmd_publish
from hg.cli.parsers.common import _flag, _CHALLENGE_PATH
from hg.complete    import (
    Value,
    challenge_files,
    container_names,
    directories,
    files,
)
import argparse


_FLAG_HELP = "Override one dynamic flag's content as <id>=<content>; repeatable"

def add_challenge_commands(sub: argparse._SubParsersAction) -> argparse.ArgumentParser:  # type: ignore[type-arg]


        ## hg challenge
        challenge = sub.add_parser(
            "challenge",
            help    = "Scaffold, check, run, and publish a challenge",
            summary = "Scaffold, check, run, and publish a challenge.",
            example = "hg challenge scaffold --base web-nginx --id web-xss-01 --dest ../web-xss-01",
            section = "Challenges",
        )
        challenge_sub = challenge.add_subparsers(dest="challenge_command", required=True)

        ## hg challenge scaffold
        scaffold = challenge_sub.add_parser(
            "scaffold",
            aliases = ["new"],
            help    = "Write a new challenge tree",
            summary = "Write a new challenge tree. The default has no instance.",
            example = "hg challenge scaffold --base web-nginx --id web-xss-01 --dest ../web-xss-01",
            section = "Author",
        )
        _flag(scaffold, "--base", default="none", completer=scaffold_bases(),
              help = "Base with a template, such as web-nginx or range/debian. Defaults to none")
        scaffold.add_argument("--id",     required=True,    help="Challenge id, stored as metadata.id")
        _flag(scaffold, "--category", completer=sorted(CATEGORIES),
              help = "Platform category. Required when --base is none")
        _flag(scaffold, "--dest", required=True, completer=directories, help="Directory to create")
        scaffold.add_argument("--title",                    help="Challenge title. Defaults to the id")
        scaffold.add_argument("--author", default="author", help="Author name. Defaults to author")
        scaffold.add_argument("--no-ci",
            action = "store_true",
            help   = "Skip the GitHub Actions build workflow",
        )
        scaffold.set_defaults(func=cmd._cmd_scaffold)

        ## hg challenge lint
        lint = challenge_sub.add_parser(
            "lint",
            aliases = ["check"],
            help    = "Check a local challenge tree",
            summary = "Check a local challenge tree.",
            example = "hg challenge lint --path ../web-xss-01",
            section = "Author",
        )
        _flag(lint, "--path", completer=directories, help=_CHALLENGE_PATH)
        lint.add_argument("--strict",
            action  = "store_true",
            help    = "Also require base digests, a real writeup and solver, and git checks",
        )
        lint.add_argument("--fix",
            action  = "store_true",
            help    = "Repair script hygiene warnings: executable bit, CRLF endings, and missing shebang",
        )
        lint.add_argument("--json", action="store_true", help="Print errors and warnings as JSON")
        lint.set_defaults(func=cmd._cmd_lint)

        ## hg challenge fmt
        fmt = challenge_sub.add_parser(
            "fmt",
            aliases = ["format"],
            help    = "Normalize challenge.yaml formatting",
            summary = "Normalize challenge.yaml formatting without changing its meaning.",
            example = "hg challenge fmt --path ../web-xss-01",
            section = "Author",
        )
        _flag(fmt, "--path", completer=directories, help=_CHALLENGE_PATH)
        fmt.add_argument("--check",
            action  = "store_true",
            help    = "Only check whether challenge.yaml is formatted, without writing",
        )
        fmt.set_defaults(func=cmd._cmd_fmt)

        ## hg challenge digest
        digest = challenge_sub.add_parser(
            "digest",
            help    = "Print the canonical manifest digest",
            summary = "Print the canonical manifest digest.",
            example = "hg challenge digest --path ../web-xss-01",
            section = "Author",
        )
        _flag(digest, "--path", completer=directories, help=_CHALLENGE_PATH)
        digest.set_defaults(func=cmd._cmd_digest)

        ## hg challenge build
        build = challenge_sub.add_parser(
            "build",
            help    = "Build the challenge images",
            summary = "Build the challenge images with docker buildx and load them.",
            example = "hg challenge build --path ../web-xss-01",
            section = "Run",
        )
        _flag(build, "--path", completer=directories, help=_CHALLENGE_PATH)
        build.set_defaults(func=cmd._cmd_build)

        ## hg challenge run
        run = challenge_sub.add_parser(
            "run",
            help    = "Start the challenge locally",
            summary = "Start the challenge and inject a random flag into each dynamic slot.",
            example = "hg challenge run --path ../web-xss-01",
            section = "Run",
        )
        _flag(run, "--path", completer=directories, help=_CHALLENGE_PATH)
        run.add_argument("--timeout",
            type    = float,
            default = 60,
            help    = "Seconds to wait until the player entry is healthy. Defaults to 60",
        )
        run.add_argument("--flag",
            action  = "append",
            default = [],
            metavar = "id=content",
            help    = _FLAG_HELP,
        )
        run.set_defaults(func=cmd._cmd_run)

        ## hg challenge status
        status = challenge_sub.add_parser(
            "status",
            help    = "Show whether the local challenge is running",
            summary = "Show whether the challenge containers are running.",
            example = "hg challenge status --path ../web-xss-01",
            section = "Run",
        )
        _flag(status, "--path", completer=directories, help=_CHALLENGE_PATH)
        status.add_argument("--json", action="store_true", help="Print status as JSON")
        status.set_defaults(func=cmd._cmd_status)

        ## hg challenge verify
        verify = challenge_sub.add_parser(
            "verify",
            help    = "Lint, build, run, and check the solver",
            summary = "Run strict lint, build, run, and confirm the solver prints the flag.",
            example = "hg challenge verify --path ../web-xss-01 --keep",
            section = "Run",
        )
        _flag(verify, "--path", completer=directories, help=_CHALLENGE_PATH)
        verify.add_argument("--timeout",
            type    = float,
            default = 60,
            help    = "Seconds to wait for health before running the solver. Defaults to 60",
        )
        verify.add_argument("--solver-timeout",
            type    = float,
            default = 120,
            help    = "Seconds to wait for the solver script. Defaults to 120. Use 0 to disable",
        )
        verify.add_argument("--keep",
            action = "store_true",
            help   = "Skip cleanup; keep local containers/images after verify (useful for debugging)",
        )
        verify.add_argument("--flag",
            action  = "append",
            default = [],
            metavar = "id=content",
            help    = _FLAG_HELP,
        )
        verify.add_argument("--repeat",
            type    = int,
            default = 1,
            metavar = "N",
            help    = "Run the full verification N times with fresh instances. Defaults to 1",
        )
        verify.set_defaults(func=cmd._cmd_verify)

        ## hg challenge solve
        solve = challenge_sub.add_parser(
            "solve",
            help    = "Run the solver against a running challenge",
            summary = "Run the solver against a running or static challenge.",
            example = "hg challenge solve --path ../web-xss-01",
            section = "Run",
        )
        _flag(solve, "--path", completer=directories, help=_CHALLENGE_PATH)
        _flag(solve, "--script", completer=challenge_files,
            help = "Solver to run, relative to the challenge root. Defaults to spec.scripts.test",
        )
        solve.add_argument("--host", help="Override CHALLENGE_HOST. Defaults to the host recorded by run")
        solve.add_argument("--port",
            type = int,
            help = "Override CHALLENGE_PORT. Defaults to the published host port",
        )
        solve.add_argument("--timeout",
            type    = float,
            default = 120,
            help    = "Seconds to wait for the solver script. Defaults to 120. Use 0 to disable",
        )
        solve.set_defaults(func=cmd._cmd_solve)

        ## hg challenge stop
        stop = challenge_sub.add_parser(
            "stop",
            help    = "Stop the running challenge",
            summary = "Stop the challenge started by run and keep the images.",
            example = "hg challenge stop --path ../web-xss-01",
            section = "Run",
        )
        _flag(stop, "--path", completer=directories, help=_CHALLENGE_PATH)
        stop.set_defaults(func=cmd._cmd_stop)

        ## hg challenge clean
        clean = challenge_sub.add_parser(
            "clean",
            help    = "Stop the challenge and remove its image",
            summary = "Stop the challenge and remove its local image.",
            example = "hg challenge clean --path ../web-xss-01",
            section = "Run",
        )
        _flag(clean, "--path", completer=directories, help=_CHALLENGE_PATH)
        clean.set_defaults(func=cmd._cmd_clean)

        ## hg challenge logs
        logs = challenge_sub.add_parser(
            "logs",
            aliases = ["log"],
            help    = "Show logs from challenge containers",
            summary = "Show logs from local challenge containers.",
            example = "hg challenge logs --path ../web-xss-01 --tail 100",
            section = "Run",
        )
        _flag(logs, "--path", completer=directories, help=_CHALLENGE_PATH)
        logs.add_argument("--container", help="Container or member name. Defaults to all challenge containers")
        logs.add_argument("--tail", type=int, help="Number of lines from the end of logs to show")
        logs.add_argument("-f", "--follow", action="store_true", help="Follow log output")
        logs.set_defaults(func=cmd._cmd_logs)

        ## hg challenge exec
        exe = challenge_sub.add_parser(
            "exec",
            help    = "Run a command in a running challenge container",
            summary = "Run a command or open a shell in a running challenge container.",
            example = "hg challenge exec --path ../web-xss-01 web -- sh",
            section = "Run",
        )
        _flag(exe, "--path", completer=directories, help=_CHALLENGE_PATH)
        exe.add_argument("--no-tty",
            action = "store_true",
            help   = "Do not allocate a TTY; useful for non-interactive commands",
        )
        exe.add_argument("member",
            nargs      = "?",
            action     = Value,
            completer  = container_names,
            metavar    = "member",
            help       = "Container or member name. Defaults to the only container",
        )
        exe.add_argument("cmd",
            nargs = argparse.REMAINDER,
            help  = "Command to run after --. Defaults to an interactive sh shell",
        )
        exe.set_defaults(func=cmd._cmd_exec)

        ## hg challenge env
        env = challenge_sub.add_parser(
            "env",
            help    = "Show the solver's CHALLENGE_* environment for a running challenge",
            summary = "Show the CHALLENGE_* environment the solver receives for a running graph.",
            example = "hg challenge env --path ../web-xss-01 --json",
            section = "Run",
        )
        _flag(env, "--path", completer=directories, help=_CHALLENGE_PATH)
        env.add_argument("--json", action="store_true", help="Print the environment as JSON")
        env.set_defaults(func=cmd._cmd_env)

        ## hg challenge push
        push = challenge_sub.add_parser(
            "push",
            help    = "Create or update the platform challenge",
            summary = "Create or update the challenge on the platform.",
            example = "hg challenge push --path ../web-xss-01 --publish",
            section = "Publish",
        )
        _flag(push, "--path", completer=directories, help=_CHALLENGE_PATH)
        push.add_argument("--image", help="Registry reference the orchestrator can pull")
        push.add_argument("--difficulty", type=int,
            help = "Platform difficulty from 1 to 10. Defaults to metadata.difficulty (easy is 3, medium is 6, hard is 9)",
        )
        push.add_argument("--publish", action="store_true",
            help = "Set the status to published. Defaults to leaving the current status, or draft on create",
        )
        _flag(push, "--file", completer=files, help="Handout to upload instead of spec.files from dist/")
        push.set_defaults(func=cmd_publish._cmd_push)

        ## hg challenge material
        material = challenge_sub.add_parser(
            "material",
            help    = "Upload the player handout",
            summary = "Upload the player handout.",
            example = "hg challenge material --path ../web-xss-01",
            section = "Publish",
        )
        _flag(material, "--path", completer=directories, help=_CHALLENGE_PATH)
        _flag(material, "--file", completer=files, help="File to upload. Defaults to spec.files from dist/")
        material.set_defaults(func=cmd_publish._cmd_material)


        return challenge_sub
