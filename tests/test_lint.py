"""
    HunterGround Toolkit
    Test for linting the challenge
"""

from hg.lint        import check_challenge, lint_challenge
from hg.scaffold    import create_challenge
import yaml


_DYNAMIC_FLAG = {
    "id":      "flag",
    "type":    "dynamic",
    "path":    "/flag",
    "owner":   "root:root",
    "mode":    "0400",
    "service": "web",
}


## Helper Functions ----------------------------------------------------------------------
def _scaffold(tmp_path):
    return create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")


def _write_manifest(root, manifest):
    (root / "challenge.yaml").write_text(
        yaml.safe_dump(manifest, sort_keys=False),
        encoding="utf-8",
    )


def _manifest(root):
    return yaml.safe_load((root / "challenge.yaml").read_text(encoding="utf-8"))


## Main Tests ---------------------------------------------------------------------------
def test_lint_rejects_a_second_from(tmp_path):
    root = _scaffold(tmp_path)
    dockerfile = root / "services" / "web" / "Dockerfile"
    dockerfile.write_text(dockerfile.read_text(encoding="utf-8") + "\nFROM scratch\n", encoding="utf-8")
    errors = lint_challenge(root)
    assert any("allowlisted" in error for error in errors)


def test_lint_rejects_entrypoint(tmp_path):
    root = _scaffold(tmp_path)
    dockerfile = root / "services" / "web" / "Dockerfile"
    dockerfile.write_text(
        dockerfile.read_text(encoding="utf-8") + '\nENTRYPOINT ["/init"]\n',
        encoding="utf-8",
    )
    errors = lint_challenge(root)
    assert any("ENTRYPOINT" in error for error in errors)


def test_lint_rejects_user(tmp_path):
    root = _scaffold(tmp_path)
    dockerfile = root / "services" / "web" / "Dockerfile"
    dockerfile.write_text(dockerfile.read_text(encoding="utf-8") + "\nUSER ctf\n", encoding="utf-8")
    errors = lint_challenge(root)
    assert any("USER" in error for error in errors)


def test_lint_rejects_flag_content(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["flags"][0]["content"] = "hg{hidden}"
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("content" in error for error in errors)


def test_lint_static_content_uses_an_accepted_wrapper(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    manifest = _manifest(root)
    for content in ("flag{secret}", "hg{secret}", "ctf{secret}"):
        manifest["spec"]["flags"] = [{"id": "flag", "type": "static", "content": content}]
        _write_manifest(root, manifest)
        errors = lint_challenge(root)
        assert not any("content must be" in error for error in errors), content

    manifest["spec"]["flags"] = [{"id": "flag", "type": "static", "content": "custom{secret}"}]
    _write_manifest(root, manifest)
    assert any("content must be" in error for error in lint_challenge(root))

    manifest["spec"]["flags"] = [{"id": "flag", "type": "regex", "content": r"secret-\d+"}]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert not any("content must be" in error for error in errors)
    assert not any("is not a regex" in error for error in errors)

    manifest["spec"]["flags"] = [{"id": "flag", "type": "static", "content": "flag{secret}", "format": "ctf"}]
    _write_manifest(root, manifest)
    assert any("format does not match" in error for error in lint_challenge(root))


def test_lint_rejects_a_ctf_literal_in_the_tree(tmp_path):
    root = _scaffold(tmp_path)
    page = root / "services" / "web" / "html" / "index.html"
    page.write_text(page.read_text(encoding="utf-8") + "\nctf{hidden}\n", encoding="utf-8")
    errors = lint_challenge(root)
    assert any("flag literal" in error for error in errors)


def test_lint_rejects_a_static_flag_on_an_instance(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    for kind in ("static", "regex"):
        manifest["spec"]["flags"] = [{"id": "flag", "type": kind, "content": "hg{fixed}"}]
        _write_manifest(root, manifest)
        errors = lint_challenge(root)
        assert any("must be dynamic" in error for error in errors), kind
        assert any("static challenge" in error for error in errors), kind
        assert not any("path" in error for error in errors), kind


def test_lint_rejects_a_dynamic_flag_on_a_static_challenge(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    manifest = _manifest(root)
    manifest["spec"]["flags"] = [_DYNAMIC_FLAG]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("static or regex" in error for error in errors)
    assert not any("content is required" in error for error in errors)


def test_lint_accepts_a_static_password(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["users"] = [{"name": "player", "password": "secret"}]
    _write_manifest(root, manifest)
    assert lint_challenge(root) == []

def test_lint_rejects_password_with_generated(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["users"] = [
        {"name": "player", "password": "secret", "passwordFrom": "generated"}
    ]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("password" in error for error in errors)

def test_lint_rejects_gid_without_group(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["users"] = [{"name": "player", "gid": 1001}]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("gid requires a group" in error for error in errors)

def test_lint_rejects_duplicate_user_name(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["users"] = [
        {"name": "player", "passwordFrom": "generated"},
        {"name": "player", "passwordFrom": "generated"},
    ]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("duplicated" in error for error in errors)

def test_lint_rejects_a_reserved_scenario_uid(tmp_path):
    root = create_challenge("range/debian", "range-debian-01", tmp_path / "range-debian-01")
    manifest = _manifest(root)
    manifest["spec"]["hosts"][0]["users"] = [{"name": "player", "uid": 101, "passwordFrom": "generated"}]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("reserved" in error for error in errors)


def test_lint_rejects_a_private_context(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["build"]["context"] = "private"
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("private" in error for error in errors)


def test_lint_rejects_a_missing_writeup(tmp_path):
    root = _scaffold(tmp_path)
    (root / "private" / "writeup.md").unlink()
    assert lint_challenge(root) == []

    errors = lint_challenge(root, strict=True)
    assert any("writeup.md" in error for error in errors)


def test_lint_rejects_a_mismatched_image_name(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["spec"]["services"][0]["image"]["name"] = "challenges/web-xss-01/web"
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("challenges/web/web-xss-01" in error for error in errors)


def test_lint_suffixes_the_member_when_several_images_are_built(tmp_path):
    root = _scaffold(tmp_path)
    bot = root / "services" / "bot"
    bot.mkdir()
    (bot / "Dockerfile").write_text(
        (root / "services" / "web" / "Dockerfile").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    manifest = _manifest(root)
    web = manifest["spec"]["services"][0]
    second = {
        "name": "bot",
        "build": {"context": "services/bot", "dockerfile": "Dockerfile"},
        "image": {"name": "challenges/web/web-xss-01-bot"},
        "ports": web["ports"],
        "health": web["health"],
        "resources": web["resources"],
    }
    web["image"]["name"] = "challenges/web/web-xss-01-web"
    manifest["spec"]["services"] = [web, second]
    manifest["spec"]["networks"][0]["members"] = ["web", "bot"]
    manifest["spec"]["flags"][0]["service"] = "web"
    _write_manifest(root, manifest)
    assert lint_challenge(root) == []

    web["image"]["name"] = "challenges/web/web-xss-01"
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("challenges/web/web-xss-01-web" in error for error in errors)


def test_lint_rejects_scenario_health_that_is_not_ready(tmp_path):
    root = create_challenge("range/debian", "range-debian-01", tmp_path / "range-debian-01")
    manifest = _manifest(root)
    manifest["spec"]["hosts"][0]["health"] = {"type": "tcp", "port": 22}
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("ready-file" in error for error in errors)


def test_lint_accepts_a_numeric_difficulty(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["metadata"]["difficulty"] = 7
    _write_manifest(root, manifest)
    assert lint_challenge(root) == []


def test_lint_accepts_a_label_difficulty(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    manifest["metadata"]["difficulty"] = "hard"
    _write_manifest(root, manifest)
    assert lint_challenge(root) == []


def test_lint_accepts_a_published_image_pin(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    image = manifest["spec"]["services"][0]["image"]
    image["registry"] = "ada/challenges-web-web-xss-01"
    image["digest"] = "sha256:" + ("ab" * 32)
    _write_manifest(root, manifest)
    assert lint_challenge(root) == []


def test_lint_rejects_a_half_written_image_pin(tmp_path):
    root = _scaffold(tmp_path)
    manifest = _manifest(root)
    image = manifest["spec"]["services"][0]["image"]
    image["registry"] = "ada/challenges-web-web-xss-01"
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("image.registry and image.digest" in error for error in errors)

    manifest = _manifest(root)
    del manifest["spec"]["services"][0]["image"]["registry"]
    manifest["spec"]["services"][0]["image"]["digest"] = "sha256:" + ("ab" * 32)
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("image.registry and image.digest" in error for error in errors)


def test_lint_rejects_a_difficulty_out_of_range(tmp_path):
    root = _scaffold(tmp_path)
    for value in (0, 11):
        manifest = _manifest(root)
        manifest["metadata"]["difficulty"] = value
        _write_manifest(root, manifest)
        errors = lint_challenge(root)
        assert any("difficulty" in error for error in errors), value


def test_lint_warns_on_script_hygiene_without_failing(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    assert lint_challenge(root) == []
    assert not [w for w in check_challenge(root).warnings if "scripts." in w]

    solve = root / "private" / "solve.sh"
    solve.chmod(0o644)
    build = root / "private" / "build.sh"
    build.write_text("mkdir -p dist\r\necho hi > dist/handout.txt\r\n", encoding="utf-8")

    warnings = check_challenge(root).warnings
    assert any("scripts.test" in w and "not executable" in w for w in warnings)
    assert any("scripts.build" in w and "CRLF" in w for w in warnings)
    assert any("scripts.build" in w and "no shebang" in w for w in warnings)
    assert lint_challenge(root) == []


def test_lint_warns_on_missing_empty_and_unlisted_dist_files(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    dist = root / "dist"
    dist.mkdir()
    handout = dist / "handout.txt"

    warnings = check_challenge(root).warnings
    assert any("dist/handout.txt is missing" in w for w in warnings)

    handout.write_text("handout\n", encoding="utf-8")
    assert not [w for w in check_challenge(root).warnings if "dist/" in w]

    handout.write_text("", encoding="utf-8")
    assert any("dist/handout.txt is empty" in w for w in check_challenge(root).warnings)

    handout.write_text("handout\n", encoding="utf-8")
    (dist / "stray.txt").write_text("extra\n", encoding="utf-8")
    (dist / ".DS_Store").write_text("ignore\n", encoding="utf-8")
    warnings = check_challenge(root).warnings
    assert any("dist/stray.txt is not listed in spec.files" in w for w in warnings)
    assert not any(".DS_Store" in w for w in warnings)
    assert lint_challenge(root) == []


def test_lint_rejects_duplicate_and_unsafe_file_names(tmp_path):
    root = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    manifest = _manifest(root)
    manifest["spec"]["files"] = [
        {"name": "handout.txt", "source": "build"},
        {"name": "handout.txt", "source": "staging", "sha256": "ab" * 32},
        {"name": "..", "source": "build"},
    ]
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("name 'handout.txt' is duplicated" in error for error in errors)
    assert any("name '..' is not a file name" in error for error in errors)


def test_lint_rejects_compose_from_digest_on_a_sidecar(tmp_path):
    root = tmp_path / "web-xss-01"
    (root / "services" / "web").mkdir(parents=True)
    (root / "private").mkdir()
    (root / "private" / "solve.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    (root / "services" / "web" / "Dockerfile").write_text(
        "ARG BASE_WEB_NGINX_IMAGE=base/web-nginx:latest\nFROM ${BASE_WEB_NGINX_IMAGE}\n",
        encoding="utf-8",
    )
    (root / "compose.yaml").write_text(
        "\n".join([
            "services:",
            "  web:",
            "    build: services/web",
            "    image: challenges/web/web-xss-01",
            "    labels:",
            '      hg.port.http: "80"',
            '  db:',
            "    image: mysql@sha256:" + ("ab" * 32),
        ]),
        encoding="utf-8",
    )
    manifest = {
        "apiVersion": "hg.challenge/v1",
        "kind":       "Challenge",
        "metadata": {
            "id":          "web-xss-01",
            "title":       "Reflected note",
            "category":    "web",
            "description": "A note.",
            "difficulty":  3,
            "author":      "ada",
            "value":       100,
            "state":       "hidden",
            "version":     "1",
        },
        "spec": {
            "runtime":  "container",
            "spawn":    "compose",
            "platform": ["linux/amd64", "linux/arm64"],
            "flags": [
                {
                    "id":      "flag",
                    "type":    "dynamic",
                    "path":    "/app/flag.txt",
                    "owner":   "nginx:nginx",
                    "mode":    "0400",
                    "service": "web",
                }
            ],
            "scripts": {"test": "private/solve.sh"},
            "compose": {
                "fromDigest": {"db": "sha256:" + ("cd" * 32)},
            },
            "player": {"entry": "web.http", "connection": "{url}"},
        },
    }
    _write_manifest(root, manifest)
    errors = lint_challenge(root)
    assert any("fromDigest['db'] is not a built compose service" in error for error in errors)

