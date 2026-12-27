"""
    HunterGround Toolkit
    Release metadata, friendly CLI identity, and command aliases.
"""

from __future__ import annotations

from hg import __version__
from hg.cli import build_parser, main
from hg.complete import candidates
from hg.release import (
    DISPLAY_NAME,
    PROG,
    RELEASE_DATE,
    RELEASE_NAME,
    release_banner,
    release_info,
)
import argparse
import json
import pytest


def _run(argv, capsys, code=0):
    if code:
        with pytest.raises(SystemExit) as exc:
            main(argv)
        assert exc.value.code == code
    else:
        main(argv)
    return capsys.readouterr()


PARSER = build_parser()

def _leaf_parser(path):
    parser = PARSER
    for token in path:
        action = next(
            a for a in parser._actions
            if isinstance(a, argparse._SubParsersAction) and token in a.choices
        )
        parser = action.choices[token]
    return parser


## Release metadata -------------------------------------------------------------------------------
def test_version_is_shared_and_release_info_is_complete():
    info = release_info()
    assert info.version == __version__
    assert info.name == DISPLAY_NAME
    assert info.prog == PROG
    assert info.release == RELEASE_NAME
    assert info.date == RELEASE_DATE
    assert info.homepage.startswith("https://")
    assert info.python
    assert info.platform
    assert info.commit is None
    assert __version__ in release_banner(info)


def test_version_command_prints_a_friendly_banner(capsys):
    captured = _run(["version"], capsys)
    assert DISPLAY_NAME in captured.out
    assert f"({PROG}) {__version__}" in captured.out
    assert RELEASE_NAME in captured.out
    assert RELEASE_DATE in captured.out
    assert "Docs:" in captured.out


def test_version_short_and_flag_match(capsys):
    assert _run(["version", "--short"], capsys).out.strip() == f"{PROG} {__version__}"
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"{PROG} {__version__}"


def test_version_json_is_machine_readable(capsys):
    payload = json.loads(_run(["version", "--json"], capsys).out)
    assert payload["name"] == DISPLAY_NAME
    assert payload["prog"] == PROG
    assert payload["version"] == __version__
    assert payload["release"] == RELEASE_NAME
    assert payload["date"] == RELEASE_DATE
    assert "python" in payload and "platform" in payload
    assert "commit" in payload and "homepage" in payload
    assert "installed_version" in payload


def test_doctor_json_includes_release_metadata(capsys):
    payload = json.loads(_run(["doctor", "--json"], capsys).out)
    assert payload["version"] == __version__
    assert payload["release"]["version"] == __version__
    assert payload["release"]["name"] == DISPLAY_NAME


def test_root_help_names_the_toolkit(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith(f"{DISPLAY_NAME} ({PROG}) {__version__}\n")


## Command aliases -------------------------------------------------------------------------------
ALIASES = [
    (["challenge", "new"],      ["challenge", "scaffold"]),
    (["challenge", "check"],    ["challenge", "lint"]),
    (["challenge", "format"],   ["challenge", "fmt"]),
    (["challenge", "log"],      ["challenge", "logs"]),
    (["contest", "add"],        ["contest", "add-challenge"]),
    (["contest", "new"],        ["contest", "scaffold"]),
    (["bases", "ls"],           ["bases", "list"]),
    (["bases", "show"],         ["bases", "describe"]),
    (["builders", "ls"],        ["builders", "list"]),
    (["images", "ls"],          ["images", "list"]),
]

@pytest.mark.parametrize(("alias", "canonical"), ALIASES)
def test_aliases_share_the_canonical_parser(alias, canonical):
    assert _leaf_parser(alias) is _leaf_parser(canonical)


def test_aliases_stay_out_of_completion_and_help(capsys):
    parser = build_parser()
    assert candidates(parser, ["hg", "challenge"], "") == [
        "scaffold", "lint", "fmt", "digest", "build", "run", "status",
        "verify", "solve", "stop", "clean", "logs", "exec", "env", "push", "material", "convert",
    ]
    with pytest.raises(SystemExit) as exc:
        main(["challenge", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "  check " not in out
    assert "  lint " in out
