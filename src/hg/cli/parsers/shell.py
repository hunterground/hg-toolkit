"""Shell completion command."""

from __future__ import annotations

from hg.cli.commands import shell as cmd_shell
from hg.complete    import SHELLS
import argparse


def add_shell_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]


        ## hg completion
        completion = sub.add_parser(
            "completion",
            help    = "Print a shell completion script",
            summary = "Print the shell completion script for bash, zsh, or fish.",
            example = 'eval "$(hg completion bash)"',
            section = "Shell",
        )
        completion.add_argument(
            "shell",
            choices = list(SHELLS),
            help    = "bash, zsh, or fish",
        )
        completion.set_defaults(func=cmd_shell._cmd_completion)
