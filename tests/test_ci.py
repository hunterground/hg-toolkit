"""
    HunterGround Toolkit
    Test for scaffolding CI workflows onto challenge and contest trees
"""

from hg.ci          import workflow_text, write_challenge_ci, write_contest_ci
from hg.contest     import create_contest_tree
from hg.lint        import lint_challenge
from hg.scaffold    import create_challenge
import pytest
import yaml


## Helper Functions ------------------------------------------------------------
def _valid_workflow(path) -> dict:
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert isinstance(data, dict)
    # YAML 1.1 parses `on:` as boolean True; the template quotes it, a plain
    # `on:` is also accepted.
    assert ("on" in data or True in data) and "jobs" in data
    return data


def _runs(data: dict) -> str:
    steps = data["jobs"]["build"]["steps"]
    return "\n".join(str(step.get("run", "")) for step in steps if isinstance(step, dict))


def _trigger(data: dict) -> dict:
    return data.get("on", data.get(True))


def _assert_build_workflow(data: dict) -> None:
    job = data["jobs"]["build"]
    assert job["if"] == "github.actor != 'github-actions[bot]'"
    assert job["permissions"] == {"contents": "write", "packages": "write"}

    trigger = _trigger(data)
    assert trigger["push"]["branches"] == ["main"]
    assert "pull_request" not in trigger

    runs = _runs(data)
    assert "git clone --depth 1 https://github.com/hunterground/hg-toolkit.git" in runs
    assert "hg challenge build" in runs
    assert "pull_bases" in runs
    assert "pull_builders" in runs
    assert "ghcr.io" in runs
    assert "docker push" in runs
    assert "imagetools inspect" in runs
    assert "registry: {registry}" in runs
    assert "digest: {digest}" in runs
    assert "Pin GHCR digests [skip ci]" in runs
    assert "hg challenge verify" not in runs
    assert "hg contest lint" not in runs
    assert "setup-buildx" not in yaml.dump(data)


## Tests -----------------------------------------------------------------------
def test_challenge_workflow_builds_and_pushes(tmp_path):
    data = _valid_workflow(write_challenge_ci(tmp_path))
    _assert_build_workflow(data)
    assert "hg_push_pin ." in _runs(data)


def test_contest_workflow_builds_each_child(tmp_path):
    data = _valid_workflow(write_contest_ci(tmp_path))
    _assert_build_workflow(data)
    runs = _runs(data)
    assert 'if [ -f "$dir/challenge.yaml" ]' in runs
    assert 'hg_push_pin "$dir"' in runs


def test_workflow_text_rejects_unknown_kind():
    with pytest.raises(ValueError, match="unknown CI kind"):
        workflow_text("nope")


def test_pin_script_writes_registry_and_digest(tmp_path):
    runs = _runs(yaml.safe_load(workflow_text("challenge")))
    start = runs.index("python3 - \"$manifest\"")
    body = runs[runs.index("<<'EOF'", start) + len("<<'EOF'\n"):]
    script = body[:body.index("\nEOF")]
    manifest = tmp_path / "challenge.yaml"
    manifest.write_text(
        "spec:\n"
        "  services:\n"
        "    - name: web\n"
        "      image:\n"
        "        name: challenges/web/web-note-01\n"
        "        registry: old/name\n"
        "        digest: sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n",
        encoding="utf-8",
    )
    import subprocess
    digest = "sha256:" + "b" * 64
    completed = subprocess.run(
        ["python3", "-", str(manifest), "challenges/web/web-note-01", "ghcr.io/acme/repo/challenges-web-web-note-01", digest],
        input=script,
        text=True,
        check=False,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr
    pinned = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    image = pinned["spec"]["services"][0]["image"]
    assert image["name"] == "challenges/web/web-note-01"
    assert image["registry"] == "ghcr.io/acme/repo/challenges-web-web-note-01"
    assert image["digest"] == digest


def test_challenge_scaffold_writes_ci_by_default(tmp_path):
    dest = create_challenge("web-nginx", "web-xss-01", tmp_path / "web-xss-01")
    assert _valid_workflow(dest / ".github" / "workflows" / "build.yaml")
    assert lint_challenge(dest) == []


def test_challenge_scaffold_skips_ci_with_no_ci(tmp_path):
    dest = create_challenge(
        "web-nginx", "web-xss-02", tmp_path / "web-xss-02", with_ci=False
    )
    assert not (dest / ".github").exists()
    assert lint_challenge(dest) == []


def test_static_challenge_scaffold_writes_ci_by_default(tmp_path):
    dest = create_challenge(
        challenge_id = "forensic-note-01",
        dest         = tmp_path / "forensic-note-01",
        category     = "forensic",
    )
    assert _valid_workflow(dest / ".github" / "workflows" / "build.yaml")
    assert lint_challenge(dest) == []


def test_contest_scaffold_writes_ci_by_default(tmp_path):
    dest = create_contest_tree(
        "spring-2026",
        tmp_path / "spring-2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
    )
    assert _valid_workflow(dest / ".github" / "workflows" / "build.yaml")


def test_contest_scaffold_skips_ci_with_no_ci(tmp_path):
    dest = create_contest_tree(
        "spring-2026",
        tmp_path / "spring-2026",
        kind      = "open",
        starts_at = "2026-04-01T00:00:00Z",
        ends_at   = "2026-04-03T00:00:00Z",
        with_ci   = False,
    )
    assert not (dest / ".github").exists()
