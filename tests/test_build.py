"""
    HunterGround Toolkit
    Test for building the challenge images
"""

from importlib.resources import files
from hg.build       import build_challenge, host_platform
from hg.errors      import ToolError
from hg.scaffold    import create_challenge
import pytest


## Helper Functions ----------------------------------------------------------------------
def _runner(calls, inspect_status):
    def run(argv):
        calls.append(argv)
        if argv[1:3] == ["image", "inspect"]:
            return inspect_status(argv)
        return 0

    return run


def _runner_pull(calls, inspect_status, pull_status=None):
    def run(argv):
        calls.append(argv)
        if argv[1:3] == ["image", "inspect"]:
            return inspect_status(argv)
        if argv[0:2] == ["docker", "pull"]:
            return pull_status(argv) if pull_status is not None else 0
        return 0

    return run


## Main Tests ---------------------------------------------------------------------------
def test_build_argv_loads_the_host_platform_and_catalog_tag(tmp_path):
    root  = create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")
    calls = []
    tags  = build_challenge(root, _runner(calls, lambda _argv: 0))

    inspects = [argv for argv in calls if argv[1:3] == ["image", "inspect"]]
    builds   = [argv for argv in calls if "buildx" in argv]
    assert inspects == [["docker", "image", "inspect", "base/web-nginx:latest"]]
    assert len(builds) == 1

    argv = builds[0]
    assert "--load" in argv
    assert argv[argv.index("--platform") + 1] == host_platform()
    assert argv[argv.index("--tag") + 1] == "challenges/web/web-xss-01:local"
    assert "BASE_WEB_NGINX_IMAGE=base/web-nginx:latest" in argv
    assert tags == ["challenges/web/web-xss-01:local"]


def test_pwn_socat_passes_the_runtime_arg_declared_before_the_first_from(tmp_path):
    root  = create_challenge("pwn-socat", "pwn-socat-01", tmp_path / "pwn-socat-01")
    text  = (root / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    first = next(line for line in text.splitlines() if line.startswith("FROM "))
    assert first == "FROM builder/cpp:latest AS build"
    assert text.split("FROM ", 1)[0].startswith("ARG BASE_PWN_SOCAT_IMAGE=")

    calls = []
    build_challenge(root, _runner(calls, lambda _argv: 0))
    builds = [argv for argv in calls if "buildx" in argv]
    assert "BASE_PWN_SOCAT_IMAGE=base/pwn-socat:latest" in builds[0]


def test_from_args_are_declared_before_the_first_from():
    templates = files("hg") / "templates"
    for template in templates.iterdir():
        dockerfile = template / "Dockerfile"
        if not dockerfile.is_file():
            continue
        lines = dockerfile.read_text(encoding="utf-8").splitlines()
        first = next(index for index, line in enumerate(lines) if line.startswith("FROM "))
        preamble = "\n".join(lines[:first])
        for line in lines[first:]:
            if not line.startswith("FROM ${") or not line.endswith("}"):
                continue
            name = line[len("FROM ${"):-1]
            assert f"ARG {name}=" in preamble, template.name


def test_range_build_inspects_the_pack_and_passes_both_args(tmp_path):
    root  = create_challenge("range/debian", "range-debian-01", tmp_path / "range-debian-01")
    calls = []
    tags  = build_challenge(root, _runner(calls, lambda _argv: 0))

    inspected = [argv[-1] for argv in calls if argv[1:3] == ["image", "inspect"]]
    assert inspected == ["range/debian:latest", "range/pack/sshd:latest"]

    builds = [argv for argv in calls if "buildx" in argv]
    assert len(builds) == 1
    assert "RANGE_DEBIAN_IMAGE=range/debian:latest" in builds[0]
    assert "RANGE_PACK_SSHD_IMAGE=range/pack/sshd:latest" in builds[0]
    assert builds[0][builds[0].index("--tag") + 1] == "challenges/range/range-debian-01:local"
    assert tags == ["challenges/range/range-debian-01:local"]


def test_missing_base_pulls_from_hub_and_retags(tmp_path):
    root  = create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")
    calls = []
    tags  = build_challenge(root, _runner_pull(calls, lambda _argv: 1))

    pulls = [argv for argv in calls if argv[0:2] == ["docker", "pull"]]
    assert pulls == [["docker", "pull", "--platform", host_platform(), "hunterground/base-web-nginx:latest"]]

    tags_ = [argv for argv in calls if argv[0:2] == ["docker", "tag"]]
    assert tags_ == [["docker", "tag", "hunterground/base-web-nginx:latest", "base/web-nginx:latest"]]
    assert tags == ["challenges/web/web-xss-01:local"]


def test_missing_base_names_hub_ref_on_pull_failure_and_skips_buildx(tmp_path):
    root  = create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")
    calls = []
    with pytest.raises(ToolError, match=r"cannot fetch base image base/web-nginx:latest from hunterground/base-web-nginx:latest"):
        build_challenge(root, _runner_pull(calls, lambda _argv: 1, lambda _argv: 1))
    assert not any("buildx" in argv for argv in calls)


def test_missing_pack_pulls_from_hub_and_retags(tmp_path):
    root  = create_challenge("range/debian", "range-debian-01", tmp_path / "range-debian-01")
    calls = []

    def status(argv):
        return 1 if argv[-1] == "range/pack/sshd:latest" else 0

    tags  = build_challenge(root, _runner_pull(calls, status))
    pulls = [argv for argv in calls if argv[0:2] == ["docker", "pull"]]
    assert ["docker", "pull", "--platform", host_platform(), "hunterground/range-pack-sshd:latest"] in pulls

    tags_ = [argv for argv in calls if argv[0:2] == ["docker", "tag"]]
    assert ["docker", "tag", "hunterground/range-pack-sshd:latest", "range/pack/sshd:latest"] in tags_
    assert tags == ["challenges/range/range-debian-01:local"]


def test_missing_builder_stage_pulls_from_hub_and_retags(tmp_path):
    root = create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")
    dockerfile = root / "services" / "web" / "Dockerfile"
    dockerfile.write_text(
        "FROM scratch AS prep\n"
        "FROM builder/cpp:latest AS build\n"
        + dockerfile.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    calls = []
    tags = build_challenge(root, _runner_pull(calls, lambda _argv: 1))

    pulls = [argv for argv in calls if argv[0:2] == ["docker", "pull"]]
    assert ["docker", "pull", "--platform", host_platform(), "hunterground/builder-cpp:latest"] in pulls
    assert not any("scratch" in argv[-1] for argv in pulls)

    tagged = [argv for argv in calls if argv[0:2] == ["docker", "tag"]]
    assert ["docker", "tag", "hunterground/builder-cpp:latest", "builder/cpp:latest"] in tagged
    assert tags == ["challenges/web/web-xss-01:local"]
