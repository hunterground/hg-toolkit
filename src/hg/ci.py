"""
GitHub Actions workflows for scaffolded trees.

HunterGround MVP uses GitHub, building image for production will be using GitHub Actions.

Scaffold writes a build workflow by default. 
On push to main, CI pulls the base images the challenge needs, builds each member image, 
pushes to GHCR, resolves the pushed digest, writes `image.registry` + `image.digest` pins
into `challenge.yaml`, and commits the pins back with `[skip ci]`. 
The author then runs `git pull` and deploys with `hg contest deploy` / `hg challenge
push`, which read the pins from the local manifest. Nothing in CI verifies,
runs, or solves; all of that stays on the author's machine.

This module owns all CI knowledge: the workflow path, the YAML text, and the
writers both scaffold paths call. Nothing in lint, build, run, verify, or the
manifests reads CI state.

Removal: deleting this module, its two call sites (`create_challenge` and
`create_contest_tree`), the `--no-ci` flags, and the tests removes CI.
"""

from pathlib import Path

## Constants --------------------------------------------------------------------
# Only provider in v1. Kept as a constant so a future `--ci` flag has a value
# to grow from; nothing branches on it yet.
PROVIDER = "github"

WORKFLOW_DIR  = Path(".github") / "workflows"
WORKFLOW_NAME = "build.yaml"

# Every template below is substituted with `%`, never `.format()`, so GitHub
# `${{ }}` expressions and shell/embedded-Python braces need no escaping. The
# single `%s` in each workflow template receives the step block.
_SETUP = """\
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install hg toolkit
        run: |
          git clone --depth 1 https://github.com/hunterground/hg-toolkit.git "$RUNNER_TEMP/hg-toolkit"
          pip install "$RUNNER_TEMP/hg-toolkit"
      - name: Check docker
        run: docker buildx version
      - name: Log in to GHCR
        uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
"""

# Pull the base and builder images a challenge's Dockerfiles need, resolved
# through the catalog so CI fetches only what the build needs. `hg challenge
# build` re-pulls any missed base through ensure_image as a backstop. No
# docker/setup-buildx-action: the default Buildx `docker` driver is required,
# because a container-driver builder cannot see the daemon image store that
# the retagged bare bases and `build --load` need (same constraint as
# base-images publish-images.yml). Shell functions do not persist across
# `run:` steps, so every step that pulls sources this definition first.
_PULL_FUNC = """\
          hg_pull_bases() {
            root="$1"
            python3 - "$root" <<'EOF'
          import sys
          from pathlib import Path

          import yaml

          from hg.catalog import base_for_image, builder_for_image
          from hg.lint import parse_dockerfile
          from hg.pull import pull_bases, pull_builders

          root = Path(sys.argv[1]).resolve()
          manifest = yaml.safe_load((root / "challenge.yaml").read_text(encoding="utf-8"))
          spec = manifest.get("spec") or {}
          members = spec.get("services") or spec.get("hosts") or []
          froms: set[str] = set()
          for member in members:
              build = member.get("build") if isinstance(member, dict) else None
              if not isinstance(build, dict):
                  continue
              context = (root / str(build.get("context", "."))).resolve()
              dockerfile = context / str(build.get("dockerfile") or "Dockerfile")
              info = parse_dockerfile(dockerfile.read_text(encoding="utf-8"))
              froms.update(info.from_images)
          bases = sorted({
              base.name for image in froms
              if (base := base_for_image(image)) is not None
          })
          builders = sorted({
              builder.name for image in froms
              if (builder := builder_for_image(image)) is not None
          })
          missing: list[str] = []
          if bases:
              print("pulling bases:", " ".join(bases))
              missing.extend(pull_bases(bases).missing)
          if builders:
              print("pulling builders:", " ".join(builders))
              missing.extend(pull_builders(builders).missing)
          if missing:
              raise SystemExit("cannot fetch image(s): " + ", ".join(missing))
          EOF
          }
"""

# Push each built `:local` member image to GHCR under
# `ghcr.io/<owner>/<repo>/<flattened-logical>:<metadata.version>`, resolve
# the pushed manifest digest with `imagetools inspect --format
# {{.Manifest.Digest}}` (the index digest, so the pin resolves on every
# platform the challenge lists), and write `image.registry` + `image.digest`
# into that member's block in `challenge.yaml`. Static challenges (no member
# with a `build` block) have nothing to push and leave the manifest alone.
# Same shape as _pin_image in src/hg/images.py, inlined so the workflow needs
# nothing but PyYAML. Shell functions do not persist across `run:` steps, so
# every step that pushes sources this definition first.
_PUSH_FUNC = """\
          hg_push_pin() {
            root="$1"
            manifest="$root/challenge.yaml"
            members="$(python3 -c "
          import sys, yaml
          manifest = yaml.safe_load(open(sys.argv[1]))
          spec = manifest.get('spec') or {}
          members = spec.get('services') or spec.get('hosts') or []
          for member in members:
              if isinstance(member, dict) and isinstance(member.get('build'), dict):
                  image = member.get('image') or {}
                  logical = image.get('name')
                  if isinstance(logical, str) and logical:
                      print(logical)
          " "$manifest")"
            if [ -z "$members" ]; then
              echo "static challenge; nothing to push"
              return 0
            fi
            version="$(python3 -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['metadata']['version'])" "$manifest")"
            owner="$(echo "${{ github.repository_owner }}" | tr '[:upper:]' '[:lower:]')"
            repo="${{ github.event.repository.name }}"
            for logical in $members; do
              flat="$(echo "$logical" | tr '/' '-')"
              remote="ghcr.io/$owner/$repo/$flat:$version"
              echo "pushing $remote"
              docker tag "$logical:local" "$remote"
              docker push "$remote"
              digest="$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$remote" || true)"
              if [ -z "$digest" ]; then
                digest="$(docker image inspect --format '{{json .RepoDigests}}' "$remote" | python3 -c "
          import json, sys
          repo = sys.argv[1]
          for item in json.load(sys.stdin):
              name, _, value = item.rpartition('@')
              if value.startswith('sha256:') and (name == repo or name.endswith('/' + repo)):
                  print(value)
                  break
          " "${remote%:*}")"
              fi
              if [ -z "$digest" ]; then
                echo "no digest recorded for $remote" >&2
                exit 1
              fi
              python3 - "$manifest" "$logical" "${remote%:*}" "$digest" <<'EOF'
          import re
          import sys
          path, logical, registry, digest = sys.argv[1:5]
          with open(path, encoding="utf-8") as fh:
              text = fh.read()
          newline = "\\r\\n" if "\\r\\n" in text else "\\n"
          ends = text.endswith(("\\n", "\\r\\n"))
          lines = text.splitlines()
          pattern = re.compile(
              rf"^(\\s*)name:\\s*(['\\"]?){re.escape(logical)}\\2\\s*(?:#.*)?$"
          )
          matches = [index for index, line in enumerate(lines) if pattern.match(line)]
          if len(matches) != 1:
              raise SystemExit(f"cannot find image.name {logical!r} in {path}")
          index = matches[0]
          indent = pattern.match(lines[index]).group(1)
          stripped = [line.strip() for line in lines]
          image_at = next(
              i for i in range(index, -1, -1)
              if stripped[i] == "image:" or stripped[i].startswith("image:")
          )
          image_indent = lines[image_at][: len(lines[image_at]) - len(lines[image_at].lstrip())]
          end = image_at + 1
          while end < len(lines):
              line = lines[end]
              if not line.strip() or line.strip().startswith("#"):
                  end += 1
                  continue
              line_indent = line[: len(line) - len(line.lstrip())]
              if len(line_indent) <= len(image_indent):
                  break
              end += 1
          key = re.compile(rf"^{re.escape(indent)}(?:registry|digest):")
          kept = [
              line for cursor, line in enumerate(lines)
              if not (image_at < cursor < end and key.match(line))
          ]
          name_at = next(cursor for cursor, line in enumerate(kept) if pattern.match(line))
          kept[name_at + 1:name_at + 1] = [
              f"{indent}registry: {registry}",
              f"{indent}digest: {digest}",
          ]
          body = newline.join(kept)
          if ends:
              body += newline
          with open(path, "w", encoding="utf-8") as fh:
              fh.write(body)
          EOF
              echo "pinned $logical -> ${remote%:*}@$digest"
            done
          }
"""

_CHALLENGE_STEPS = """\
      - name: Pull base images
        run: |
          set -eu
""" + _PULL_FUNC + """\
          hg_pull_bases .
      - name: Build challenge
        run: hg challenge build --path .
      - name: Push to GHCR and pin digests
        run: |
          set -eu
""" + _PUSH_FUNC + """\
          hg_push_pin .
      - name: Commit pins
        run: |
          set -eu
          if git diff --quiet -- challenge.yaml; then
            echo "pins unchanged; nothing to commit"
            exit 0
          fi
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add challenge.yaml
          git commit -m "Pin GHCR digests [skip ci]"
          git push
"""

# The contest workflow loops over every immediate child holding a
# `challenge.yaml` and runs the same pull, build, push, and pin per child,
# then commits every changed pin file in one `[skip ci]` commit.
_CONTEST_STEPS = """\
      - name: Build and push challenges
        run: |
          set -eu
""" + _PULL_FUNC + _PUSH_FUNC + """\
          for dir in */; do
            if [ -f "$dir/challenge.yaml" ]; then
              echo "=== $dir ==="
              hg_pull_bases "$dir"
              hg challenge build --path "$dir"
              hg_push_pin "$dir"
            fi
          done
      - name: Commit pins
        run: |
          set -eu
          if git diff --quiet; then
            echo "pins unchanged; nothing to commit"
            exit 0
          fi
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add '*/challenge.yaml'
          git commit -m "Pin GHCR digests [skip ci]"
          git push
"""

_CHALLENGE_WORKFLOW = """\
name: build

"on":
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build:
    if: github.actor != 'github-actions[bot]'
    runs-on: ubuntu-24.04
    permissions:
      contents: write
      packages: write
    steps:
%s
"""

_CONTEST_WORKFLOW = """\
name: build

"on":
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build:
    if: github.actor != 'github-actions[bot]'
    runs-on: ubuntu-24.04
    permissions:
      contents: write
      packages: write
    steps:
%s
"""

## Helper Functions ------------------------------------------------------------
# `on` is quoted: YAML 1.1 reads a bare `on:` as boolean true, which also
# breaks naive parsers of the emitted workflow. GitHub accepts the quotes.


## Main Functions --------------------------------------------------------------
def workflow_text(kind: str) -> str:
    """Render the workflow for `challenge` or `contest`."""
    if kind == "challenge":
        return _CHALLENGE_WORKFLOW % (_SETUP + _CHALLENGE_STEPS)
    if kind == "contest":
        return _CONTEST_WORKFLOW % (_SETUP + _CONTEST_STEPS)
    raise ValueError(f"unknown CI kind {kind!r}")


def write_challenge_ci(dest: Path) -> Path:
    """Write the challenge build workflow under an existing tree."""
    return _write(dest, "challenge")

def write_contest_ci(dest: Path) -> Path:
    """Write the contest build workflow under an existing tree."""
    return _write(dest, "contest")


def _write(dest: Path, kind: str) -> Path:
    directory = dest / WORKFLOW_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / WORKFLOW_NAME
    path.write_text(workflow_text(kind), encoding="utf-8")
    return path
