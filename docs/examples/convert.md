# Convert a challenge

This walkthrough turns one existing challenge directory into a HunterGround tree, then hands that tree to the same commands used after `hg challenge scaffold`. A set of challenges is at the end.

The workspace and the challenge tree are different directories. The workspace holds the snapshot, `plan.json`, and the accepted decision. `<dest>/<id>/` is the challenge to author.

```text
~/.local/state/hg/convert/web-login/     challenge workspace
  snapshot/                                copy of the source
  plan.json
  tree/                                    written on exit 0, before --dest copies it

~/.local/state/hg/convert/contests/picoctf-2024/   contest workspace

../picoctf-2024/web-login/                 the challenge to lint, run, and solve
  challenge.yaml
  contest.yaml lives in ../picoctf-2024/
```

`HG_STATE_HOME` replaces the default workspace root. `$XDG_STATE_HOME/hg/convert/` is used when that variable is set and `HG_STATE_HOME` is not. `--beside` stores a new challenge workspace at `<parent>/.hg/convert/<id>/` and a contest workspace at `<parent>/.hg/convert/contests/<id>/`.

Python 3.11 or newer. The commands below assume `pip install -e .` has already put `hg` on `PATH`.

```mermaid
flowchart TD
  source[source directory git or archive]
  convert["hg challenge convert"]
  review{exit}
  decision[decision file]
  tree["dest/id challenge tree"]
  author["hg challenge lint run solve"]
  source --> convert
  convert --> review
  review -->|0| tree
  review -->|2| decision
  decision --> convert
  review -->|1| stopNode[stop]
  tree --> author
```

## Convert

`<source>` is a local directory, a git URL, or a tar or zip archive. `--id` is the run name. With `--contest`, the platform slug is `<contest>-<id>` after both are normalized, so `--id web-login --contest picoctf-2024` proposes `picoctf-2024-web-login`. `--dest` copies the tree into a contest that already has `contest.yaml`. `metadata.id` must match `--contest`. Create that contest with `hg contest scaffold` or `hg contest convert`.

```sh
hg challenge convert ./web-login --id web-login --contest picoctf-2024 --author "Ada" \
  --dest ../picoctf-2024
```

Exit 0 prints one JSON object and writes `<dest>/<id>/`:

```json
{
  "dest": "/home/ada/picoctf-2024",
  "id": "web-login",
  "path": "/home/ada/.local/state/hg/convert/web-login/tree",
  "slug": "picoctf-2024-web-login",
  "status": "ok",
  "tree": "/home/ada/picoctf-2024/web-login"
}
```

`challenge.yaml` is in that `tree` path. `build.fromDigest` pins the catalog base. The Dockerfile is that base, then one `apt-get install` when the decision accepted packages, then `COPY` of dependency files, the `install` `RUN` lines, and `COPY` of the app. Upstream `RUN`, `USER`, `CMD`, and account commands are left out. A Flask or FastAPI entry file (`app.py`, `chall.py`, `server.py`, or `main.py`) is copied to `/app/app.py`. One ELF on `base/pwn-socat` is copied to `/app/pwn`.

A compose file is input only. The written tree is `spawn: image`: every built service and every digest-pinned sidecar, with `networks`, `dependsOn`, and env, and no `compose.yaml`. Files mounted onto a sidecar are `services/<member>/init/` plus an `init` entry. `hg challenge run` starts members in `dependsOn` order and does not mount those files. A directory with no Docker and with handout files becomes `runtime: static`.

## Exit 2

Exit 2 writes no tree. The findings are the only legal choices. Write a decision file that answers them and resume. This does not copy the source again:

```sh
hg challenge convert --id web-login --decision decision.json --dest ../picoctf-2024
```

`--dest` must already contain `contest.yaml`. Pass `--contest` when the first run did not store it.

A findings object looks like this:

```json
{
  "findings": [
    {
      "choices": ["base/web-flask", "base/web-fastapi"],
      "code": "multiple-bases",
      "descriptions": {
        "base/web-flask": "A Flask app loaded as /app/app.py on port 5000.",
        "base/web-fastapi": "A FastAPI app loaded as /app/app.py on port 8000."
      },
      "message": "several catalog bases match this challenge"
    }
  ],
  "id": "web-login",
  "status": "review"
}
```

On `multiple-bases`, set `base` to one of `choices`. Read `descriptions` to choose. On `no-base`, run `hg bases search` with the stack from the snapshot. `hg bases describe` prints the whole catalog.

The decision file may set `author`, `base`, `candidate`, `category`, `description`, `entry`, `flag`, `install`, `packages`, `platform`, `player`, `sidecars`, `slug`, `solver`, and `title`. Keys left out stay as proposed. It cannot set `user`, `entrypoint`, or `from`. `entry.to` is the absolute path that base loads. `install` entries are `pip`, `npm`, `composer`, or `apt`. On a graph, `entry` and `install` are keyed by service name. `player` is required when more than one service publishes a port. `sidecars` must be `name@sha256:<64 hex>`.

```json
{"base": "base/web-flask", "solver": "upstream"}
```

`solver` is `upstream` when the snapshot contains a solver, or `stub` for local lint only. A base that is not in the catalog is rejected. Do not accept a flag that is still inside application source, or a sidecar that has no `name@sha256:<64 hex>` digest.

Slug findings:

- `slug-taken`: set `slug` to one of the listed choices.
- `slug-truncated`: keep the cut slug, or set another `slug` of at most 64 characters that matches the platform id rule.
- `platform-unknown`: the platform was not checked. Set `"platform": "unchecked"` only after that fact is reviewed.

Exit 1 stops. Do not retry it with a weaker decision. `--force` with a source replaces the snapshot.

## Automatic conversion

`--auto` on the first command fills the safe findings. A decision file still wins on any key it sets.

- `drops-privilege` does not block. The written Dockerfile drops `USER` and `ENTRYPOINT`.
- `missing-solver` sets `solver` to `stub`. The JSON then includes `"solver": "stub"`.
- `slug-truncated` keeps the proposed slug.

These still exit 2 and write no tree: `slug-taken`, `multiple-bases`, `platform-unknown`, `no-candidate`, `multiple-candidates`, `no-base`, `unsupported-runtime`, `flag-in-source`, `flag-format`, `unpinned-sidecar`, `host-mount`, `alpine-packages`, and `player`. A flag left in source has no accepting choice. A flag whose exact bytes are part of recovery and are not `flag{}`, `hg{}`, or `ctf{}` has no accepting choice. `FROM php` older than 8 on a built member has no accepting choice.

```sh
hg challenge convert ./web-login --id web-login --contest picoctf-2024 --author "Ada" --auto \
  --dest ../picoctf-2024
```

### Alpine packages

`alpine-packages` means the last stage installs packages with `apk`. The catalog base is Debian, so those commands cannot stay. `--auto` does not choose the Debian names.

Read the finding's `alpine`, `provided`, `runs`, `base`, and `opaque`. Then read `plan.json` in the workspace and the snapshot files those commands install from (`requirements.txt`, `package.json`, `Gemfile`, `go.mod`, `composer.json`, and similar). Omit every name in `provided`. Usual mismatches: `py3-*` to `python3-*`, `build-base` to `build-essential`, `openssl-dev` to `libssl-dev`. Omit `musl-dev` on a glibc base unless a later compile still needs `libc6-dev`. Drop Alpine versions.

```json
{"packages": ["build-essential", "libssl-dev"]}
```

`"packages": []` installs nothing. When `opaque` is true, there is no accepting choice until the source command can be split. Resume with the same `--id` and `--decision`. The written Dockerfile then has one `apt-get install` for those names.

## Author the tree

After exit 0, `<dest>/<id>/` is a normal challenge. From that directory:

```sh
hg challenge lint
hg challenge build
hg challenge run
```

`run` starts every member. A health-check failure is `boot-failed`. Revise `install` and `entry` for that service, edit the copied app file when the plan names it, and resume `hg challenge convert --id <id> --decision <file>`. Do not set `user`, `entrypoint`, or `from`.

Write `private/solve.sh` only after `run` is up, then:

```sh
hg challenge solve
```

`hg challenge verify` is the later gate: strict lint, build, run, and the solver, then it removes the instance. It refuses a stub solver. `hg challenge push` publishes the catalogue record after `hg images push`. The walkthrough for those commands is [challenge.md](challenge.md). Starting every member on the platform is later orchestrator work. Today's scheduler still starts the first image.

## A repository of challenges

`hg contest convert` proposes the contest, then converts each challenge. It prints one JSON object. `--contest` defaults to the slug of the repository or directory name. `--title` defaults to that id and `--type` defaults to `open`.

A start and an end have no safe default. Without them the command exits 2, creates no destination, and does not convert challenges:

```json
{
  "contest": "picoctf-2024",
  "scope": "contest",
  "findings": [
    {
      "code": "contest-schedule",
      "fields": ["startsAt", "endsAt"],
      "message": "a contest needs a start and an end"
    }
  ],
  "id": "picoctf-2024",
  "status": "review"
}
```

The decision may set `contest`, `title`, `type`, `startsAt`, `endsAt`, `description`, `participation`, and `challenges`. `challenges` is keyed by run id. Resume does not clone the source again:

```sh
hg contest convert --id picoctf-2024 --decision decision.json --dest ../picoctf-2024 --auto
```

```json
{"startsAt": "2026-04-01T00:00:00Z", "endsAt": "2026-04-03T00:00:00Z"}
```

With the schedule on the first command, the contest and the challenges are written together:

```sh
hg contest convert ./challenges --contest picoctf-2024 --author "Ada" --auto \
  --dest ../picoctf-2024 --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z
```

Discovery:

- A child that only contains further challenge directories is expanded, so `category/challenge` is one item per challenge.
- A child with handout files and no Docker is a static challenge. It is not dropped.
- A child that already has `challenge.yaml` is copied. It is not converted again.

A challenge decision may include `entry`, `install`, `flag`, `player`, and `sidecars`.

`contest.yaml` is a draft. Each ok or ready tree is copied to `<dest>/<id>/`. A review or error item is left out.

- Exit 0: every item is `ok` or `ready`.
- Exit 2 with `"scope": "contest"`: the schedule is still missing. No challenge was converted.
- Exit 2 with `"scope": "challenges"`: at least one item is `review` and none is `error`.
- Exit 1: at least one item failed, or the contest destination could not be prepared.

A decision file can set `challenges` for the review items and resume the contest command. One item can also resume with `hg challenge convert --id <id> --decision <file> --dest ../picoctf-2024`. That does not ingest the source again. Then check the contest and deploy it. Deploy checks image pins first and publishes only when `visibility` is `published`.

```sh
hg contest lint --path ../picoctf-2024
hg contest deploy --path ../picoctf-2024
```

The contest commands are [contest.md](contest.md).
