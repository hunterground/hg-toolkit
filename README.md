# HunterGround Toolkit

Command-line toolkit for authoring [HunterGround](https://hunterground.io) challenges and contests. It scaffolds a tree, lints `challenge.yaml`, builds and runs the challenge instance locally, checks a solver, and pushes the record to the platform.

Python 3.11 or newer. An image scaffold reads the base digest through Docker. `build` and `run` need Docker for a container or scenario.

```sh
pip install -e .
```

That puts `hg` on `PATH`.

## Harness

The harness is how an agent uses this toolkit. The skills in `skills/` choose the command, the order, and when to stop. A person runs `hg` directly. Install the skills for every supported agent:

```sh
python scripts/install-skills.py
python scripts/install-skills.py --tool all
```

`--tool` accepts `cursor`, `claude`, `codex`, `agents`, `opencode`, or `all`. `--scope user` installs into the home directory. `opencode` always installs into `~/.config/opencode/skills`. The canonical files stay in `skills/`.

- A new challenge follows `hg-challenge` until `hg challenge verify` exits 0, then [docs/examples/challenge.md](docs/examples/challenge.md). A static handout is [docs/examples/static-challenge.md](docs/examples/static-challenge.md).
- A new contest, or a lint and deploy after the challenges exist, follows `hg-contest`, then [docs/examples/contest.md](docs/examples/contest.md).
- Converting one existing challenge follows `hg-convert`. Converting a repository follows `hg-contest-convert`. Each skill runs the convert command and answers an exit 2 while the destination has no `AGENTS.md`. A contest-scope exit 2, the schedule window, is answered by `hg-contest-convert` before that file exists. When `AGENTS.md` is in the destination, the skill stops.
- The agent opened in the destination reads `AGENTS.md` and ports the tree: `hg challenge lint`, and `hg challenge build` plus `hg challenge run` when `spec.runtime` is not `static`. A solver, a writeup, and `hg challenge verify` wait until the instruction asks for them. A contest `AGENTS.md` is the coordinator: one worker per child, then `hg contest lint`. Leave `spec.visibility: draft`. `hg contest deploy` waits until someone asks to publish.
- A solver and a writeup for a tree that already lints follow `hg-solve`, which stays until `hg challenge verify` exits 0. A person who runs `hg` directly follows [docs/examples/convert.md](docs/examples/convert.md).

## Author a challenge

Challenge can be [static](docs/examples/static-challenge.md) or [dynamic](docs/examples/challenge.md). Static challenge don't require any instance and player only need to solve problem from handout to obtain the flag. The dynamic challenge require player to spawn and interact with instance to obtain the flag.

For static or dynamic challenge one manifest `challenge.yaml` describing the challenge. A dynamic challenge will have build context. Scaffold writes the tree outside this repository. The destination must be missing or empty.

```sh
# scaffold static challenge, must specify the category
hg challenge scaffold --id forensic-note-01 --title "Locker note" --author xathrya \
  --category forensic --dest ../forensic-note-01
cd ../forensic-note-01

# scaffold dynamic challenge, must specify the base image
hg bases pull web-nginx
hg challenge scaffold --base web-nginx --id web-xss-01 --dest ../web-xss-01
cd ../web-xss-01
```

For dynamic challenge, scaffold writes `challenge.yaml` (`spawn: image`, `state: hidden`), a Dockerfile that `FROM`s the base through a build-arg, `private/writeup.md`, and `private/solve.sh`. It fills `build.fromDigest` with the base image's manifest-list digest. `--base` accepts `web-nginx` or `base/web-nginx`. Omitting `--base` writes a static challenge with no instance and needs `--category`. Both scaffold commands also write `.github/workflows/build.yaml`. On push to `main` that workflow pulls the challenge's base images, builds, pushes to GHCR, and commits `image.registry` and `image.digest` back with `[skip ci]`. Pass `--no-ci` to skip it, or delete `.github/` to remove it.

Edit the app, replace the writeup and solver stubs, then check it locally. [docs/examples/challenge.md](docs/examples/challenge.md) walks through a Flask challenge from scaffold to `verify`.

```sh
hg challenge lint
hg challenge build
hg challenge run
hg challenge status
hg challenge solve
hg challenge stop
```

`lint` checks the tree against the schema. Unknown keys fail. `build` tags `challenges/<category>/<id>:local` (for example `challenges/web/web-xss-01:local`) and pulls a missing base from Docker Hub under the `hunterground` org. `run` binds published ports on `127.0.0.1`, generates each dynamic flag as `flag{` plus 32 hex characters, and prints the player connection. `status` reports whether each container is running, the published port, and the connection recorded by `run`. It exits non-zero when the graph is not fully up. A static challenge reports `static`. `solve` runs `scripts.test` against that graph. `stop` removes the containers and keeps the image. `clean` removes the `:local` tag as well.

A static challenge uses `lint`, `build`, and `verify`. `build` runs `private/build.sh` and writes the handout under `dist/`. `run` and `solve` stay on an image challenge. The walkthrough is [docs/examples/static-challenge.md](docs/examples/static-challenge.md).

`verify` stays on the author's machine. For an image it is strict lint, the image build, run, the solver, then cleanup. For a static challenge it is strict lint, the handout script, and the solver. CI does not run it.

```sh
hg challenge verify
```

`--strict` requires the `build.fromDigest` scaffold wrote when the challenge has an image, a writeup and solver that are not the scaffold stubs, and a `metadata.id` that matches `main` once `main` has one. A static challenge has no `build.fromDigest`. `hg challenge digest` prints the canonical `sha256:` of the manifest.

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

Staff commands talk to `https://hntr-backend.archonlabs.id`. Set `HG_API_URL` for another host.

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
