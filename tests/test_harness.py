"""Docker-free checks for ingest, planning, policy, and the normalized tree."""

from pathlib                import Path
from hg.catalog             import base_for_image, find_base
from hg.contest             import create_contest_tree
from hg.lint                import lint_challenge, parse_dockerfile
from hg.cli                 import build_parser
from hg.complete            import candidates
from hg.convert.accept      import accept
from hg.convert.batch       import _append_challenge, discover, publish_tree
from hg.convert.cli         import invoke
from hg.convert.ingest      import _take_subdir, ingest
from hg.convert.normalize   import _solver_text, normalize
from hg.convert.plan        import build_plan
from hg.convert.rewrite     import rewrite_dockerfile
from hg.convert.slugs       import load_library
from hg.convert.validate    import validate
from hg.errors              import CommandExit, ToolError
from hg.scaffold            import SOLVE_SH
from datetime               import datetime, timedelta
import json
import pytest
import threading
import yaml
import zipfile

FREE = lambda _slug: "free"
FAKE_DIGEST = "sha256:" + "ab" * 32


@pytest.fixture(autouse=True)
def _fake_base_digest(monkeypatch):
    monkeypatch.setattr("hg.convert.normalize.base_digest", lambda _image: FAKE_DIGEST)

def _env(tmp_path: Path) -> dict[str, str]:
    return {"HG_STATE_HOME": str(tmp_path / "state")}


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _flask(root: Path) -> None:
    _write(
        root,
        "Dockerfile",
        "FROM python:3.12\nCOPY app.py /srv/app.py\nCOPY flag.txt /srv/flag.txt\nUSER root\nCMD [\"python\", \"app.py\"]\n",
    )
    _write(root, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(root, "flag.txt", "flag{secret}\n")
    _write(root, "solve.sh", "#!/bin/sh\ncurl http://127.0.0.1:5000/\n")


def _raise(func):
    try:
        func()
    except CommandExit as exc:
        return exc
    raise AssertionError("expected CommandExit")


def test_snapshot_skips_git_and_records_files(tmp_path: Path):
    source = tmp_path / "src"
    source.mkdir()
    _write(source, "Dockerfile", "FROM python:3.12\n")
    git = source / ".git"
    git.mkdir()
    _write(git, "config", "[core]\n")
    env = _env(tmp_path)
    result = ingest(str(source), "flask-app", author="Ada", env=env)
    snapshot = Path(result["path"]) / "snapshot"
    assert not (snapshot / ".git").exists()
    report = json.loads((Path(result["path"]) / "ingest.json").read_text(encoding="utf-8"))
    assert "Dockerfile" in report["files"]
    assert all(not item.startswith(".git") for item in report["files"])
    assert report["hash"]


def test_flask_normalizes_onto_web_flask(tmp_path: Path):
    source = tmp_path / "src"
    _flask(source)
    env = _env(tmp_path)
    ingested = ingest(str(source), "flask-app", author="Ada", env=env)
    directory = Path(ingested["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    assert any(item["code"] == "drops-privilege" for item in raised.payload["findings"])
    accept(
        directory,
        {"author": "Ada", "base": "base/web-flask", "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    tree = directory / "tree"
    dockerfile = (tree / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    info = parse_dockerfile(dockerfile)
    assert base_for_image(info.from_images[-1]).name == "base/web-flask"
    assert "CMD" not in info.final_instructions
    assert "USER" not in info.final_instructions
    assert "COPY app.py /app/app.py" in dockerfile
    assert "RUN" not in dockerfile
    assert (tree / "services" / "web" / "app.py").is_file()
    assert not (tree / "services" / "web" / "flag.txt").exists()
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["flags"][0]["path"] == "/srv/flag.txt"
    assert manifest["spec"]["services"][0]["build"]["fromDigest"] == FAKE_DIGEST
    assert lint_challenge(tree) == []
    validate(directory)


def test_php5_uses_the_default_image(tmp_path: Path):
    source = tmp_path / "php"
    _write(source, "Dockerfile", "FROM php:5.6-apache\nCOPY index.php /var/www/html/\n")
    _write(source, "index.php", "<?php echo 'hi';\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "old-php", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    assert any(item["code"] == "runtime-default" for item in raised.payload["findings"])
    assert not any(item["code"] == "unsupported-runtime" for item in raised.payload["findings"])
    accept(directory, {"author": "Ada"}, platform_lookup=FREE, env=env)
    normalize(directory)
    tree = directory / "tree"
    dockerfile = (tree / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG BASE_WEB_PHP_APACHE_IMAGE=base/web-php-apache:latest" in dockerfile
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["services"][0]["build"]["fromDigest"] == FAKE_DIGEST
    assert "7.2" in find_base("base/web-php-apache").versions
    assert lint_challenge(tree) == []


def test_php_lock_pins_an_unpublished_version(tmp_path: Path, monkeypatch):
    def digest(tag: str) -> str:
        if tag.endswith(":7.2"):
            raise ToolError(f"cannot read digest of {tag}")
        return FAKE_DIGEST

    monkeypatch.setattr("hg.convert.normalize.base_digest", digest)
    source = tmp_path / "php"
    _write(source, "Dockerfile", "FROM php:7.2-apache\nCOPY index.php /var/www/html/\n")
    _write(source, "index.php", "<?php create_function('$a', 'return $a;');\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "locked-php", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert any(item["code"] == "runtime-locked" for item in raised.payload["findings"])
    accept(directory, {"author": "Ada"}, platform_lookup=FREE, env=env)
    written = normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG BASE_WEB_PHP_APACHE_IMAGE=base/web-php-apache:7.2" in dockerfile
    manifest = yaml.safe_load((directory / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert "fromDigest" not in manifest["spec"]["services"][0]["build"]
    assert written["base-unpublished"] == ["base/web-php-apache:7.2"]
    assert lint_challenge(directory / "tree") == []


def test_php_constraint_waits_for_a_version(tmp_path: Path):
    source = tmp_path / "php"
    _write(source, "Dockerfile", "FROM php:7.2-apache\nCOPY index.php /var/www/html/\n")
    _write(source, "index.php", "<?php echo 'hi';\n")
    _write(source, "composer.json", '{"require": {"php": "<8.0"}}\n')
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "constrained-php", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    finding = next(item for item in raised.payload["findings"] if item["code"] == "runtime-version")
    assert finding["disposition"] == "choose"
    assert finding["key"] == "version"
    assert finding["choices"] == ["latest", "7.2"]
    waiting = _raise(lambda: accept(directory, {"author": "Ada"}, platform_lookup=FREE, env=env))
    assert waiting.code == 2
    accept(directory, {"author": "Ada", "version": "latest"}, platform_lookup=FREE, env=env)
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "base/web-php-apache:latest" in dockerfile


def test_two_bases_wait_for_a_choice(tmp_path: Path):
    source = tmp_path / "both"
    _write(source, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "package.json", '{"dependencies": {"express": "4.18.0"}}\n')
    _write(source, "solve.sh", "#!/bin/sh\necho ok\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "two-base", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    finding = next(item for item in raised.payload["findings"] if item["code"] == "multiple-bases")
    assert finding["choices"] == ["base/web-flask", "base/web-express"]
    assert finding["disposition"] == "choose"
    assert finding["key"] == "base"
    assert {"kind": "source", "file": "app.py"} in finding["evidence"]["base/web-flask"]
    assert {"kind": "dependency", "file": "package.json"} in finding["evidence"]["base/web-express"]
    assert "proposal" not in finding
    assert "base/web-flask" in finding["descriptions"]
    accept(
        directory,
        {"author": "Ada", "base": "base/web-flask", "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    assert json.loads((directory / "accepted.json").read_text(encoding="utf-8"))["base"] == "base/web-flask"


def test_advisory_cannot_override_policy(tmp_path: Path):
    source = tmp_path / "src"
    _flask(source)
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "flask-app", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    raised = _raise(
        lambda: accept(
            directory,
            {"author": "Ada", "base": "php:5.6", "user": "root", "solver": "stub"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert raised.code == 1
    assert not (directory / "tree").exists()
    assert not (directory / "accepted.json").exists()


def test_slug_is_recorded_only_on_accept(tmp_path: Path):
    source = tmp_path / "src"
    _flask(source)
    env = _env(tmp_path)
    first = Path(
        ingest(str(source), "web-login", contest="picoctf-2024", author="Ada", env=env)["path"]
    )
    _raise(lambda: build_plan(first, platform_lookup=FREE, env=env))
    plan = json.loads((first / "plan.json").read_text(encoding="utf-8"))
    assert plan["slug"] == "picoctf-2024-web-login"
    assert "picoctf-2024-web-login" not in load_library(env)
    accept(
        first,
        {"author": "Ada", "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    assert load_library(env)["picoctf-2024-web-login"]["run_id"] == "web-login"

    second_source = tmp_path / "other"
    _flask(second_source)
    second = Path(ingest(str(second_source), "other-login", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(second, platform_lookup=FREE, env=env))
    raised = _raise(
        lambda: accept(
            second,
            {"author": "Ada", "slug": "picoctf-2024-web-login", "solver": "upstream"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert raised.code == 2
    assert any(item["code"] == "slug-taken" for item in raised.payload["findings"])
    assert not (second / "tree").exists()


def test_copy_dot_does_not_restore_the_source_dockerfile(tmp_path: Path):
    source = tmp_path / "src"
    _write(
        source,
        "Dockerfile",
        "FROM python:3.12\nCOPY . /srv/app\nUSER root\nCMD [\"python\", \"chall.py\"]\n",
    )
    _write(source, "chall.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "requirements.txt", "Flask\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "copy-dot", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    accept(
        directory,
        {"author": "Ada", "base": "base/web-flask", "solver": "stub"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    info = parse_dockerfile(dockerfile)
    assert base_for_image(info.from_images[-1]).name == "base/web-flask"
    assert "USER" not in info.final_instructions
    assert "RUN pip install --no-cache-dir -r /app/requirements.txt" in dockerfile
    assert "USER root" not in dockerfile
    assert (directory / "tree" / "services" / "web" / "app.py").is_file()
    assert not (directory / "tree" / "services" / "web" / "chall.py").exists()
    assert (directory / "tree" / "services" / "web" / "requirements.txt").is_file()


def test_flask_entry_under_harness_state_is_copied_as_app_py(tmp_path: Path):
    context = tmp_path / ".hg-harness" / "tarot" / "snapshot"
    _write(context, "Dockerfile", "FROM python:3.12\nCOPY . /srv\n")
    _write(context, "chall.py", "from flask import Flask\napp = Flask(__name__)\n")
    dockerfile, copies, _flag, _dropped = rewrite_dockerfile(
        (context / "Dockerfile").read_text(encoding="utf-8"),
        find_base("base/web-flask"),
        context,
    )
    assert ("chall.py", "app.py") in copies
    assert "COPY app.py /app/app.py" in dockerfile
    assert "chall.py" not in dockerfile


def test_run_resumes_with_decision(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr("hg.convert.slugs.default_platform_lookup", FREE)
    source = tmp_path / "src"
    _flask(source)
    assert invoke(["convert", str(source), "--id", "flask-app", "--author", "Ada"]) == 2
    snapshot = tmp_path / "state" / "flask-app" / "snapshot"
    copied = (snapshot / "app.py").read_text(encoding="utf-8")

    decision = tmp_path / "decision.json"
    decision.write_text(
        json.dumps({"author": "Ada", "base": "base/web-flask", "solver": "upstream"}),
        encoding="utf-8",
    )
    assert invoke(["convert", "--resume", "--id", "flask-app", "--decision", str(decision)]) == 0
    assert (snapshot / "app.py").read_text(encoding="utf-8") == copied
    tree = tmp_path / "state" / "flask-app" / "tree"
    assert (tree / "challenge.yaml").is_file()
    assert lint_challenge(tree) == []
    assert invoke(["convert", str(source), "--id", "flask-app", "--author", "Ada"]) == 1


def _patch(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr("hg.convert.slugs.default_platform_lookup", FREE)


def test_auto_run_finishes_flask(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _flask(source)
    assert invoke(["convert", str(source), "--id", "flask-app", "--author", "Ada", "--auto"]) == 0
    directory = tmp_path / "state" / "flask-app"
    accepted = json.loads((directory / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["solver"] == "upstream"
    tree = directory / "tree"
    assert (tree / "challenge.yaml").is_file()
    dockerfile = (tree / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER" not in dockerfile
    assert lint_challenge(tree) == []
    agents = tree / "AGENTS.md"
    agents.write_text("workspace edit\n", encoding="utf-8")
    normalize(directory)
    assert agents.read_text(encoding="utf-8") == "workspace edit\n"


def test_auto_run_leaves_several_bases_for_review(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "both"
    _write(source, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "package.json", '{"dependencies": {"express": "4.18.0"}}\n')
    _write(source, "solve.sh", "#!/bin/sh\necho ok\n")
    assert invoke(["convert", str(source), "--id", "two-base", "--author", "Ada", "--auto"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert any(item["code"] == "multiple-bases" for item in payload["findings"])
    assert not (tmp_path / "state" / "two-base" / "tree").exists()


def test_auto_accepts_one_dependency_base(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _write(source, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source, "app.py", "print('hi')\n")
    _write(source, "requirements.txt", "flask\n")
    _write(source, "README.md", "The notes mention fastapi.\n")
    _write(source, "solve.sh", "#!/bin/sh\necho ok\n")
    assert invoke(["convert", str(source), "--id", "docs-tie", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "docs-tie" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["base"] == "base/web-flask"


def test_auto_leaves_two_dependency_bases(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "both"
    _write(source, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source, "app.py", "print('hi')\n")
    _write(source, "requirements.txt", "flask\n")
    _write(source, "package.json", '{"dependencies": {"express": "4.18.0"}}\n')
    assert invoke(["convert", str(source), "--id", "two-manifest", "--author", "Ada", "--auto"]) == 2
    payload = json.loads(capsys.readouterr().out)
    finding = next(item for item in payload["findings"] if item["code"] == "multiple-bases")
    assert finding["evidence"]["base/web-flask"] == [{"kind": "dependency", "file": "requirements.txt"}]
    assert finding["evidence"]["base/web-express"] == [{"kind": "dependency", "file": "package.json"}]
    assert "proposal" not in finding
    assert not (tmp_path / "state" / "two-manifest" / "tree").exists()


def _compiled(root: Path, dockerfile: str, **files: str) -> None:
    _write(root, "Dockerfile", dockerfile)
    for name, text in files.items():
        _write(root, name, text)
    _write(root, "solve.sh", "#!/bin/sh\necho ok\n")


def test_go_http_compiles_with_the_go_builder(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(
        source,
        "FROM golang:1.22\nCOPY . /src\n",
        **{
            "go.mod": "module example\n\ngo 1.22\n",
            "main.go": 'package main\nimport "net/http"\nfunc main() { http.ListenAndServe(":8080", nil) }\n',
        },
    )
    assert invoke(["convert", str(source), "--id", "eat-life", "--author", "Ada", "--auto"]) == 0
    directory = tmp_path / "state" / "eat-life"
    accepted = json.loads((directory / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/go"
    assert accepted["base"] == "base/web-native"
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM builder/go:latest AS build" in dockerfile
    assert "RUN hg-go -o /out/web ." in dockerfile
    assert "COPY --from=build --chown=ctf:ctf --chmod=0755 /out/web /app/web" in dockerfile
    assert lint_challenge(directory / "tree") == []


def test_go_tcp_compiles_onto_pwn_socat(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(
        source,
        "FROM golang:1.22\nCOPY . /src\n",
        **{
            "go.mod": "module example\n\ngo 1.22\n",
            "main.go": 'package main\nimport "net"\nfunc main() { net.Listen("tcp", ":5000") }\n',
        },
    )
    assert invoke(["convert", str(source), "--id", "go-tcp", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "go-tcp" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/go"
    assert accepted["base"] == "base/pwn-socat"
    dockerfile = (tmp_path / "state" / "go-tcp" / "tree" / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "RUN hg-go -o /out/pwn ." in dockerfile
    assert "/app/pwn" in dockerfile


def test_spring_compiles_with_the_java_builder(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(
        source,
        "FROM eclipse-temurin:17\nCOPY . /src\n",
        **{"pom.xml": "<project><dependencies><dependency>spring-boot</dependency></dependencies></project>\n"},
    )
    assert invoke(["convert", str(source), "--id", "spring-app", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "spring-app" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/java"
    assert accepted["base"] == "base/web-spring"
    dockerfile = (tmp_path / "state" / "spring-app" / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM builder/java:latest AS build" in dockerfile
    assert "RUN hg-java -o /out/app.jar" in dockerfile


def test_c_source_compiles_with_the_cpp_builder(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(source, "FROM debian:bookworm\nCOPY chall.c /chall.c\n", **{"chall.c": "int main(){return 0;}\n"})
    assert invoke(["convert", str(source), "--id", "chal-c", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "chal-c" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/cpp"
    assert accepted["base"] == "base/pwn-socat"
    dockerfile = (tmp_path / "state" / "chal-c" / "tree" / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "RUN hg-cc --static --no-pie -o /out/pwn ." in dockerfile


def test_foreign_c_uses_the_cross_builder(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(source, "FROM debian:bookworm\n# aarch64 guest\nCOPY chall.c /chall.c\n", **{"chall.c": "int main(){return 0;}\n"})
    assert invoke(["convert", str(source), "--id", "chal-arm", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "chal-arm" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/cpp-cross"
    assert accepted["base"] == "base/pwn-qemu"


def test_foundry_uses_the_eth_base(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(source, "FROM debian:bookworm\nCOPY . /src\n", **{"foundry.toml": "[profile.default]\n"})
    assert invoke(["convert", str(source), "--id", "chain", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "chain" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == "builder/foundry"
    assert accepted["base"] == "base/eth"
    dockerfile = (tmp_path / "state" / "chain" / "tree" / "services" / "chain" / "Dockerfile").read_text(encoding="utf-8")
    assert "RUN hg-forge" in dockerfile


def test_two_languages_ask_for_a_builder(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(
        source,
        "FROM debian:bookworm\nCOPY . /src\n",
        **{"Cargo.toml": "[package]\nname = \"app\"\n", "main.c": "int main(){return 0;}\n"},
    )
    assert invoke(["convert", str(source), "--id", "two-lang", "--author", "Ada", "--auto"]) == 2
    payload = json.loads(capsys.readouterr().out)
    finding = next(item for item in payload["findings"] if item["code"] == "multiple-builders")
    assert finding["disposition"] == "choose"
    assert finding["key"] == "builder"
    assert finding["choices"] == ["builder/rust", "builder/cpp"]
    assert not (tmp_path / "state" / "two-lang" / "tree").exists()


def test_committed_elf_skips_the_go_builder(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _compiled(
        source,
        "FROM debian:bookworm\nCOPY pwn /pwn\n",
        **{"go.mod": "module example\n\ngo 1.22\n", "main.go": "package main\nfunc main() {}\n"},
    )
    (source / "pwn").write_bytes(b"\x7fELF" + b"\x00" * 16)
    assert invoke(["convert", str(source), "--id", "prebuilt", "--author", "Ada", "--auto"]) == 0
    accepted = json.loads((tmp_path / "state" / "prebuilt" / "accepted.json").read_text(encoding="utf-8"))
    assert accepted["builder"] == ""
    assert accepted["base"] == "base/pwn-socat"
    dockerfile = (tmp_path / "state" / "prebuilt" / "tree" / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "builder/go" not in dockerfile


def test_auto_run_stops_for_php5_and_a_flag_in_source(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    php = tmp_path / "php"
    _write(php, "Dockerfile", "FROM php:5.6-apache\nCOPY index.php /var/www/html/\n")
    _write(php, "index.php", "<?php echo 'hi';\n")
    assert invoke(["convert", str(php), "--id", "old-php", "--author", "Ada", "--auto"]) == 0
    dockerfile = (tmp_path / "state" / "old-php" / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "base/web-php-apache:latest" in dockerfile

    flagged = tmp_path / "flagged"
    _write(flagged, "Dockerfile", "FROM python:3.12\nCOPY app.py /app/app.py\n")
    _write(flagged, "app.py", "from flask import Flask\nFLAG = 'flag{secret}'\n")
    _write(flagged, "solve.sh", "#!/bin/sh\necho ok\n")
    assert invoke(["convert", str(flagged), "--id", "flagged", "--author", "Ada", "--auto"]) == 2
    assert not (tmp_path / "state" / "flagged" / "tree").exists()


def _alpine_app(root: Path, dockerfile: str) -> None:
    _write(root, "Dockerfile", dockerfile)
    _write(root, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(root, "solve.sh", "#!/bin/sh\ncurl http://127.0.0.1:5000/\n")


def test_runtime_apk_is_dropped(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _alpine_app(source, "FROM python:3.12-alpine\nRUN apk add --no-cache python3\nCOPY app.py /srv/app.py\n")
    assert invoke(["convert", str(source), "--id", "runtime-apk", "--author", "Ada", "--auto"]) == 0
    directory = tmp_path / "state" / "runtime-apk"
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    assert not any(item["code"] == "alpine-packages" for item in plan["findings"])
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "apk" not in dockerfile
    assert "apt-get" not in dockerfile


def test_alpine_packages_wait_for_debian_names(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _alpine_app(
        source,
        "FROM python:3.12-alpine\nRUN apk add --no-cache gcc py3-pip\nCOPY app.py /srv/app.py\n",
    )
    assert invoke(["convert", str(source), "--id", "alpine-app", "--author", "Ada", "--auto"]) == 2
    payload = json.loads(capsys.readouterr().out)
    finding = next(item for item in payload["findings"] if item["code"] == "alpine-packages")
    assert finding["alpine"] == ["gcc", "py3-pip"]
    assert finding["provided"] == []
    assert finding["runs"] == ["apk add --no-cache gcc py3-pip"]
    assert finding["base"] == "base/web-flask"
    assert finding["opaque"] is False
    assert finding["disposition"] == "map"
    assert finding["key"] == "packages"
    assert finding["suggestions"]["py3-pip"] == "python3-pip"
    assert "gcc" not in finding["suggestions"]
    directory = tmp_path / "state" / "alpine-app"
    assert not (directory / "tree").exists()
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    assert "apk" not in plan["dockerfile"]
    assert "COPY app.py /app/app.py" in plan["dockerfile"]

    decision = tmp_path / "decision.json"
    decision.write_text(
        json.dumps({"packages": ["build-essential", "python3-pip"]}),
        encoding="utf-8",
    )
    assert invoke(["convert", "--resume", "--id", "alpine-app", "--decision", str(decision)]) == 0
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert dockerfile.count("apt-get install") == 1
    assert "apt-get install -y --no-install-recommends build-essential python3-pip" in dockerfile
    assert "apk" not in dockerfile
    assert lint_challenge(directory / "tree") == []


def test_mixed_apk_run_keeps_the_other_commands(tmp_path: Path):
    source = tmp_path / "src"
    _alpine_app(
        source,
        "\n".join([
            "FROM python:3.12-alpine",
            "RUN apk add --no-cache gcc && pip install -r requirements.txt && apk del gcc",
            "COPY app.py /srv/app.py",
            "",
        ]),
    )
    _write(source, "requirements.txt", "flask\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "mixed-apk", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    accept(
        directory,
        {"author": "Ada", "packages": ["build-essential"], "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    install = "apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*"
    assert f"RUN {install}" in dockerfile
    assert "RUN pip install --no-cache-dir -r /app/requirements.txt" in dockerfile
    assert "apk" not in dockerfile
    assert dockerfile.count("apt-get install") == 1


def test_builder_stage_apk_stays(tmp_path: Path):
    source = tmp_path / "src"
    _alpine_app(
        source,
        "\n".join([
            "FROM alpine:3.19 AS build",
            "RUN apk add --no-cache build-base",
            "FROM python:3.12",
            "COPY app.py /srv/app.py",
            "",
        ]),
    )
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "builder-apk", author="Ada", env=env)["path"])
    plan = build_plan(directory, platform_lookup=FREE, env=env)
    assert not any(item["code"] == "alpine-packages" for item in plan["findings"])
    accept(
        directory,
        {"author": "Ada", "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "apk" not in dockerfile
    assert "COPY app.py /app/app.py" in dockerfile
    assert "apt-get" not in dockerfile


def test_packages_decision_is_rejected_when_it_is_not_legal(tmp_path: Path):
    source = tmp_path / "src"
    _flask(source)
    env = _env(tmp_path)
    plain = Path(ingest(str(source), "flask-app", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(plain, platform_lookup=FREE, env=env))
    refused = _raise(
        lambda: accept(
            plain,
            {"author": "Ada", "packages": ["curl"], "solver": "upstream"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert refused.code == 1
    assert "packages was not requested" in refused.payload["message"]

    alpine = tmp_path / "alpine"
    _alpine_app(alpine, "FROM python:3.12-alpine\nRUN apk add --no-cache gcc\nCOPY app.py /srv/app.py\n")
    directory = Path(ingest(str(alpine), "alpine-names", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    injected = _raise(
        lambda: accept(
            directory,
            {"author": "Ada", "packages": ["gcc;rm"], "solver": "upstream"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert injected.code == 1
    assert "Debian package names" in injected.payload["message"]
    assert not (directory / "accepted.json").exists()


def test_opaque_apk_stays_unaccepted(tmp_path: Path):
    source = tmp_path / "src"
    _alpine_app(source, "FROM python:3.12\nRUN apk add $(cat pkgs)\nCOPY app.py /srv/app.py\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "opaque-apk", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    assert any(
        item["code"] == "alpine-packages" and item["opaque"] and item["disposition"] == "stop"
        for item in raised.payload["findings"]
    )
    failed = _raise(
        lambda: accept(
            directory,
            {"author": "Ada", "packages": ["gcc"], "solver": "upstream"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert failed.code == 2
    assert any(item["code"] == "alpine-packages" and item["opaque"] for item in failed.payload["findings"])
    again = _raise(
        lambda: accept(
            directory,
            {"author": "Ada", "solver": "upstream"},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert again.code == 2
    assert any(item["code"] == "alpine-packages" and item["opaque"] for item in again.payload["findings"])
    assert not (directory / "accepted.json").exists()


def test_opaque_apk_is_left_out_of_the_draft(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _alpine_app(source, "FROM python:3.12\nRUN apk add $(cat pkgs)\nCOPY app.py /srv/app.py\n")
    assert invoke(["convert", str(source), "--id", "opaque-apk", "--author", "Ada", "--auto"]) == 2
    body = json.loads((tmp_path / "state" / "opaque-apk" / "decision.draft.json").read_text(encoding="utf-8"))
    assert "packages" not in body
    plan = json.loads((tmp_path / "state" / "opaque-apk" / "plan.json").read_text(encoding="utf-8"))
    finding = next(item for item in plan["findings"] if item["code"] == "alpine-packages")
    assert finding["opaque"] is True
    assert finding["disposition"] == "stop"


def test_empty_package_list_installs_nothing(tmp_path: Path):
    source = tmp_path / "src"
    _alpine_app(source, "FROM python:3.12-alpine\nRUN apk add --no-cache musl-dev\nCOPY app.py /srv/app.py\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "omit-apk", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    accept(
        directory,
        {"author": "Ada", "packages": [], "solver": "upstream"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "apk" not in dockerfile
    assert "apt-get" not in dockerfile


def _rewritten(tmp_path: Path, text: str, packages: list[str] | None = None) -> str:
    dockerfile, _copied, _flag, _dropped = rewrite_dockerfile(
        text,
        find_base("base/web-flask"),
        tmp_path,
        packages,
    )
    return dockerfile


def test_account_commands_stay_out_of_the_scaffold(tmp_path: Path):
    dockerfile = _rewritten(
        tmp_path,
        "\n".join([
            "FROM python:3.12-alpine",
            "RUN adduser -D -u 1001 -s /bin/bash arkavidia",
            "RUN adduser --disabled-password --gecos \"\" ctf",
            "RUN addgroup -S ctf && adduser -S -D -H -G ctf app",
            "RUN deluser --remove-home old",
            "RUN useradd -ms /bin/bash kept",
            "",
        ]),
    )
    assert "FROM ${BASE_WEB_FLASK_IMAGE}" in dockerfile
    assert "RUN" not in dockerfile
    assert "adduser" not in dockerfile
    assert "useradd" not in dockerfile


def test_builder_stage_is_not_copied(tmp_path: Path):
    dockerfile = _rewritten(
        tmp_path,
        "\n".join([
            "FROM alpine:3.19 AS build",
            "RUN adduser -D build",
            "FROM python:3.12",
            "RUN adduser -D -h /srv/app app",
            "",
        ]),
    )
    assert "FROM alpine" not in dockerfile
    assert "adduser" not in dockerfile
    assert "useradd" not in dockerfile


def test_packages_are_one_install_and_accounts_are_omitted(tmp_path: Path):
    dockerfile = _rewritten(
        tmp_path,
        "FROM python:3.12-alpine\nRUN apk add --no-cache curl && adduser -D ctf\n",
        ["curl"],
    )
    assert "apt-get install -y --no-install-recommends curl" in dockerfile
    assert dockerfile.count("apt-get install") == 1
    assert "useradd" not in dockerfile
    assert "apk" not in dockerfile
    assert "adduser" not in dockerfile


def test_opaque_adduser_is_omitted(tmp_path: Path):
    dockerfile = _rewritten(tmp_path, "FROM python:3.12\nRUN adduser -D $USER\n")
    assert "adduser" not in dockerfile
    assert "RUN" not in dockerfile

    unknown = _rewritten(tmp_path, "FROM python:3.12\nRUN adduser --encrypt-home ctf\n")
    assert "adduser" not in unknown


def test_adduser_is_omitted_from_the_tree(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _alpine_app(
        source,
        "FROM python:3.12-alpine\nRUN adduser -D -u 1001 -s /bin/bash arkavidia\nCOPY app.py /srv/app.py\n",
    )
    assert invoke(["convert", str(source), "--id", "adduser-app", "--author", "Ada", "--auto"]) == 0
    directory = tmp_path / "state" / "adduser-app"
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "useradd" not in dockerfile
    assert "adduser" not in dockerfile
    assert "COPY app.py /app/app.py" in dockerfile
    assert lint_challenge(directory / "tree") == []


def test_run_places_the_challenge_in_a_contest(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _flask(source)
    assert invoke([
        "convert", str(source),
        "--id", "web-note",
        "--author", "Ada",
        "--contest", "spring-2026",
    ]) == 2
    capsys.readouterr()
    decision = tmp_path / "decision.json"
    decision.write_text(
        json.dumps({"solver": "upstream", "title": "Staff note"}),
        encoding="utf-8",
    )
    dest = tmp_path / "spring-2026"
    create_contest_tree(
        "spring-2026",
        dest,
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    assert invoke([
        "convert",
        "--resume",
        "--id", "web-note",
        "--decision", str(decision),
        "--contest", "spring-2026",
        "--dest", str(dest),
    ]) == 0
    placed = json.loads(capsys.readouterr().out)
    child = dest / "web-note"
    assert placed["path"] == str(child)
    assert placed["tree"] == str(child)
    assert not (tmp_path / "state" / "web-note").exists()
    assert not (tmp_path / "state" / "runs" / "web-note.json").exists()
    assert (child / ".hg" / "convert" / "snapshot").is_dir()
    assert (dest / "contest.yaml").is_file()
    assert (child / "services" / "web" / "app.py").is_file()
    dockerfile = (child / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM ${BASE_WEB_FLASK_IMAGE}" in dockerfile
    assert "apk" not in dockerfile
    assert "adduser" not in dockerfile
    manifest = yaml.safe_load((child / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["id"] == "spring-2026-web-note"
    assert manifest["spec"]["services"][0]["build"]["fromDigest"] == FAKE_DIGEST
    contest = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))
    assert contest["spec"]["challenges"][0]["path"] == "web-note"


def test_resume_keeps_a_ported_service_tree(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _plain_flask(source)
    dest = tmp_path / "spring-2026"
    create_contest_tree(
        "spring-2026",
        dest,
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    assert invoke([
        "convert", str(source),
        "--id", "web-note",
        "--author", "Ada",
        "--contest", "spring-2026",
        "--auto",
        "--dest", str(dest),
    ]) == 0
    capsys.readouterr()
    child = dest / "web-note"
    dockerfile = child / "services" / "web" / "Dockerfile"
    original = dockerfile.read_text(encoding="utf-8")
    dockerfile.write_text(original + "# ported\n", encoding="utf-8")
    private = child / "private"
    private.mkdir(exist_ok=True)
    (private / "solve.sh").write_text("echo agent\n", encoding="utf-8")
    (private / "writeup.md").write_text("agent writeup\n", encoding="utf-8")
    snapshot = (child / ".hg" / "convert" / "snapshot" / "app.py").read_text(encoding="utf-8")
    agents = (child / "AGENTS.md").read_text(encoding="utf-8")
    assert "leave it unchanged" in agents
    assert "Port the service tree" in agents

    decision = tmp_path / "title.json"
    decision.write_text(json.dumps({"title": "Ported note"}), encoding="utf-8")
    assert invoke([
        "convert", "--resume",
        "--id", "web-note",
        "--decision", str(decision),
        "--contest", "spring-2026",
        "--dest", str(dest),
    ]) == 0
    assert dockerfile.read_text(encoding="utf-8") == original + "# ported\n"
    assert (private / "solve.sh").read_text(encoding="utf-8") == "echo agent\n"
    assert (private / "writeup.md").read_text(encoding="utf-8") == "agent writeup\n"
    manifest = yaml.safe_load((child / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["title"] == "Ported note"
    assert manifest["spec"]["services"][0]["build"]["fromDigest"] == FAKE_DIGEST
    assert (child / ".hg" / "convert" / "snapshot" / "app.py").read_text(encoding="utf-8") == snapshot

    decision.write_text(
        json.dumps({"base": "base/web-fastapi", "title": "Ported note"}),
        encoding="utf-8",
    )
    assert invoke([
        "convert", "--resume",
        "--id", "web-note",
        "--decision", str(decision),
        "--contest", "spring-2026",
        "--dest", str(dest),
    ]) == 0
    rewritten = dockerfile.read_text(encoding="utf-8")
    assert "# ported" not in rewritten
    assert base_for_image(parse_dockerfile(rewritten).from_images[-1]).name == "base/web-fastapi"

    dockerfile.write_text(rewritten + "# ported\n", encoding="utf-8")
    assert invoke([
        "convert", str(source),
        "--id", "web-note",
        "--author", "Ada",
        "--contest", "spring-2026",
        "--auto",
        "--force",
        "--dest", str(dest),
        "--decision", str(decision),
    ]) == 0
    assert "# ported" not in dockerfile.read_text(encoding="utf-8")
    assert base_for_image(parse_dockerfile(dockerfile.read_text(encoding="utf-8")).from_images[-1]).name == "base/web-fastapi"


def test_contest_convert_defaults_the_schedule_and_resumes(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _flask(source / "flask-app")
    php = source / "old-php"
    _write(php, "Dockerfile", "FROM php:5.6-apache\nCOPY index.php /var/www/html/\n")
    _write(php, "index.php", "<?php echo 'hi';\n")
    dest = tmp_path / "contest"
    assert invoke([
        "contest", "convert", str(source),
        "--author", "Ada",
        "--contest", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
    ]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert {item["id"]: item["status"] for item in payload["items"]} == {
        "flask-app": "ok",
        "old-php": "ok",
    }
    assert (dest / ".hg" / "convert" / "snapshot").is_dir()
    assert (dest / "flask-app" / ".hg" / "convert" / "tree" / "challenge.yaml").is_file()
    assert (dest / "old-php" / ".hg" / "convert" / "snapshot").is_dir()
    assert (dest / "old-php" / "challenge.yaml").is_file()
    manifest = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["type"] == "open"
    assert manifest["spec"]["visibility"] == "draft"
    start = datetime.fromisoformat(manifest["spec"]["startsAt"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(manifest["spec"]["endsAt"].replace("Z", "+00:00"))
    assert end - start == timedelta(days=7)
    local_start = start.astimezone()
    assert (local_start.hour, local_start.minute, local_start.second) == (0, 0, 0)
    assert local_start.date() == (datetime.now().astimezone() + timedelta(days=1)).date()
    assert {item["path"] for item in manifest["spec"]["challenges"]} == {"flask-app", "old-php"}
    assert (dest / "flask-app" / "challenge.yaml").is_file()
    assert (dest / "old-php" / "challenge.yaml").is_file()

    assert invoke([
        "contest", "convert",
        "--resume",
        "--id", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
    ]) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert {item["id"]: item["status"] for item in resumed["items"]} == {
        "flask-app": "ok",
        "old-php": "ok",
    }
    assert not any(item.get("message", "").startswith("run already exists") for item in resumed["items"])


def test_contest_convert_rejects_a_reversed_window(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _flask(source / "flask-app")
    dest = tmp_path / "contest"
    assert invoke([
        "contest", "convert", str(source),
        "--author", "Ada",
        "--contest", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
        "--starts-at", "2026-04-03T00:00:00Z",
        "--ends-at", "2026-04-01T00:00:00Z",
    ]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["scope"] == "contest"
    assert payload["findings"][0]["code"] == "contest-schedule"
    assert payload["findings"][0]["message"] == "endsAt must be after startsAt"
    assert not (dest / "contest.yaml").exists()
    assert (dest / ".hg" / "convert" / "snapshot").is_dir()
    assert "path" in payload

    decision = tmp_path / "decision.json"
    decision.write_text(
        json.dumps({"endsAt": "2026-04-10T00:00:00Z"}),
        encoding="utf-8",
    )
    assert invoke([
        "contest", "convert",
        "--resume",
        "--id", "picoctf-2024",
        "--decision", str(decision),
        "--auto",
        "--dest", str(dest),
    ]) == 0
    manifest = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["startsAt"] == "2026-04-03T00:00:00Z"
    assert manifest["spec"]["endsAt"] == "2026-04-10T00:00:00Z"


def test_contest_resume_keeps_a_challenge_decision(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _flask(source / "flask-app")
    _two_bases(source / "two-base")
    dest = tmp_path / "contest"
    assert invoke([
        "contest", "convert", str(source),
        "--author", "Ada",
        "--contest", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
        "--starts-at", "2026-04-01T00:00:00Z",
        "--ends-at", "2026-04-03T00:00:00Z",
    ]) == 2
    capsys.readouterr()
    decision = tmp_path / "decision.json"
    decision.write_text(
        json.dumps({"challenges": {"two-base": {"base": "base/web-flask"}}}),
        encoding="utf-8",
    )
    assert invoke([
        "contest", "convert",
        "--resume",
        "--id", "picoctf-2024",
        "--decision", str(decision),
        "--auto",
        "--dest", str(dest),
    ]) == 0
    kept = json.loads(capsys.readouterr().out)
    assert {item["id"]: item["status"] for item in kept["items"]} == {
        "flask-app": "ok",
        "two-base": "ok",
    }
    assert (dest / "flask-app" / "challenge.yaml").is_file()
    assert (dest / "two-base" / "challenge.yaml").is_file()
    assert (dest / ".hg" / "convert" / "snapshot").is_dir()
    assert not (tmp_path / "state" / "contests" / "picoctf-2024").exists()
    assert not (tmp_path / "state" / "flask-app").exists()
    assert not (tmp_path / "state" / "two-base").exists()
    assert not (tmp_path / "state" / "runs" / "contests" / "picoctf-2024.json").exists()
    flask = yaml.safe_load((dest / "flask-app" / "challenge.yaml").read_text(encoding="utf-8"))
    assert flask["metadata"]["source"] == str(source / "flask-app")
    assert invoke([
        "contest", "convert",
        "--release",
        "--id", "picoctf-2024",
        "--dest", str(dest),
    ]) == 0
    assert not (dest / ".hg" / "convert").exists()
    assert not (dest / "flask-app" / ".hg" / "convert").exists()
    capsys.readouterr()
    assert invoke([
        "contest", "convert",
        "--resume",
        "--id", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
    ]) == 1
    missing = json.loads(capsys.readouterr().out)
    assert missing["message"].startswith("no contest snapshot for picoctf-2024")


def test_contest_success_keeps_a_workspace_it_did_not_create(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    earlier = tmp_path / "earlier"
    _flask(earlier)
    assert invoke(["convert", str(earlier), "--id", "flask-app", "--author", "Ada", "--auto"]) == 0
    capsys.readouterr()
    source = tmp_path / "src"
    _flask(source / "flask-app")
    dest = tmp_path / "contest"
    assert invoke([
        "contest", "convert", str(source),
        "--author", "Ada",
        "--contest", "picoctf-2024",
        "--auto",
        "--dest", str(dest),
        "--starts-at", "2026-04-01T00:00:00Z",
        "--ends-at", "2026-04-03T00:00:00Z",
    ]) == 0
    assert (dest / "flask-app" / "challenge.yaml").is_file()
    assert (tmp_path / "state" / "flask-app" / "ingest.json").is_file()
    assert not (tmp_path / "state" / "contests" / "picoctf-2024").exists()
    assert not (tmp_path / "state" / "runs" / "contests" / "picoctf-2024.json").exists()


def test_challenge_review_writes_agents_into_the_contest(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "both"
    _two_bases(source)
    dest = tmp_path / "spring-2026"
    create_contest_tree(
        "spring-2026",
        dest,
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    assert invoke([
        "convert", str(source),
        "--id", "two-base",
        "--author", "Ada",
        "--contest", "spring-2026",
        "--auto",
        "--dest", str(dest),
    ]) == 2
    assert (dest / "AGENTS.md").is_file()
    assert not (dest / "two-base" / "challenge.yaml").exists()
    assert (dest / "two-base" / ".hg" / "convert" / "snapshot").is_dir()


def test_flask_requirements_and_compose_flag_bind(tmp_path: Path):
    source = tmp_path / "src"
    _write(source, "Dockerfile", "FROM python:3.7-alpine\nRUN apk add socat\nCOPY chall.py /srv/chall.py\nUSER arkavidia\nCMD [\"python3\", \"chall.py\"]\n")
    _write(source, "chall.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "requirements.txt", "Flask\n")
    _write(source, "flag", "flag{secret}\n")
    _write(source, "docker-compose.yml", "services:\n  chall:\n    build: .\n    volumes:\n      - ./flag:/a2e3365b6d77:ro\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "tarot-cards", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    accept(
        directory,
        {"author": "Ada", "packages": [], "solver": "stub"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY app.py /app/app.py" in dockerfile
    assert "RUN pip install --no-cache-dir -r /app/requirements.txt" in dockerfile
    assert dockerfile.index("COPY requirements.txt") < dockerfile.index("RUN pip") < dockerfile.index("COPY app.py")
    assert "apk" not in dockerfile
    assert "USER" not in dockerfile
    manifest = yaml.safe_load((directory / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["flags"][0]["path"] == "/a2e3365b6d77"
    assert lint_challenge(directory / "tree") == []


def test_handout_flag_is_rewritten_to_the_default(tmp_path: Path):
    source = tmp_path / "src"
    _write(source, "README.md", "The flag is custom{hidden}.\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "handout", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    assert any(item["code"] == "category" for item in raised.payload["findings"])
    accept(
        directory,
        {"author": "Ada", "category": "forensic", "solver": "stub"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    manifest = yaml.safe_load((directory / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    handout = (directory / "tree" / "README.md").read_text(encoding="utf-8")
    assert manifest["spec"]["runtime"] == "static"
    assert manifest["metadata"]["category"] == "forensic"
    assert manifest["spec"]["flags"][0]["content"] == "flag{hidden}"
    assert "flag{hidden}" in handout
    assert "custom{hidden}" not in handout
    assert lint_challenge(directory / "tree") == []


def test_flag_literal_in_source_is_not_rewritten(tmp_path: Path):
    source = tmp_path / "src"
    _write(source, "README.md", "The flag is custom{hidden}.\n")
    _write(source, "app.py", "FLAG = 'custom{hidden}'\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "handout", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    assert plan["flag"]["content"] == "custom{hidden}"
    assert any(item["code"] == "flag-format" for item in plan["findings"])
    raised = _raise(lambda: accept(directory, {"author": "Ada", "solver": "stub"}, platform_lookup=FREE, env=env))
    assert raised.code == 2
    assert not (directory / "tree").exists()


def test_category_tree_discovers_each_challenge(tmp_path: Path):
    root = tmp_path / "contest"
    _write(root / "web" / "tarot", "Dockerfile", "FROM python:3.12\n")
    _write(root / "foren" / "note", "README.md", "A downloaded note.\n")
    _write(root / "foren" / "note" / "files", "secret.txt", "payload\n")
    _write(root / "solo" / "src", "Dockerfile", "FROM python:3.12\n")
    _write(root / "solo", "app.py", "print('hi')\n")
    found = {item["path"].name for item in discover(root)}
    assert found == {"tarot", "note", "solo"}

    single = tmp_path / "event"
    _write(single / "web" / "login", "Dockerfile", "FROM python:3.12\n")
    assert [item["path"].name for item in discover(single)] == ["login"]


def test_asset_directories_stay_inside_the_readme_challenge(tmp_path: Path):
    challenge = tmp_path / "I Did A Thing"
    _write(challenge, "README.md", "# I Did A Thing\n## Flag\n`Arkav7{abc}`\n")
    _write(challenge / "build", "generate.py", "print('build')\n")
    _write(challenge / "upload", "flag-enc.png", "png\n")
    _write(challenge / "upload", "encryptor.py", "print('enc')\n")
    assert [item["path"].name for item in discover(challenge)] == ["I Did A Thing"]

    parent = tmp_path / "foren"
    _write(parent / "one", "README.md", "one\n")
    _write(parent / "two", "README.md", "two\n")
    assert {item["path"].name for item in discover(parent)} == {"one", "two"}


def test_generated_handout_is_a_build_stub(tmp_path: Path):
    source = tmp_path / "src"
    _write(source, "README.md", "# Thing\n## Flag\n`Arkav7{s0_m4ny}`\n")
    _write(source / "build", "generate.py", "print('build')\n")
    _write(source / "build", "flag-original.png", "plain\n")
    _write(source / "upload", "flag-enc.png", "png\n")
    _write(source / "upload", "encryptor.py", "print('enc')\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "i-did-a-thing", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    assert plan["build_scripts"] == ["build/generate.py"]
    assert plan["flag"]["content"] == "flag{s0_m4ny}"
    accept(
        directory,
        {"author": "Ada", "category": "forensic"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    tree = directory / "tree"
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["files"] == [
        {"name": "encryptor.py", "source": "build"},
        {"name": "flag-enc.png", "source": "build"},
    ]
    assert manifest["spec"]["scripts"]["build"] == "private/build.sh"
    assert "README.md" not in {item["name"] for item in manifest["spec"]["files"]}
    stub = (tree / "private" / "build.sh").read_text(encoding="utf-8")
    assert "build.sh is a stub" in stub
    assert "private/upstream/build/generate.py" in stub
    assert "dist/flag-enc.png" in stub
    assert (tree / "private" / "upstream" / "build" / "generate.py").is_file()
    assert (tree / "private" / "upstream" / "upload" / "flag-enc.png").read_text(encoding="utf-8") == "png\n"
    assert not (tree / "README.md").exists()
    assert lint_challenge(tree) == []


def test_finished_handout_is_staged_beside_the_readme(tmp_path: Path):
    source = tmp_path / "src"
    _write(
        source,
        "README.md",
        "Format flag: `Arkav7{nama_tempat_menggunakan_snake_case}`\n\n## Flag\n`Arkav7{pawsey_supercomputing_centre}`\n",
    )
    image = source / "itsme.jpg"
    image.write_bytes(b"\xff\xd8not-a-real-jpeg")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "its-me", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    assert raised.code == 2
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    assert plan["flag"]["content"] == "flag{pawsey_supercomputing_centre}"
    assert plan["handouts"] == ["itsme.jpg"]
    accept(
        directory,
        {"author": "Ada", "category": "forensic"},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    tree = directory / "tree"
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    staged = manifest["spec"]["files"][0]
    assert staged["name"] == "itsme.jpg"
    assert staged["source"] == "staging"
    assert (tree / "itsme.jpg").read_bytes() == b"\xff\xd8not-a-real-jpeg"
    assert not (tree / "README.md").exists()
    assert "build" not in manifest["spec"]["scripts"]
    assert lint_challenge(tree) == []


def test_elf_is_copied_as_pwn(tmp_path: Path):
    source = tmp_path / "src"
    _write(source, "Dockerfile", "FROM ubuntu:20.04\nCOPY cells /home/arkavidia/cells\n")
    (source / "cells").write_bytes(b"\x7fELF" + b"\x00" * 32)
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "cells", author="Ada", env=env)["path"])
    build_plan(directory, platform_lookup=FREE, env=env)
    accept(directory, {"author": "Ada", "solver": "stub"}, platform_lookup=FREE, env=env)
    normalize(directory)
    dockerfile = (directory / "tree" / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY pwn /app/pwn" in dockerfile
    assert (directory / "tree" / "services" / "app" / "pwn").is_file()
    manifest = yaml.safe_load((directory / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["services"][0]["image"]["name"] == "challenges/pwn/cells"
    assert lint_challenge(directory / "tree") == []

    pair = tmp_path / "pair"
    _write(pair, "Dockerfile", "FROM ubuntu:20.04\nCOPY cells /home/cells\nCOPY other /home/other\n")
    (pair / "cells").write_bytes(b"\x7fELF" + b"\x00" * 16)
    (pair / "other").write_bytes(b"\x7fELF" + b"\x00" * 16)
    pair_dir = Path(ingest(str(pair), "two-elves", author="Ada", env=env)["path"])
    build_plan(pair_dir, platform_lookup=FREE, env=env)
    accept(
        pair_dir,
        {"author": "Ada", "solver": "stub", "entry": {"file": "cells", "to": "/app/pwn"}},
        platform_lookup=FREE,
        env=env,
    )
    normalize(pair_dir)
    written = (pair_dir / "tree" / "services" / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY pwn /app/pwn" in written
    assert (pair_dir / "tree" / "services" / "app" / "pwn").is_file()


def test_single_service_compose_reads_the_build_context(tmp_path: Path):
    source = tmp_path / "src"
    _write(source / "chall", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source / "chall", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(
        source,
        "docker-compose.yml",
        "services:\n  chall:\n    build: ./chall\n    ports:\n      - 8080:5000\n",
    )
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "compose-chall", author="Ada", env=env)["path"])
    build_plan(directory, platform_lookup=FREE, env=env)
    accept(directory, {"author": "Ada", "solver": "stub"}, platform_lookup=FREE, env=env)
    normalize(directory)
    tree = directory / "tree"
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["runtime"] != "static"
    assert (tree / "services" / "web" / "Dockerfile").is_file()
    assert lint_challenge(tree) == []


def test_graph_records_sidecar_init_and_refuses_an_unpinned_sidecar(tmp_path: Path):
    source = tmp_path / "src"
    _write(source / "web", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source / "web", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source / "api", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source / "api", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "dump.sql", "CREATE TABLE notes(id int);\n")
    digest = "sha256:" + "cd" * 32
    _write(
        source,
        "docker-compose.yml",
        "\n".join([
            "services:",
            "  web:",
            "    build: ./web",
            "    ports:",
            "      - 8080:5000",
            "    depends_on:",
            "      - db",
            "  api:",
            "    build: ./api",
            "  db:",
            f"    image: mysql:8.0@{digest}",
            "    volumes:",
            "      - ./dump.sql:/docker-entrypoint-initdb.d/dump.sql",
            "",
        ]),
    )
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "graph-app", author="Ada", env=env)["path"])
    build_plan(directory, platform_lookup=FREE, env=env)
    accept(directory, {"author": "Ada", "solver": "stub"}, platform_lookup=FREE, env=env)
    normalize(directory)
    tree = directory / "tree"
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    names = [item["name"] for item in manifest["spec"]["services"]]
    assert names == ["web", "api", "db"]
    assert manifest["spec"]["spawn"] == "image"
    assert not (tree / "compose.yaml").exists()
    web = manifest["spec"]["services"][0]
    api = manifest["spec"]["services"][1]
    db = manifest["spec"]["services"][2]
    assert web["dependsOn"] == ["db"]
    assert api["image"]["name"].endswith("-api")
    assert web["image"]["name"].endswith("-web")
    assert db["image"]["digest"] == digest
    assert db["init"] == [{"source": "services/db/init/dump.sql", "path": "/docker-entrypoint-initdb.d/dump.sql"}]
    assert (tree / "services" / "db" / "init" / "dump.sql").is_file()
    assert manifest["spec"]["networks"][0]["members"] == ["web", "api", "db"]
    assert lint_challenge(tree) == []

    bare = tmp_path / "bare"
    _write(bare / "web", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(bare / "web", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(bare, "docker-compose.yml", "services:\n  web:\n    build: ./web\n  db:\n    image: mysql:8.0\n")
    bare_dir = Path(ingest(str(bare), "graph-bare", author="Ada", env=env)["path"])
    raised = _raise(lambda: build_plan(bare_dir, platform_lookup=FREE, env=env))
    assert any(item["code"] == "unpinned-sidecar" for item in raised.payload["findings"])
    assert not (bare_dir / "tree").exists()


def test_convert_commands_are_on_hg():
    parser = build_parser()
    assert "convert" in candidates(parser, ["hg", "challenge"], "")
    contest = candidates(parser, ["hg", "contest"], "")
    assert "convert" in contest
    assert "import" not in contest


def _two_bases(root: Path) -> None:
    _write(root, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(root, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(root, "package.json", '{"dependencies": {"express": "4.18.0"}}\n')
    _write(root, "solve.sh", "#!/bin/sh\necho ok\n")


def test_solver_only_decision_keeps_blocking_findings(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "both"
    _two_bases(source)
    assert invoke(["convert", str(source), "--id", "two-base", "--author", "Ada"]) == 2
    capsys.readouterr()
    decision = tmp_path / "solver.json"
    decision.write_text(json.dumps({"solver": "upstream"}), encoding="utf-8")
    assert invoke(["convert", "--resume", "--id", "two-base", "--decision", str(decision)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert any(item["code"] == "multiple-bases" for item in payload["findings"])
    assert not (tmp_path / "state" / "two-base" / "tree").exists()

    host = tmp_path / "host"
    digest = "sha256:" + "cd" * 32
    _write(host, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(host, "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(
        host,
        "docker-compose.yml",
        "\n".join([
            "services:",
            "  web:",
            "    build: .",
            "    privileged: true",
            "  db:",
            f"    image: mysql:8.0@{digest}",
            "",
        ]),
    )
    assert invoke(["convert", str(host), "--id", "host-mount", "--author", "Ada"]) == 2
    capsys.readouterr()
    host_decision = tmp_path / "host.json"
    host_decision.write_text(json.dumps({"solver": "stub"}), encoding="utf-8")
    assert invoke(["convert", "--resume", "--id", "host-mount", "--decision", str(host_decision)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert any(item["code"] == "host-mount" for item in payload["findings"])
    assert not (tmp_path / "state" / "host-mount" / "tree").exists()


def test_base_choice_and_auto_finish(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "both"
    _two_bases(source)
    assert invoke(["convert", str(source), "--id", "auto-only", "--author", "Ada", "--auto"]) == 2
    assert not (tmp_path / "state" / "auto-only" / "tree").exists()

    decision = tmp_path / "base.json"
    decision.write_text(
        json.dumps({"base": "base/web-flask", "solver": "upstream"}),
        encoding="utf-8",
    )
    assert invoke([
        "convert", str(source), "--id", "chosen-base", "--author", "Ada",
        "--auto", "--decision", str(decision), "--force",
    ]) == 0
    tree = tmp_path / "state" / "chosen-base" / "tree"
    assert (tree / "challenge.yaml").is_file()
    assert lint_challenge(tree) == []


def test_sidecar_pin_accepts_a_digest_string(tmp_path: Path):
    source = tmp_path / "src"
    _write(source / "web", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(source / "web", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(source, "docker-compose.yml", "services:\n  web:\n    build: ./web\n  db:\n    image: mysql:8.0\n")
    env = _env(tmp_path)
    directory = Path(ingest(str(source), "graph-pin", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(directory, platform_lookup=FREE, env=env))
    digest = "sha256:" + "ab" * 32
    accept(
        directory,
        {"author": "Ada", "solver": "stub", "sidecars": [f"db@{digest}"]},
        platform_lookup=FREE,
        env=env,
    )
    normalize(directory)
    manifest = yaml.safe_load((directory / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    db = next(item for item in manifest["spec"]["services"] if item["name"] == "db")
    assert db["image"]["digest"] == digest

    bad = tmp_path / "bad"
    _write(bad / "web", "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(bad / "web", "app.py", "from flask import Flask\napp = Flask(__name__)\n")
    _write(bad, "docker-compose.yml", "services:\n  web:\n    build: ./web\n  db:\n    image: mysql:8.0\n")
    bad_dir = Path(ingest(str(bad), "graph-bad-pin", author="Ada", env=env)["path"])
    _raise(lambda: build_plan(bad_dir, platform_lookup=FREE, env=env))
    raised = _raise(
        lambda: accept(
            bad_dir,
            {"author": "Ada", "solver": "stub", "sidecars": ["db@sha256:nope"]},
            platform_lookup=FREE,
            env=env,
        )
    )
    assert raised.code == 1
    assert "name@sha256" in raised.payload["message"]
    assert not (bad_dir / "accepted.json").exists()
    assert not (bad_dir / "tree").exists()


def test_republish_replaces_the_challenge_directory(tmp_path: Path):
    dest = create_contest_tree(
        "spring-2026",
        tmp_path / "spring-2026",
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    first = tmp_path / "first"
    _write(first, "challenge.yaml", "name: first\n")
    _write(first, "marker.txt", "first\n")
    publish_tree(first, dest, "web-login", "spring-2026")
    listed = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))["spec"]["challenges"]
    order = next(item["sortOrder"] for item in listed if item["path"] == "web-login")

    second = tmp_path / "second"
    _write(second, "challenge.yaml", "name: second\n")
    publish_tree(second, dest, "web-login", "spring-2026")
    challenge = dest / "web-login"
    assert not (challenge / "marker.txt").exists()
    assert (challenge / "challenge.yaml").read_text(encoding="utf-8") == "name: second\n"
    again = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))["spec"]["challenges"]
    matches = [item for item in again if item["path"] == "web-login"]
    assert len(matches) == 1
    assert matches[0]["sortOrder"] == order

    occupied = dest / "taken"
    occupied.mkdir()
    (occupied / "notes.txt").write_text("keep\n", encoding="utf-8")
    raised = _raise(lambda: publish_tree(second, dest, "taken", "spring-2026"))
    assert raised.code == 1
    assert (occupied / "notes.txt").read_text(encoding="utf-8") == "keep\n"


def test_overlapping_appends_keep_both_challenges(tmp_path: Path, monkeypatch):
    dest = create_contest_tree(
        "spring-2026",
        tmp_path / "spring-2026",
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    started = threading.Event()
    release = threading.Event()
    original = yaml.safe_load
    armed = True

    def slow_load(text):
        nonlocal armed
        data = original(text)
        if armed and isinstance(data, dict) and data.get("kind") == "Contest":
            armed = False
            started.set()
            assert release.wait(timeout=5)
        return data

    monkeypatch.setattr("hg.convert.batch.yaml.safe_load", slow_load)
    errors: list[BaseException] = []

    def append(run_id: str) -> None:
        try:
            _append_challenge(dest, run_id)
        except BaseException as exc:
            errors.append(exc)

    first = threading.Thread(target=append, args=("alpha",), daemon=True)
    second = threading.Thread(target=append, args=("beta",), daemon=True)
    first.start()
    assert started.wait(timeout=5)
    second.start()
    second.join(timeout=0.2)
    assert second.is_alive()
    release.set()
    first.join(timeout=5)
    second.join(timeout=5)
    assert errors == []
    assert not first.is_alive()
    assert not second.is_alive()

    listed = yaml.safe_load((dest / "contest.yaml").read_text(encoding="utf-8"))["spec"]["challenges"]
    assert [item["path"] for item in listed] == ["alpha", "beta"]
    assert [item["sortOrder"] for item in listed] == [1, 2]


def test_archive_and_subdir_stay_inside_the_snapshot(tmp_path: Path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("../escaped.txt", "nope")
        zipped.writestr("Dockerfile", "FROM python:3.12\n")
    env = _env(tmp_path)
    raised = _raise(lambda: ingest(str(archive), "bad-zip", author="Ada", env=env))
    assert raised.code == 1
    assert not (tmp_path / "escaped.txt").exists()
    assert not (tmp_path / "state" / "escaped.txt").exists()
    assert not (tmp_path / "state" / "bad-zip").exists()

    clone = tmp_path / "clone"
    (clone / "inner").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("keep\n", encoding="utf-8")
    escaped = _raise(lambda: _take_subdir(clone, "../outside"))
    assert escaped.code == 1
    assert (outside / "secret").read_text(encoding="utf-8") == "keep\n"
    assert clone.is_dir()
    dotted = _raise(lambda: _take_subdir(clone, "."))
    assert dotted.code == 1
    assert (clone / "inner").is_dir()


def test_convert_writes_agents_and_keeps_edits(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    authored = tmp_path / "authored"
    create_contest_tree(
        "spring-2026",
        authored,
        title     = "Spring 2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    assert not (authored / "AGENTS.md").exists()

    source = tmp_path / "src"
    _flask(source / "flask-app")
    _flask(source / "note-app")
    dest = tmp_path / "contest"
    assert invoke([
        "contest", "convert", str(source),
        "--contest", "picoctf-2024",
        "--author", "Ada",
        "--auto",
        "--dest", str(dest),
        "--starts-at", "2026-04-01T00:00:00Z",
        "--ends-at", "2026-04-03T00:00:00Z",
    ]) == 0
    contest_agents = dest / "AGENTS.md"
    challenge_agents = dest / "flask-app" / "AGENTS.md"
    contest_text = contest_agents.read_text(encoding="utf-8")
    challenge_text = challenge_agents.read_text(encoding="utf-8")
    assert "coordinator" in contest_text
    assert "subagent" in contest_text
    assert "hg contest lint" in contest_text
    assert "subagent" not in challenge_text
    assert "hg contest lint" not in challenge_text
    assert "hg challenge verify" in challenge_text
    assert "leave it unchanged" in challenge_text
    assert "Port the service tree" in challenge_text
    assert (dest / "note-app" / "AGENTS.md").read_text(encoding="utf-8") == challenge_text
    assert (dest / "flask-app" / ".hg" / "convert" / "snapshot").is_dir()
    assert (dest / ".hg" / "convert" / "snapshot").is_dir()
    assert not (tmp_path / "state" / "flask-app").exists()
    assert not (tmp_path / "state" / "contests" / "picoctf-2024").exists()
    (dest / "flask-app" / ".hg" / "run.json").write_text("{}\n", encoding="utf-8")
    assert invoke([
        "contest", "convert",
        "--release",
        "--id", "picoctf-2024",
        "--dest", str(dest),
    ]) == 0
    assert not (dest / ".hg" / "convert").exists()
    assert not (dest / "flask-app" / ".hg" / "convert").exists()
    assert (dest / "flask-app" / ".hg" / "run.json").is_file()

    contest_agents.write_text("contest edit\n", encoding="utf-8")
    challenge_agents.write_text("challenge edit\n", encoding="utf-8")

    assert invoke([
        "contest", "convert", str(source),
        "--contest", "picoctf-2024",
        "--author", "Ada",
        "--auto",
        "--force",
        "--dest", str(dest),
        "--starts-at", "2026-04-01T00:00:00Z",
        "--ends-at", "2026-04-03T00:00:00Z",
    ]) == 0
    assert contest_agents.read_text(encoding="utf-8") == "contest edit\n"
    assert challenge_agents.read_text(encoding="utf-8") == "challenge edit\n"


def _plain_flask(root: Path) -> None:
    _write(root, "Dockerfile", "FROM python:3.12\nCOPY app.py /srv/app.py\n")
    _write(root, "app.py", "from flask import Flask\napp = Flask(__name__)\n")


def test_convert_omits_a_missing_solver_and_writeup(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _plain_flask(source)
    assert invoke(["convert", str(source), "--id", "flask-app", "--author", "Ada"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["solver"] == "absent"
    assert payload["writeup"] == "absent"
    tree = tmp_path / "state" / "flask-app" / "tree"
    assert not (tree / "private" / "solve.sh").exists()
    assert not (tree / "private" / "writeup.md").exists()
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["scripts"] == {}
    assert lint_challenge(tree) == []
    strict = lint_challenge(tree, strict=True)
    assert any("writeup.md" in error for error in strict)
    assert any("scripts.test" in error for error in strict)


def test_convert_copies_a_source_solver_and_writeup(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _plain_flask(source)
    _write(source, "solve.sh", "#!/bin/sh\ncurl http://127.0.0.1:5000/\n")
    _write(source, "writeup.md", "The bug is the cookie.\n")
    assert invoke(["convert", str(source), "--id", "flask-app", "--author", "Ada"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["solver"] == "upstream"
    assert payload["writeup"] == "copied"
    tree = tmp_path / "state" / "flask-app" / "tree"
    solve = (tree / "private" / "solve.sh").read_text(encoding="utf-8")
    assert "$CHALLENGE_HOST:$CHALLENGE_PORT" in solve
    assert (tree / "private" / "writeup.md").read_text(encoding="utf-8") == "The bug is the cookie.\n"
    assert not (tree / "services" / "web" / "writeup.md").exists()
    assert not (tree / "services" / "web" / "solve.sh").exists()
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["scripts"] == {"test": "private/solve.sh"}
    assert lint_challenge(tree) == []
    assert lint_challenge(tree, strict=True) == []


def test_convert_keeps_an_explicit_stub_solver(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _plain_flask(source)
    decision = tmp_path / "decision.json"
    decision.write_text(json.dumps({"solver": "stub"}), encoding="utf-8")
    assert invoke([
        "convert", str(source), "--id", "flask-app", "--author", "Ada", "--decision", str(decision),
    ]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["solver"] == "stub"
    assert payload["writeup"] == "absent"

    tree = tmp_path / "state" / "flask-app" / "tree"
    assert (tree / "private" / "solve.sh").read_text(encoding="utf-8") == SOLVE_SH
    assert not (tree / "private" / "writeup.md").exists()

    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["spec"]["scripts"] == {"test": "private/solve.sh"}
    assert lint_challenge(tree) == []


def test_contest_convert_without_a_source_asks_for_one(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    dest = tmp_path / "out"
    assert invoke(["contest", "convert", "--id", "arkav-7-qual", "--dest", str(dest)]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["message"] == "pass <source> to start, or --resume --id <workspace> to continue"
    assert not dest.exists()


def test_dot_source_uses_the_directory_name(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "PenyisihanArkav7"
    source.mkdir()
    _write(source, "README.md", "A downloaded note.\n")
    monkeypatch.chdir(source)
    dest = tmp_path / "out"
    assert invoke(["contest", "convert", ".", "--author", "Ada", "--dest", str(dest)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["contest"] == "penyisihanarkav7"
    assert payload["id"] == "penyisihanarkav7"
    assert payload["scope"] == "challenges"
    assert (dest / ".hg" / "convert" / "snapshot").is_dir()
    assert (dest / "contest.yaml").is_file()
    assert not (dest / "penyisihanarkav7" / "challenge.yaml").exists()


def test_review_writes_a_draft_and_resume_reads_it(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _write(source, "README.md", "The flag is custom{hidden}.\n")
    assert invoke(["convert", str(source), "--id", "handout", "--author", "Ada"]) == 2
    payload = json.loads(capsys.readouterr().out)
    draft = tmp_path / "state" / "handout" / "decision.draft.json"
    assert payload["decision"] == str(draft)
    body = json.loads(draft.read_text(encoding="utf-8"))
    assert body["category"] == ""
    assert "flag" not in body

    capsys.readouterr()
    assert invoke(["convert", "--resume", "--id", "handout"]) == 2
    assert not (tmp_path / "state" / "handout" / "tree").exists()

    body["category"] = "forensic"
    draft.write_text(json.dumps(body), encoding="utf-8")
    explicit = tmp_path / "solver.json"
    explicit.write_text(json.dumps({"solver": "stub"}), encoding="utf-8")
    assert invoke(["convert", "--resume", "--id", "handout", "--decision", str(explicit)]) == 2
    kept = json.loads(draft.read_text(encoding="utf-8"))
    assert kept["category"] == "forensic"
    assert not (tmp_path / "state" / "handout" / "tree").exists()

    assert invoke(["convert", "--resume", "--id", "handout"]) == 0
    manifest = yaml.safe_load((tmp_path / "state" / "handout" / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["category"] == "forensic"
    assert lint_challenge(tmp_path / "state" / "handout" / "tree") == []


def test_alpine_draft_leaves_packages_unanswered(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    _alpine_app(
        source,
        "FROM python:3.12-alpine\nRUN apk add --no-cache gcc py3-pip\nCOPY app.py /srv/app.py\n",
    )
    assert invoke(["convert", str(source), "--id", "alpine-app", "--author", "Ada", "--auto"]) == 2
    draft = tmp_path / "state" / "alpine-app" / "decision.draft.json"
    assert json.loads(draft.read_text(encoding="utf-8"))["packages"] is None
    assert invoke(["convert", "--resume", "--id", "alpine-app"]) == 2
    assert json.loads(draft.read_text(encoding="utf-8"))["packages"] is None
    assert not (tmp_path / "state" / "alpine-app" / "tree").exists()


def test_flag_in_source_is_left_out_of_the_draft(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "flagged"
    _write(source, "Dockerfile", "FROM python:3.12\nCOPY app.py /app/app.py\n")
    _write(source, "app.py", "from flask import Flask\nFLAG = 'flag{secret}'\n")
    _write(source, "solve.sh", "#!/bin/sh\necho ok\n")
    assert invoke(["convert", str(source), "--id", "flagged", "--author", "Ada", "--auto"]) == 2
    body = json.loads((tmp_path / "state" / "flagged" / "decision.draft.json").read_text(encoding="utf-8"))
    assert "flag" not in body
    plan = json.loads((tmp_path / "state" / "flagged" / "plan.json").read_text(encoding="utf-8"))
    finding = next(item for item in plan["findings"] if item["code"] == "flag-in-source")
    assert finding["disposition"] == "stop"


def test_contest_review_writes_one_decision_draft(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "repo"
    _plain_flask(source / "web" / "flask-app")
    _write(source / "misc" / "note", "README.md", "The flag is custom{hidden}.\n")
    dest = tmp_path / "out"
    assert invoke([
        "contest", "convert", str(source),
        "--contest", "picoctf-2024",
        "--author", "Ada",
        "--auto",
        "--dest", str(dest),
        "--starts-at", "2026-04-01T00:00:00Z",
        "--ends-at", "2026-04-03T00:00:00Z",
    ]) == 2
    payload = json.loads(capsys.readouterr().out)
    draft = dest / ".hg" / "convert" / "decision.draft.json"
    assert payload["decision"] == str(draft)
    body = json.loads(draft.read_text(encoding="utf-8"))
    assert set(body["challenges"]) == {"note"}
    assert body["challenges"]["note"]["category"] == ""
    note = next(item for item in payload["items"] if item["id"] == "note")
    assert note["decision"] == str(dest / "note" / ".hg" / "convert" / "decision.draft.json")
    assert (dest / "flask-app" / "challenge.yaml").is_file()
    assert not (dest / "note" / "challenge.yaml").exists()

    body["challenges"]["note"]["category"] = "forensic"
    draft.write_text(json.dumps(body), encoding="utf-8")
    assert invoke([
        "contest", "convert", "--resume", "--id", "picoctf-2024", "--dest", str(dest),
    ]) == 0
    manifest = yaml.safe_load((dest / "note" / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["category"] == "forensic"


def test_contest_schedule_draft_starts_blank(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "src"
    source.mkdir()
    _write(source, "README.md", "A note.\n")
    dest = tmp_path / "out"
    assert invoke([
        "contest", "convert", str(source),
        "--contest", "picoctf-2024",
        "--author", "Ada",
        "--dest", str(dest),
        "--starts-at", "2026-04-03T00:00:00Z",
        "--ends-at", "2026-04-01T00:00:00Z",
    ]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["scope"] == "contest"
    draft = dest / ".hg" / "convert" / "decision.draft.json"
    assert payload["decision"] == str(draft)
    body = json.loads(draft.read_text(encoding="utf-8"))
    assert body["startsAt"] == ""
    assert body["endsAt"] == ""
    assert not (dest / "contest.yaml").exists()


def _static_note(root: Path) -> None:
    _write(root, "README.md", "The flag is custom{hidden}.\n")


def test_group_directory_sets_the_static_category(tmp_path: Path, monkeypatch, capsys):
    _patch(monkeypatch, tmp_path)
    forensic = tmp_path / "foren" / "note"
    _static_note(forensic)
    assert invoke(["convert", str(forensic), "--id", "note", "--author", "Ada"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "findings" not in payload
    tree = tmp_path / "state" / "note" / "tree"
    manifest = yaml.safe_load((tree / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["category"] == "forensic"
    assert lint_challenge(tree) == []

    reversing = tmp_path / "rev" / "tune"
    _static_note(reversing)
    assert invoke(["convert", str(reversing), "--id", "tune", "--author", "Ada"]) == 0
    tune = yaml.safe_load((tmp_path / "state" / "tune" / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert tune["metadata"]["category"] == "reversing"

    capsys.readouterr()
    misc = tmp_path / "misc" / "card"
    _static_note(misc)
    assert invoke(["convert", str(misc), "--id", "card", "--author", "Ada"]) == 2
    review = json.loads(capsys.readouterr().out)
    assert any(item["code"] == "category" for item in review["findings"])
    assert not (tmp_path / "state" / "card" / "tree").exists()


def test_base_category_wins_over_the_group_directory(tmp_path: Path, monkeypatch):
    _patch(monkeypatch, tmp_path)
    source = tmp_path / "pwn" / "app"
    _plain_flask(source)
    assert invoke(["convert", str(source), "--id", "app", "--author", "Ada"]) == 0
    manifest = yaml.safe_load((tmp_path / "state" / "app" / "tree" / "challenge.yaml").read_text(encoding="utf-8"))
    assert manifest["metadata"]["category"] == "web"


def test_solver_port_replacement_keeps_longer_numbers(tmp_path: Path):
    script = tmp_path / "solve.sh"
    script.write_text("curl 127.0.0.1:80/x\ncurl 127.0.0.1:8080/y\n", encoding="utf-8")
    rewritten = _solver_text(script, 80)
    assert "$CHALLENGE_HOST:$CHALLENGE_PORT/x" in rewritten
    assert "$CHALLENGE_HOST:8080/y" in rewritten
    untouched = _solver_text(script, 0)
    assert "$CHALLENGE_HOST:80/x" in untouched
    assert "$CHALLENGE_HOST:8080/y" in untouched
