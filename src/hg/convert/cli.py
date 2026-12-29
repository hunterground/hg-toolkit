"""Convert commands. Each command prints one JSON object."""

from pathlib                import Path
from hg.complete            import directories
from hg.contest             import contest_types
from hg.convert.agents      import write_agents
from hg.convert.batch       import publish_tree
from hg.convert.contest     import convert_contest
from hg.convert.convert     import finish
from hg.convert.draft       import draft_path, load_draft
from hg.convert.ingest      import ingest
from hg.convert.state       import adopt, locate, read_json, release_challenge, release_contest
from hg.errors              import CommandExit
import argparse
import json
import sys


_CONTEST_TYPES = "open, mini-open, public-competition, private-competition, or hiring-test"


def print_payload(payload: dict) -> None:
    json.dump(payload, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


def add_contest_text_flags(parser, *, type_required: bool, when_required: bool, flag) -> None:
    """Contest title, type, schedule, and description shared by scaffold and convert."""
    parser.add_argument("--title", help="Contest title when the contest is new. Defaults to the contest id")
    type_args: dict = {
        "dest":         "contest_type",
        "completer":    tuple(contest_types()),
        "help":         _CONTEST_TYPES,
    }
    if type_required:
        type_args["required"] = True
    else:
        type_args["default"] = "open"
    flag(parser, "--type", **type_args)
    parser.add_argument(
        "--starts-at",
        required = when_required,
        help     = "Start time, RFC 3339, when the contest is new" if when_required else "Start time, RFC 3339. Defaults to tomorrow 00:00 local",
    )
    parser.add_argument(
        "--ends-at",
        required = when_required,
        help     = "End time, RFC 3339, when the contest is new" if when_required else "End time, RFC 3339. Defaults to 7 days after the start",
    )
    parser.add_argument("--description", default="", help="Contest description when the contest is new")


def _directory(run_id: str, state: str | None, dest: str | None) -> Path:
    directory = locate(run_id, state=None if dest else state, dest=dest)
    if not (directory / "ingest.json").is_file():
        raise CommandExit(1, {
            "status":   "error",
            "message": f"no ingest for {run_id}; start with hg challenge convert <source> --id {run_id}",
            "path":     str(directory),
        })
    return directory


def _decision(path: str | None) -> dict | None:
    if not path:
        return None
    return read_json(Path(path))


def _convert(args: argparse.Namespace) -> dict:
    """Ingest when a source is given, accept a decision, then write and lint the tree.

    A review with no decision and without --auto stops before normalize.
    A source starts the conversion. --resume continues the workspace named by --id.
    """
    if args.release:
        if args.source or args.resume:
            raise CommandExit(1, {"status": "error", "message": "--release does not take a source or --resume"})
        if not args.dest:
            raise CommandExit(1, {"status": "error", "message": "hg challenge convert --release needs --dest"})
        path = release_challenge(args.dest, args.id)
        return {"status": "ok", "id": args.id, "released": str(path)}
    if args.source and args.resume:
        raise CommandExit(1, {"status": "error", "message": "a source starts a conversion; --resume continues one"})
    if not args.source and not args.resume:
        raise CommandExit(1, {"status": "error", "message": "pass <source> to start, or --resume --id <workspace> to continue"})
    decision = _decision(args.decision)
    if args.source:
        ingest(
            args.source,
            args.id,
            contest = args.contest,
            author  = args.author,
            ref     = args.ref,
            subdir  = args.subdir,
            beside  = args.beside,
            state   = args.state,
            dest    = args.dest,
            force   = args.force,
        )
    directory = _directory(args.id, args.state, args.dest)
    if decision is None:
        decision = load_draft(draft_path(directory))

    try:
        result = finish(directory, decision, auto=args.auto)
    except CommandExit as exc:
        if exc.code == 2 and args.dest:
            dest = Path(args.dest).expanduser().resolve()
            if (dest / "contest.yaml").is_file():
                write_agents(dest, kind="contest")
        raise
    if not args.dest:
        result.pop("preserve", None)
        return result

    contest = args.contest
    if not contest:
        contest = read_json(directory / "ingest.json").get("contest") or ""
    if not contest:
        raise CommandExit(1, {"status": "error", "message": "hg challenge convert --dest needs --contest"})

    result["tree"] = publish_tree(
        Path(result["path"]),
        Path(args.dest).expanduser().resolve(),
        args.id,
        contest,
        preserve = not args.force and bool(result.pop("preserve", False)),
    )
    result["dest"] = str(Path(args.dest).expanduser().resolve())
    result["path"] = result["tree"]
    adopt(directory, args.dest, args.id)
    return result


def _contest(args: argparse.Namespace) -> tuple[dict, int]:
    if args.release:
        if args.source or args.resume:
            raise CommandExit(1, {"status": "error", "message": "--release does not take a source or --resume"})
        if not args.dest or not args.id:
            raise CommandExit(1, {"status": "error", "message": "hg contest convert --release needs --id and --dest"})
        path = release_contest(args.dest, args.id)
        return {"status": "ok", "id": args.id, "released": str(path)}, 0
    return convert_contest(
        args.source,
        contest         = args.contest,
        run_id          = args.id,
        author          = args.author,
        dest            = args.dest,
        title           = args.title,
        kind            = args.contest_type,
        starts_at       = args.starts_at,
        ends_at         = args.ends_at,
        description     = args.description,
        participation   = args.participation,
        decision        = _decision(args.decision),
        auto            = args.auto,
        beside          = args.beside,
        state           = args.state,
        force           = args.force,
        ref             = args.ref,
        subdir          = args.subdir,
        with_ci         = not args.no_ci,
        resume          = args.resume,
    )


def _emit(payload: dict, code: int = 0) -> None:
    print_payload(payload)
    if code:
        sys.exit(code)


def cmd_convert(args: argparse.Namespace) -> None:
    _emit(_convert(args))


def cmd_contest_convert(args: argparse.Namespace) -> None:
    payload, code = _contest(args)
    _emit(payload, code)


def _plain_flag(parser, *flags, completer=None, help=None, **kwargs):
    parser.add_argument(*flags, help=help, **kwargs)


def _convert_arguments(parser, flag) -> None:
    parser.add_argument("source", nargs="?", help="directory, git URL, or archive. Starts a conversion")
    parser.add_argument("--id", required=True, help="run name. On --resume, the workspace created by the start command")
    parser.add_argument("--resume", action="store_true", help="continue the workspace named by --id. Omit the source")
    parser.add_argument("--state", help="directory that contains the run, instead of the default state root")
    parser.add_argument("--author", help="author recorded in metadata.author")
    parser.add_argument("--contest", help="contest slug associated with the converted challenge")
    parser.add_argument("--beside",  action="store_true", help="write the challenge beside the source directory instead of --dest")
    parser.add_argument("--force",   action="store_true", help="overwrite an existing destination challenge directory")
    parser.add_argument("--ref", help="git branch, tag, or commit to check out when source is a git URL")
    parser.add_argument("--subdir", help="subdirectory inside a git clone to convert")
    parser.add_argument("--decision", help="JSON file of finding decisions for --resume")
    parser.add_argument("--auto",    action="store_true", help="apply safe finding defaults and stop on the rest")
    parser.add_argument("--release", action="store_true", help="remove .hg/convert for this challenge after verify")
    flag(parser, "--dest", completer=directories, help="existing contest directory to copy the challenge into")


def _contest_arguments(parser, flag) -> None:
    parser.add_argument("source", nargs="?", help="directory, git URL, or archive. Starts a conversion")
    parser.add_argument("--id", help="workspace name. On --resume, the workspace created by the start command. On start, defaults to --contest or the source directory name")
    parser.add_argument("--resume", action="store_true", help="continue the workspace named by --id. Omit the source")
    parser.add_argument("--contest", help="contest id. Defaults to the slug of the source directory name")
    parser.add_argument("--author", help="author recorded for converted challenges")
    parser.add_argument("--decision", help="JSON file of finding decisions for --resume")
    parser.add_argument("--auto", action="store_true", help="apply safe challenge defaults and stop on the rest")
    parser.add_argument("--release", action="store_true", help="remove .hg/convert for this contest after verify")
    flag(parser, "--dest", completer=directories, help="contest tree to create or extend")
    add_contest_text_flags(parser, type_required=False, when_required=False, flag=flag)
    parser.add_argument("--participation", help="individual or team, when the contest type allows it")
    parser.add_argument("--beside", action="store_true", help="write the contest beside the source directory instead of --dest")
    parser.add_argument("--state", help="directory that contains the run, instead of the default state root")
    parser.add_argument("--force", action="store_true", help="overwrite existing destination files")
    parser.add_argument("--ref", help="git branch, tag, or commit to check out when source is a git URL")
    parser.add_argument("--subdir", help="subdirectory inside a git clone to convert")
    parser.add_argument("--no-ci", action="store_true", help="skip the GitHub Actions build workflow")


def add_commands(challenge_sub, contest_sub, flag) -> None:
    """Register conversion on the hg parser. Completion follows the same tree."""
    convert = challenge_sub.add_parser(
        "convert",
        help    = "Turn a directory, git URL, or archive into a challenge tree",
        summary = "Turn a directory, git URL, or archive into a challenge tree.",
        example = "\n".join((
            'hg challenge convert ./some-challenge --id web-login --author "Ada" --contest picoctf-2024 --auto',
            'hg challenge convert --resume --id web-login --decision decision.json --dest ../picoctf-2024',
        )),
        section = "Convert",
    )
    _convert_arguments(convert, flag)
    convert.set_defaults(func=cmd_convert)

    contest_convert = contest_sub.add_parser(
        "convert",
        help    = "Turn a repository of challenges into a contest",
        summary = "Turn a repository of challenges into a contest.",
        example = "\n".join((
            "hg contest convert ./challenges \\",
            "  --contest picoctf-2024 \\",
            '  --author "Ada" \\',
            "  --dest ../picoctf-2024 \\",
            "  --starts-at 2026-04-01T00:00:00Z \\",
            "  --ends-at 2026-04-03T00:00:00Z",
            "hg contest convert --resume --id picoctf-2024 --decision decision.json --dest ../picoctf-2024",
        )),
        section = "Convert",
    )
    _contest_arguments(contest_convert, flag)
    contest_convert.set_defaults(func=cmd_contest_convert)


def _machine_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hg")
    sub = parser.add_subparsers(dest="command", required=True)
    convert = sub.add_parser("convert")
    _convert_arguments(convert, _plain_flag)
    contest = sub.add_parser("contest")
    contest_sub = contest.add_subparsers(dest="contest_command", required=True)
    contest_convert = contest_sub.add_parser("convert")
    _contest_arguments(contest_convert, _plain_flag)
    return parser


def invoke(argv: list[str] | None = None) -> int:
    """Run challenge convert or contest convert. Print one JSON object and return the exit code."""
    args = _machine_parser().parse_args(argv)
    try:
        if args.command == "convert":
            payload, code = _convert(args), 0
        elif args.command == "contest" and args.contest_command == "convert":
            payload, code = _contest(args)
        else:
            payload, code = {"status": "error", "message": f"unknown command {args.command}"}, 1
    except CommandExit as exc:
        print_payload(exc.payload)
        return exc.code
    print_payload(payload)
    return code
