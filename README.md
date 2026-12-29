# HunterGround Toolkit

Command-line toolkit for authoring [HunterGround](https://hunterground.io) challenges and contests. It scaffolds a tree, lints `challenge.yaml`, builds and runs the challenge instance locally, checks a solver, and pushes the record to the platform.

Python 3.11 or newer. An image scaffold reads the base digest through Docker. `build` and `run` need Docker for a container or scenario.

```sh
pip install -e .
```

That puts `hg` on `PATH`. `hg` is short for **HunterGround Toolkit** (not Mercurial). Run `hg version` for the installed release, codename, Python version, and platform, `hg version --short` for a bare version line, or `hg version --json` for machine-readable release metadata. `hg doctor` checks local prerequisites and `hg --version` prints the bare version string for scripts.

### Update the toolkit

`hg update` updates a git-checkout install from GitHub and refreshes its editable install:

```sh
hg version          # show current version, codename, and commit
hg update --check   # fetch from GitHub and report commits behind (no changes)
hg update           # git pull --ff-only and refresh pip metadata
```

`hg update` finds the checkout `hg` runs from, refuses to pull over uncommitted changes unless `--force` is passed, and runs `git pull --ff-only <remote> <branch>` (defaults: `origin` and the current branch). When the code changes — or installed package metadata is stale — it runs `python -m pip install --no-deps -e .` with the same Python interpreter so `hg version` and entry points stay in sync. Pass `--skip-install` to pull only, `--branch` or `--remote` to override the source, and `--json` for machine-readable results.

For an install that did not come from a git checkout (a wheel or unpacked tarball), `hg update` explains the alternative instead of pulling:

```sh
python3 -m pip install --upgrade git+https://github.com/hunterground/hg-toolkit.git
```

### Command names and aliases

Canonical names appear in `hg --help` and shell completion. Short aliases work anywhere a command is accepted and dispatch to the same command:

| Alias | Command |
|---|---|
| `new` | `hg challenge scaffold`, `hg contest scaffold` |
| `check` | `hg challenge lint` |
| `format` | `hg challenge fmt` |
| `log` | `hg challenge logs` |
| `add` | `hg contest add-challenge` |
| `ls` | `hg bases list`, `hg builders list`, `hg images list` |
| `show` | `hg bases describe` |

## Documentation

The canonical docs live in [`docs/`](docs/index.md) (Markdown with frontmatter). You can read them in-repo, or export/serve them as web docs:

```sh
hg docs list
hg docs show manifest
hg docs serve --open                      # live local preview (rebuilds on refresh)
hg docs export -o site --strict           # multi-page static site
hg docs export --single-file -o hg-docs.html --strict
```

The static site output can be published to GitHub Pages or any static host.

## Harness

The harness enables AI agents to use this toolkit when authoring challenges and contests. Skills under `skills/` define the agent's responsibilities, workflow, and completion criteria. The `hg` CLI remains the deterministic execution layer.

A challenge author can use the CLI directly without installing the skills.

Install the skills for supported agents:

```sh
python scripts/install-skills.py
python scripts/install-skills.py --tool all
```

`--tool` accepts `cursor`, `claude`, `codex`, `agents`, `opencode`, or `all`. `--scope user` installs into the home directory. `opencode` always installs into `~/.config/opencode/skills`. The canonical files stay in `skills/`.

### Available Skills

| Skill | Purpose | Completion |
|---|---|---|
| `hg-challenge` | Author a new challenge, including its application, environment, solver, and writeup. | `hg challenge verify` exits 0 |
| `hg-solve` | Develop a solver and writeup for an existing, already-linting challenge. | `hg challenge verify` exits 0 |
| `hg-convert` | Convert one existing challenge into HunterGround format. | Ported challenge tree follows `AGENTS.md` |
| `hg-contest-convert` | Convert a repository of challenges into a HunterGround contest. | Contest and challenge trees follow their respective `AGENTS.md` |
| `hg-contest` | Create, validate, and deploy HunterGround contests. | Validated or deployed contest |

### Recommended Workflows

- **New challenge**: Follow `hg-challenge` from initial design and scaffolding through implementation, solver development, writeup creation, and local verification. See [docs/examples/challenge.md](docs/examples/challenge.md) and [docs/examples/static-challenge.md](docs/examples/static-challenge.md).
- **New contest**: Follow `hg-contest` to scaffold, validate, and deploy contest. See [docs/examples/contest.md](docs/examples/contest.md).
- **Existing challenge conversion**: Follow `hg-convert` for one challenge or `hg-contest-convert` for a repository of challenges. Each conversion produces an `AGENTS.md` containing instructions for completing the port.
- **Converted challenge implementation**: The agent working in the destination reads `AGENTS.md` and ports the generated tree. Run `hg challenge lint`, followed by `hg challenge build` and `hg challenge run` when `spec.runtime` is not `static`. Solver and writeup development wait until requested.
- **Converted challenge solution**: Once the converted challenge passes lint, use `hg-solve` to develop its solver and writeup, then run `hg challenge verify`.
- **Contest conversion**: A contest-level `AGENTS.md` coordinates the individual challenge ports. Use one worker per child challenge, then run `hg contest lint` 

Keep converted challenges at `spec.visibility: draft` until explicitly requested for publication. Likewise, `hg contest deploy` and other publishing operations require an explicit request.

A person using `hg` directly can follow the relevant command reference and examples without installing or invoking an agent skill.

## Author a challenge

HunterGround supports two challenge runtime types:

- **Static**: players download challenge materials and solve the problem without spawning an instance.
- **Instance-based**: players interact with a running challenge instance to obtain the flag. This includes container and multi-service scenario challenges.

Both types use a `challenge.yaml` manifest to describe the challenge. Instance-based challenges additionally define their build context and runtime environment.

Use `hg challenge scaffold` to generate the initial challenge tree. The destination must be missing or empty. Scaffold writes the manifest, required directory structure, and initial implementation templates.

### Scaffold a static challenge

A static challenge requires a category but does not require a base image or Docker:

```sh
hg challenge scaffold \
  --id forensic-note-01 \
  --title "Locker note" \
  --author xathrya \
  --category forensic \
  --dest ../forensic-note-01

cd ../forensic-note-01
```

Scaffold generates the handout build script and the initial (stub) solver and writeup files.

Implement the challenge materials in the generated tree. The handout build script is `private/build.sh`, which generates downloadable materials under `dist/`.

### Scaffold an instance-based challenge

Instance-based challenges require a suitable base image. Find a suitable image before scaffolding.

```sh
hg bases search nginx
hg bases describe web-nginx
hg bases pull web-nginx

hg challenge scaffold \
  --base web-nginx \
  --id web-xss-01 \
  --title "Reflected note" \
  --author xathrya \
  --dest ../web-xss-01

cd ../web-xss-01
```

The `--base` argument accepts names such as `web-nginx` or `base/web-nginx`.

Scaffold generates:

- `challenge.yaml`, describing the challenge and its runtime.
- A Dockerfile using the selected base image.
- `private/solve.sh`, an initial solver template.
- `private/writeup.md`, an initial writeup template.
- The required challenge directory structure.

It also fills `build.fromDigest` with the selected base image's manifest-list digest.

### Implement the challenge

After scaffolding:

1. Read the generated `challenge.yaml` and inspect the complete directory structure.
2. Understand the selected base image and its capabilities.
3. Implement the challenge according to the intended difficulty, vulnerability, and exploitation path.
4. Replace the generated solver with a working solution.
5. Replace the generated writeup with a complete walkthrough.

The generated manifest and Dockerfile are starting points, not immutable files. Modify them when the implementation requires it, while preserving compatibility with the toolkit schema.

The solver must demonstrate the intended solution and print the retrieved flag to stdout. The writeup should explain the challenge, vulnerability or intended approach, exploitation steps, and flag retrieval.

### Develop and test locally

For an instance-based challenge:

```sh
hg challenge lint
hg challenge build
hg challenge run
hg challenge status
hg challenge solve
hg challenge stop
```

For a static challenge:

```sh
hg challenge lint
hg challenge build
hg challenge solve      # runs scripts.test locally (no CHALLENGE_* runtime env)
```

The commands have the following responsibilities:

| Command | Description |
|---|---|
| `lint` | Validates the challenge tree against the manifest schema. Unknown keys fail. Also warns about script permissions/shebangs/line endings and `dist/` handouts that are missing, empty, or unlisted; `--fix` repairs script permissions, CRLF endings, and missing shebangs; `--json` reports errors, warnings, and fixes as JSON. |
| `fmt` | Normalizes `challenge.yaml` formatting without changing its meaning. `--check` verifies formatting without writing. |
| `build` | Builds the local challenge image or generates static handout materials. |
| `run` | Starts an instance-based challenge and prints player connection information. `--flag <id>=<content>` overrides a dynamic flag's content (repeatable). |
| `status` | Reports the health and connection information of a running instance. |
| `solve` | Executes `scripts.test`. For container/scenario challenges it targets a running graph and injects `CHALLENGE_*`. For static challenges it builds the handout when needed and runs locally with no `CHALLENGE_*`. |
| `env` | Prints the `CHALLENGE_*` environment (host, port, connection, flags, users) that the solver receives for a running graph. `--json` prints a JSON object. |
| `exec` | Runs a command or opens an interactive `sh` shell in a running challenge container. Pass `--` before the command, e.g. `hg challenge exec web -- ls -la /app`; `--no-tty` omits the TTY. |
| `logs` | Shows logs from the running challenge containers. `--container` selects one, `-f` follows, `--tail` limits lines. |
| `stop` | Removes running challenge containers while retaining the image. |
| `clean` | Removes the local challenge image tag. |

For image challenges, `build` tags the image as `challenges/<category>/<id>:local`. Missing base images are pulled from Docker Hub under the public `hunterground` organization.

`run` binds published ports to `127.0.0.1`, generates dynamic flags as `flag{` plus 32 hex characters, and prints the player connection information.

`solve` executes the configured test script (`spec.scripts.test`). The script must print the flag on stdout. A non-zero exit or missing required flag causes the command to fail.

A running instance can be reused while developing and testing the solver. Use `stop` when the instance is no longer needed. It removes the containers and keeps the image.

For a static challenge, `build` executes `private/build.sh` and writes the generated handout under `dist/`. Static challenges have no runtime graph, but `solve` and `verify` still run the configured solver locally against the built handout.

See [docs/examples/challenge.md](docs/examples/challenge.md) for an instance-based challenge walkthrough and [docs/examples/static-challenge.md](docs/examples/static-challenge.md) for a static challenge walkthrough.

### Verify the challenge

When implementation is complete, run:

```sh
hg challenge verify
```

Use `--repeat N` to run the full verification N times with fresh instances (catches startup races and hardcoded flags), `--flag <id>=<content>` to inject a reproducible flag, and `--keep` to retain the containers and image for debugging. `--keep` and `--repeat` cannot be combined.

Verification is the final local acceptance gate. 

For instance-based challenge, it performs:

1. Strict manifest validation
2. Image build
3. Instance execution
4. Solver execution
5. Instance cleanup

For static challenges, it performs:

1. Strict manifest validation
2. Handout generation
3. Solver execution

Verification runs locally on the author's machine. CI does not run this command.

If verification failes:

1. Identify the failing stage and inspect its output.
2. Determine whether the problem is in the challenge implementation, execution environment, or toolkit.
3. Correct the underlying problem and retry.
4. If the same failure persists after a corrective attempt, stop and report the blocker.

Do not repeatedly run verification without making a meaningful correction.

A challenge is considered locally verified only when `hg challenge verify` exits with status 0.

### Publish the challenge

This is v1 publish mechanism.

Scaffolding generates `.github/workflows/build.yaml` for both static and instance-based challenges.

For instance-based challenges, the workflow builds and pushes the image to GHCR (GitHub Container Registry), then commits `image.registry` and `image.digest` to the repository with `[skip ci]`.

After the workflow succeeds:

```sh
git pull
hg challenge push
```

For manual Docker Hub publishing when CI is not used:

```sh
hg images push --namespace <dockerhub-user>
hg challenge push
```

For static challenges, there is no image to publish. The generated workflow has no image build or push stage. Handout materials are uploaded during platform registration.

`hg challenge push` registers or updates the challenge catalogue record on HunterGround. It does not upload the image again.

Local verification and platform publication are separate operations. Do not publish or register a challenge unless explicitly requested by the author.

Pass `--no-ci` when scaffolding without GitHub Actions, or delete `.github/` to remove the generated workflow.

### Manifest

The schema is [`src/hg/schema/challenge-v1.json`](src/hg/schema/challenge-v1.json). A web challenge looks like this:

```yaml
apiVersion: hg.challenge/v1
kind: Challenge
metadata:
  id: web-xss-01            # 3..64 chars: letter, then words of [a-z0-9] separated by -
  title: Reflected note
  category: web             # web, reversing, pwn, forensic, crypto, osint, mobile, blockchain
  description: Can you get the admin bot to load your page?
  difficulty: 3             # 1..10, or easy | medium | hard
  author: xathrya
  value: 100
  state: hidden             # hidden | visible
  version: "1"
spec:
  runtime: container        # container | scenario | static
  spawn: image              # image | compose. Omitted for static
  platform: [linux/amd64, linux/arm64]
  flags:
    - id: flag
      type: dynamic         # dynamic | static | regex
      path: /app/flag.txt
      owner: nginx:nginx
      mode: "0400"
      service: web
  scripts:
    test: private/solve.sh
  services:
    - name: web
      build:
        context: services/web
        dockerfile: Dockerfile
        fromDigest: sha256:…   # pinned by scaffold; required by lint --strict
      image:
        name: challenges/web/web-xss-01
      ports:
        - name: http
          container: 80
          protocol: tcp
          publish: true
      health:
        type: http          # tcp | http | exec | ready-file
        port: 80
        path: /
        status: 200
      resources:
        memoryMb: 128
        cpuMhz: 200
  networks:
    - name: default
      internal: true
      members: [web]
  player:
    entry: web.http         # <member>.<port-name>
    connection: "{url}"     # {url} {host} {port} {user}
```

`container` is one image or a small set. `scenario` is multi-daemon image (the scaffold base is `range/debian`). `static` has no Docker graph: players download `spec.files` and submit a `static` or `regex` flag. [docs/examples/static-challenge.md](docs/examples/static-challenge.md) walks through a handout whose flag is the string in the manifest.

`spawn: image` keeps `services` and `networks` in the manifest. `spawn: compose` keeps the graph in `compose.yaml` and omits those keys. The player port is a label on the service, `hg.port.http: "5000"`, and `player.entry` is still `web.http`.

The Dockerfile scaffold writes for `web-nginx`:

```dockerfile
ARG BASE_WEB_NGINX_IMAGE=base/web-nginx:latest
FROM ${BASE_WEB_NGINX_IMAGE}

COPY html/ /app/html/
```

### Solver

For a newly scaffolded challenge, `hg-challenge` is responsible for creating both the solver and writeup. For an existing converted challenge that already passes lint, use the `hg-solve` skill to develop or complete its solver and writeup.

`solve` and `verify` export the same environment. The script must print the flag on stdout. A non-zero exit, or output missing a required flag, fails the command.

```sh
#!/bin/sh
# CHALLENGE_HOST, CHALLENGE_PORT, CHALLENGE_CONNECTION
# CHALLENGE_FLAG_<ID>                  dynamic flag for this run
# CHALLENGE_USER_<MEMBER>_<NAME>       generated password
set -eu
curl -fsS "$CHALLENGE_CONNECTION"
```

Read the flag from the service the way a player would. Use `CHALLENGE_FLAG_FLAG` only when the solver needs the generated value. `hg challenge solve --script private/probe.sh` runs another script. `run` once, then `solve` as often as you need.

## Convert a challenge

`hg challenge convert` turns one directory, git URL, or archive into a HunterGround tree. `hg contest convert` turns a repository of challenges into a contest. Both print one JSON object. Exit 0 writes `AGENTS.md` into the destination. [docs/examples/convert.md](docs/examples/convert.md) walks one challenge from the source through a decision file and the port, and a repository through the contest coordinator.

The convert command writes the manifest and the service template. `AGENTS.md` then ports that template until the tree lints. An instance also builds and runs. The port reads `.hg/convert/snapshot` and leaves it unchanged. A solver and a writeup wait until someone asks. Follow `hg-solve` for that request, then `hg challenge verify`. `verify` refuses a stub solver and a missing or stub writeup.

The workspace holds the snapshot and the plan. With `--dest`, a challenge workspace is `<dest>/<id>/.hg/convert/` and a contest workspace is `<dest>/.hg/convert/`. `.hg/run.json` stays beside that directory. Without `--dest`, a challenge workspace is `~/.local/state/hg/convert/<id>/`, or `$XDG_STATE_HOME/hg/convert/<id>/`, unless `HG_STATE_HOME` is set. A contest workspace is `<state>/contests/<id>/`. `--beside` applies only without `--dest`, and stores a new workspace at `<parent>/.hg/convert/<id>/`, or a contest workspace at `<parent>/.hg/convert/contests/<id>/`. `--state` also applies only without `--dest`.

```sh
hg challenge convert ./some-challenge --id web-login --contest picoctf-2024 --author "xathrya" \
  --dest ../picoctf-2024
```

`--dest` copies the tree into that contest and keeps the snapshot at `<dest>/<id>/.hg/convert/snapshot`. Create the contest first with `hg contest scaffold` or `hg contest convert`. Exit 0 writes the tree and leaves the snapshot. `hg challenge convert --release --id <id> --dest <contest>` removes `.hg/convert` after verify and leaves `.hg/run.json`. Without `--dest`, the workspace stays, because its `tree/` is the only copy. Exit 2 returns findings and writes `decision.draft.json` in the workspace. A blank value in that file is not an answer. Resume reads it when `--decision` is omitted, and an explicit `--decision` is used instead. That resume does not copy the source again. Exit 1 stops. The workspace stays after exit 2 and exit 1.

```sh
hg challenge convert --resume --id web-login --dest ../picoctf-2024
```

`--auto` keeps a truncated slug and drops `USER` or `ENTRYPOINT`. It also accepts `multiple-bases` when one choice is backed by a dependency file and every other choice matched only in prose. It does not invent a solver or a writeup. A source solver is `"solver": "upstream"`. A missing solver is `"solver": "absent"`, and a missing writeup is `"writeup": "absent"`. A decision file still wins on any key it sets, including `"solver": "stub"` for the scaffold solver. A taken slug, a real base tie, an unchecked platform, a flag left in application source, an unpinned sidecar, a host mount, a missing base, a static challenge whose parent directory is not a known category, an unsupported runtime, an Alpine package install, several challenge directories, a builder tie, or no candidate still exits 2. A parent named `foren` or `rev` becomes `forensic` or `reversing`. Five resumes is the bound. The same finding code on the next resume ends that run.

```sh
hg contest convert ./challenges --contest picoctf-2024 --author "xathrya" --auto \
  --dest ../picoctf-2024 --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z
```

A missing start is tomorrow at 00:00 in the local timezone, and a missing end is seven days after that start. The end must be after the start. An invalid window exits 2 with `"scope": "contest"` and writes no `contest.yaml`. The same exit writes `decision.draft.json` in `<dest>/.hg/convert`. Resume with `--resume --id` and `--dest`. That reads the draft when `--decision` is omitted, it does not clone the source again, and it does not ingest a challenge that already has a snapshot. The draft may include `challenges`, an object keyed by run id, using the same keys as a challenge decision. A challenge that was already accepted stays accepted when its key is omitted. Exit 0 means every challenge is `ok` or `ready`. The snapshots stay. Exit 2 after the contest exists has `"scope": "challenges"`: at least one challenge needs review and none failed. Exit 1 means a challenge failed. Later challenges still run. A review item is left out of the contest. Resume that id with `hg challenge convert --resume --id … --dest …`. An existing destination is kept when `metadata.id` matches the proposed contest. `<source>` may be `.`. `--contest` then defaults to the slug of that directory's name.

After exit 0, open the destination and follow `AGENTS.md`. One challenge is lint, and `build` plus `run` when `spec.runtime` is not `static`. Leave `private/solve.sh` and `private/writeup.md` until someone asks for them. `hg challenge convert --release --id <id> --dest <contest>` removes that challenge's `.hg/convert` after `hg challenge verify` exits 0 and leaves `.hg/run.json`.

A contest `AGENTS.md` is the coordinator. One worker owns each child and follows `<id>/AGENTS.md`. The coordinator does not answer challenge findings and does not walk those directories. After every worker returns, run `hg contest lint`. `hg contest convert --release --id <contest> --dest <contest>` removes `<dest>/.hg/convert` and each `<dest>/<id>/.hg/convert` this contest created, after that lint passes and every accepted child is verified. A challenge workspace that already existed outside the destination is left in place. `hg contest deploy` waits until someone asks to publish. Leave `spec.visibility: draft` until then.

## Author a contest

A contest is one `contest.yaml` plus one directory per challenge. Every child directory that holds a `challenge.yaml` is included. `spec.challenges` is optional and only sets order, points, and a local visibility preview. [docs/examples/contest.md](docs/examples/contest.md) walks through an `open` contest that contains one challenge.

```sh
hg contest scaffold --id spring-2026 --title "Spring 2026" --type open \
  --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z \
  --dest ../spring-2026

hg contest lint --path ../spring-2026
hg contest challenges --path ../spring-2026
```

```yaml
apiVersion: hg.contest/v1
kind: Contest
metadata:
  id: spring-2026
  title: Spring 2026
  description: Beginner friendly weekend CTF.
  type: open          # open | mini-open | public-competition | private-competition | hiring-test
spec:
  startsAt: 2026-04-01T00:00:00Z
  endsAt: 2026-04-03T00:00:00Z
  visibility: draft   # draft | published
  challenges:
    - path: web-xss-01
      points: 250     # default: metadata.value
      sortOrder: 1
```

`open` and `mini-open` are individual. The other types accept `participation: individual` or `team` and default to `individual`.

## Platform

Staff commands talk to `https://api.hunterground.io`. Set `HG_API_URL` for another host.

`hg login --email` opens a staff session. The password is prompted and is not stored. The session tokens go into the OS keychain.

An API token (`hgt_…`, created in the admin console) manages challenges and contests without a password. Store it with `hg login --token`, or set `HG_ACCESS_TOKEN` for one shell or for CI. `HG_ACCESS_TOKEN` overrides a stored login and is not written to the keychain. `hg logout` removes a stored API token from this machine. The token stays valid on the server until it is revoked in the admin console.

```sh
docker login
hg images push --namespace <dockerhub-user>
hg login --email staff@example.com
hg whoami

hg login --token
hg whoami

hg challenge push
hg contest deploy --path ../spring-2026
```

`hg images push` tags the `:local` image as `<dockerhub-user>/challenges-<category>-<id>:<version>`, pushes it with the current Docker login, and writes `image.registry` and `image.digest`. The Hub repository must be public. `hg challenge build` tags the host architecture, so publish that image only when the platform nodes run the same one.

Alternatively, you can push the challenge or contest to github repository. The GitHub Actions will be triggered to build the image and pushes it to `ghcr.io/<owner>/<repo>/<flattened-logical>:<version>` then commits the pins. After that run is green, `git pull` brings the pin commit onto this machine. 

`hg challenge push` creates or updates the catalogue record. It does not upload the image again. It sends `image.registry@image.digest`, one flag, the port from `player.entry`, and `private/writeup.md` once that file is no longer the scaffold stub. A new challenge stays a draft unless you pass `--publish`. A local contest is published with `hg contest lint`, then `hg contest deploy`, after the pins are in `challenge.yaml`. `deploy` checks every instance pin before it creates or updates the contest, then pushes each challenge, uploads handouts built into `dist/`, and publishes the contest when `visibility: published`.

A contest that already exists on the platform, with no local tree:

```sh
hg contest create --type private-competition --slug acme-2026 --title "Acme 2026" \
  --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z
hg contest add-challenge acme-2026 web-xss-01 --points 250
hg contest publish acme-2026
```

## Images

`hg images list` prints each built member, its `:local` tag, and `registry@digest` once `hg images push` has recorded both. `hg images push --namespace <dockerhub-user>` publishes those images. `HG_REGISTRY` supplies the namespace when `--namespace` is omitted. Docker credentials stay in the Docker config; this command does not log in.

## Bases

`hg bases list` prints every base. The last column is a sentence about what the image is for. `hg bases describe` prints the same catalog as JSON, or one base when given a name (`hg bases describe web-nginx`). `hg bases search nginx` ranks names and descriptions by a substring match and an edit distance, and prints the same records plus `score`.

Scaffold accepts the ones that have a template:

| Base | Listen |
|------|--------|
| `web-nginx`, `web-php-nginx`, `web-php-apache`, `web-openresty` | HTTP 80 |
| `web-flask` | HTTP 5000 |
| `web-fastapi`, `web-express`, `web-django` | HTTP 8000 |
| `web-sinatra` | HTTP 4567 |
| `web-rails` | HTTP 3000 |
| `java`, `python`, `nodejs`, `ruby`, `php`, `web-uwsgi`, `web-tomcat` | HTTP 8080 |
| `python-socat`, `nodejs-socat`, `python-gmpy2`, `python-numpy` | TCP 5000, `nc {host} {port}` |
| `range/debian` | SSH 22 |

`hg bases pull` with no name pulls every base and retags it to the bare name the templates use (`base/web-nginx:latest`). A name, or several names, pulls only those bases. A missing image is reported and the rest of the set is still pulled. The command exits non-zero after the set finishes when any image was missing.

## Builders

`hg builders list` prints every compile-stage image. `hg builders pull` with no name pulls every builder and retags it to the bare name a challenge Dockerfile uses (`builder/cpp:latest` from `hunterground/builder-cpp:latest`). A name, or several names, pulls only those builders (`hg builders pull cpp java`). A missing image is reported and the rest of the set is still pulled.

`anchor` is `linux/amd64` only. The other builders are `linux/amd64` and `linux/arm64`.

`hg challenge build` pulls a missing catalog builder stage the same way it pulls a missing base. `FROM scratch` and upstream images are left as written.

## Completion

```sh
eval "$(hg completion bash)"   # ~/.bashrc
eval "$(hg completion zsh)"    # ~/.zshrc, after compinit
hg completion fish > ~/.config/fish/completions/hg.fish
```

## Tests

```sh
pip install -e '.[dev]'
pytest
```

The tests do not need a Docker daemon.
