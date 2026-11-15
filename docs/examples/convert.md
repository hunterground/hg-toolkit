# Convert a challenge

This walkthrough turns one existing challenge directory into a HunterGround tree. The convert command writes the manifest, the service template, and `AGENTS.md`. That file is the rest of the conversion: remaining findings, then the port from the snapshot into the template. A solver and a writeup are a later request. A set of challenges is at the end.

The workspace holds the snapshot, `plan.json`, and the accepted decision. With `--dest`, it lives in the tree you author.

```text
../picoctf-2024/web-login/                 the challenge to lint, run, and solve
  challenge.yaml
  .hg/convert/snapshot/                    copy of the source
  .hg/convert/plan.json
  .hg/run.json                             a local run, left in place by --release

../picoctf-2024/.hg/convert/snapshot/      the repository, for a contest conversion
contest.yaml lives in ../picoctf-2024/
```

Without `--dest`, the workspace is `~/.local/state/hg/convert/<id>/` and its `tree/` is the only copy. A contest workspace is `<state>/contests/<id>/`. `HG_STATE_HOME` replaces that root. `$XDG_STATE_HOME/hg/convert/` is used when that variable is set and `HG_STATE_HOME` is not. `--beside` and `--state` apply only without `--dest`. `--beside` stores a challenge workspace at `<parent>/.hg/convert/<id>/` and a contest workspace at `<parent>/.hg/convert/contests/<id>/`.

Python 3.11 or newer. The commands below assume `pip install -e .` has already put `hg` on `PATH`.

```mermaid
flowchart TD
  source[source directory git or archive]
  convert["hg challenge convert"]
  review{exit}
  decision[decision file]
  tree["dest/id tree and AGENTS.md"]
  port["lint, and build plus run for an instance"]
  solve["solver and writeup when asked, then verify"]
  source --> convert
  convert --> review
  review -->|0| tree
  review -->|2| decision
  decision --> convert
  review -->|1| stopNode[stop]
  tree --> port
  port --> solve
```

## Convert

`<source>` is a local directory, a git URL, or a tar or zip archive. `.` is the current directory. `--id` is the run name and is required to start. With `--contest`, the platform slug is `<contest>-<id>` after both are normalized, so `--id web-login --contest picoctf-2024` proposes `picoctf-2024-web-login`. `--dest` copies the tree into a contest that already has `contest.yaml`. `metadata.id` must match `--contest`. Create that contest with `hg contest scaffold` or `hg contest convert`. A source starts the conversion. `--resume` continues the workspace named by `--id` and takes no source.

```sh
hg challenge convert ./web-login --id web-login --contest picoctf-2024 --author "Ada" \
  --dest ../picoctf-2024
```

Exit 0 prints one JSON object and writes `<dest>/<id>/`:

```json
{
  "dest": "/home/ada/picoctf-2024",
  "id": "web-login",
  "path": "/home/ada/picoctf-2024/web-login",
  "slug": "picoctf-2024-web-login",
  "status": "ok",
  "tree": "/home/ada/picoctf-2024/web-login"
}
```

Exit 0 with `--dest` keeps the snapshot at `<dest>/<id>/.hg/convert/snapshot`. `path` and `tree` are both `<dest>/<id>/`. `hg challenge convert --release --id <id> --dest <contest>` removes `.hg/convert` after verify and leaves `.hg/run.json`. Without `--dest`, the workspace stays and `path` is its `tree/`. Exit 2 and exit 1 leave the workspace so `--resume` can continue.

`challenge.yaml` is in that `tree` path. `build.fromDigest` pins the catalog base. The Dockerfile is that base, then one `apt-get install` when the decision accepted packages, then `COPY` of dependency files, the `install` `RUN` lines, and `COPY` of the app. Upstream `RUN`, `USER`, `CMD`, and account commands are left out. A Flask or FastAPI entry file (`app.py`, `chall.py`, `server.py`, or `main.py`) is copied to `/app/app.py`. One ELF on `base/pwn-socat` is copied to `/app/pwn`.

A compose file is input only. The written tree is `spawn: image`: every built service and every digest-pinned sidecar, with `networks`, `dependsOn`, and env, and no `compose.yaml`. Files mounted onto a sidecar are `services/<member>/init/` plus an `init` entry. `hg challenge run` starts members in `dependsOn` order and does not mount those files. A directory with no Docker and with handout files becomes `runtime: static`.

## Exit 2

Exit 2 writes no tree. The findings are the only legal choices. The command writes `decision.draft.json` in the workspace and prints its path as `decision`. Edit that file. A blank `""` or `null` is not an answer. `"packages": []` means install nothing. Resume reads the draft when `--decision` is omitted. `--decision` uses that file instead and does not merge it with the draft. This does not copy the source again:

```sh
hg challenge convert --resume --id web-login --dest ../picoctf-2024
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

The decision file may set `author`, `base`, `builder`, `candidate`, `category`, `description`, `entry`, `flag`, `handout`, `install`, `packages`, `platform`, `player`, `sidecars`, `slug`, `solver`, `title`, and `version`. `version` is `latest` or a release such as `7.2`. Keys left out stay as proposed. It cannot set `user`, `entrypoint`, or `from`. `entry.to` is the absolute path that base loads. `install` entries are `pip`, `npm`, `composer`, or `apt`. On a graph, `entry` and `install` are keyed by service name. `player` is required when more than one service publishes a port. `sidecars` must be `name@sha256:<64 hex>`.

```json
{"base": "base/web-flask", "solver": "upstream"}
```

`solver` is `upstream` when the snapshot contains a solver. Leave it unset to omit `private/solve.sh`. `stub` writes the scaffold solver and is only for a decision that asks for it. A writeup named `writeup.md` or `solution.md` is copied to `private/writeup.md`. No writeup is invented. The JSON reports `solver` as `upstream`, `stub`, or `absent`, and `writeup` as `copied` or `absent`. A base that is not in the catalog is rejected. Do not accept a flag that is still inside application source, or a sidecar that has no `name@sha256:<64 hex>` digest.

Slug findings:

- `slug-taken`: set `slug` to one of the listed choices.
- `slug-truncated`: keep the cut slug, or set another `slug` of at most 64 characters that matches the platform id rule.
- `platform-unknown`: the platform was not checked. Set `"platform": "unchecked"` only after that fact is reviewed.

Exit 1 stops. Do not retry it with a weaker decision. `--force` with a source replaces the snapshot.

## Automatic conversion

`--auto` on the first command fills the safe findings. A decision file still wins on any key it sets.

- `drops-privilege` does not block. The written Dockerfile drops `USER` and `ENTRYPOINT`.
- `slug-truncated` keeps the proposed slug.
- A missing solver or writeup does not block. Neither file is created unless the source has it.

`--auto` also accepts `multiple-bases` when one choice is backed by a dependency file and every other choice matched only in prose. A source file, an image, or a second dependency file stays a tie.

Each finding carries `disposition`. `choose` sets one key to one of `choices`. `map` supplies a value the schema checks, including Alpine `packages` and an unpinned sidecar. `stop` has no accepting key. `note` is already accepted. `multiple-bases` includes `evidence` keyed by base name. A mapped `alpine-packages` finding includes `suggestions` for `build-base`, `openssl-dev`, and `py3-*`. An opaque `alpine-packages` finding is `stop` and is left out of `decision.draft.json`.

These still exit 2 and write no tree until a decision answers them: `slug-taken`, a tied `multiple-bases`, `multiple-builders`, `builder-base`, `platform-unknown`, `multiple-candidates`, `no-base`, `category`, `unpinned-sidecar`, a mapped `alpine-packages`, `player`, and `runtime-version`. These are `stop` and have no accepting choice: `no-candidate`, `unsupported-runtime`, `flag-in-source`, `flag-format`, `host-mount`, and an opaque `alpine-packages`. A flag left in source has no accepting choice. A flag whose exact bytes are part of recovery and are not `flag{}`, `hg{}`, or `ctf{}` has no accepting choice.

`runtime-version` sets `version` to `latest` or the upstream release. `latest` keeps the catalog `:latest` tag. A source that uses `create_function`, `each(`, `money_format`, `mbstring.func_overload`, or `assert` of a string is `runtime-locked`: conversion writes `base/<name>:<version>` and does not wait. When that tag has no hub digest, the result lists it in `base-unpublished` and the manifest omits `build.fromDigest`. A PHP file with no such construct, including `FROM php:5.6`, stays on `:latest` (`runtime-default`). A `composer.json` PHP constraint below 8, with none of those constructs, is the `runtime-version` choice.

An agent on `hg-convert` answers exit 2 only while the destination has no `AGENTS.md`. It writes the `choose` and `map` keys and resumes, up to five times. The same finding code on the next resume ends the run. On exit 1 it resumes once when the command or the decision value is invalid. When the destination has `AGENTS.md`, that skill stops. The agent opened there follows `AGENTS.md`: finish the findings, port the service tree, then lint, and build and run when the challenge is an instance. A solver, a writeup, and `hg challenge verify` wait until the instruction asks for them. A person can stop after any exit and resume later.

```sh
hg challenge convert ./web-login --id web-login --contest picoctf-2024 --author "Ada" --auto \
  --dest ../picoctf-2024
```

### Alpine packages

`alpine-packages` means the last stage installs packages with `apk`. The catalog base is Debian, so those commands cannot stay. `--auto` does not choose the Debian names.

Read the finding's `alpine`, `provided`, `runs`, `base`, `opaque`, and `suggestions`. Then read `plan.json` in the workspace and the snapshot files those commands install from (`requirements.txt`, `package.json`, `Gemfile`, `go.mod`, `composer.json`, and similar). Omit every name in `provided`. `suggestions` already maps `py3-*` to `python3-*`, `build-base` to `build-essential`, and `openssl-dev` to `libssl-dev`. An unmapped name stays a question. Omit `musl-dev` on a glibc base unless a later compile still needs `libc6-dev`. Drop Alpine versions.

```json
{"packages": ["build-essential", "libssl-dev"]}
```

`"packages": []` installs nothing. When `opaque` is true, there is no accepting choice until the source command can be split. Resume with `--resume`, the same `--id`, and `--decision`. The written Dockerfile then has one `apt-get install` for those names.

### Compiled challenges

A compiled challenge has a builder and a runtime base. The builder produces the executable. The base serves it. `needs-builder` is a note. `multiple-builders` sets `builder` to one of `choices`. `builder-base` sets `base` to one of `choices`. The written Dockerfile is `FROM <builder> AS build`, then `FROM` the catalog base, then `COPY --from=build` of the executable.

`go.mod` or `*.go` uses `builder/go`. `Cargo.toml` uses `builder/rust`. `pom.xml`, `build.gradle`, or `*.java` uses `builder/java`. `*.c`, `*.cpp`, or `CMakeLists.txt` uses `builder/cpp`. `build.zig` uses `builder/zig`. `foundry.toml` uses `builder/foundry`. `Scarb.toml` uses `builder/scarb`. `Anchor.toml` uses `builder/anchor`. A foreign architecture named in the Dockerfile uses `builder/cpp-cross`. HTTP source uses `base/web-native`. Java with Spring uses `base/web-spring`, and other Java uses `base/java`. A raw TCP program uses `base/pwn-socat`. `builder/cpp-cross` uses `base/pwn-qemu`. The chain builders use `base/eth`, `base/cairo`, and `base/solana`. An ELF or a jar already in the tree needs no builder.

## Port the tree

After exit 0, open `<dest>/<id>/` and follow `AGENTS.md`. The snapshot is `.hg/convert/snapshot`. A source solver is already `private/solve.sh`. A source writeup is already `private/writeup.md`. Leave an absent file and a stub as they are.

A static tree whose files are `source: staging` finishes at lint. The handout is already in the tree. Do not build an image, and do not call `run`. When `private/build.sh` contains `build.sh is a stub`, replace that script so `hg challenge build` writes every `spec.files` name under `dist/`. The only inputs are the files under `private/upstream/`. Do not invent player files. Then run `hg challenge lint` and `hg challenge build`.

```sh
hg challenge lint
```

For an image, also:

```sh
hg challenge build
hg challenge run
```

`run` starts every member. The written `services/<name>/Dockerfile` and the files copied beside it are the template for the chosen base. Finish every decision and the last resume before porting. A resume that changes `base`, `packages`, `install`, `entry`, `builder`, or `version` replaces `services/`.

After that resume, port the snapshot into the template. Edit the destination Dockerfile and the other files in the service build context so the image lints, builds, and passes the health check. Keep the last stage on the catalog base already pinned in the manifest. Do not set `user`, `entrypoint`, or `from`. Do not set `USER` or `ENTRYPOINT` in the final stage, bake a flag, or copy `private/`. Do not hand-edit `build.fromDigest`.

A later resume that leaves those template inputs unchanged keeps the port, including `private/solve.sh` and `private/writeup.md` when they are already in the tree. `challenge.yaml` still comes from the new write. `--force` replaces `services/`. When `run` reports `health check timed out`, fix that service tree. Set `install` and `entry` and resume only when those decisions are wrong, and do that before relying on a port.

This is the end of the conversion for that challenge. A static tree ends at lint, or at lint and build when the handout script was replaced. An instance ends at `hg challenge build` and `hg challenge run`. Leave `hg challenge verify` until both a real solver and a real writeup are in the tree.

## Solver and writeup

Write `private/solve.sh` and `private/writeup.md` only when someone asks. An agent follows the `hg-solve` skill for each named file and leaves the other file untouched. The only edit allowed in `challenge.yaml` is setting `spec.scripts.test` to `private/solve.sh` when that key is absent and a solver was requested. Do not otherwise edit `challenge.yaml` or a Dockerfile. A failure to boot an image goes back to the port above. Resume `install` and `entry` only when those decisions are wrong, and do that before relying on a port.

`hg challenge verify` runs only after both files are real. For an image it is strict lint, the image build, run, and the solver, then it removes the instance. For a static challenge it is strict lint, the handout script when `scripts.build` is set, and the solver. It does not start a container. It refuses a stub solver and a missing or stub writeup. The same failure on the next run ends that phase.

```sh
hg challenge verify
```

An instance check is `hg challenge run`, then `hg challenge solve`, then `hg challenge verify`. A static check is `hg challenge verify` alone. `hg challenge convert --release --id <id> --dest <contest>` removes `.hg/convert` after that verify exits 0 and leaves `.hg/run.json`. `hg challenge push` publishes the catalogue record after the image pin is in the manifest. The walkthrough for an image written from scaffold is [challenge.md](challenge.md). A static handout is [static-challenge.md](static-challenge.md). Starting every member on the platform is later orchestrator work. Today's scheduler still starts the first image.

## A repository of challenges

`hg contest convert` proposes the contest, then converts each challenge. It prints one JSON object. `<source>` may be `.`. `--contest` defaults to the slug of the resolved directory name. `--id` names the workspace and defaults to `--contest` or that directory name. `--title` defaults to the contest id and `--type` defaults to `open`. A source starts the conversion. `--resume` continues it and takes no source.

A missing start is tomorrow at 00:00 in the local timezone. A missing end is seven days after the start. Both values are RFC 3339. The end must be after the start. A reversed or equal window exits 2 with `"scope": "contest"`, creates no destination, and does not convert challenges:

```json
{
  "contest": "picoctf-2024",
  "scope": "contest",
  "findings": [
    {
      "code": "contest-schedule",
      "message": "endsAt must be after startsAt",
      "startsAt": "2026-04-03T00:00:00Z",
      "endsAt": "2026-04-01T00:00:00Z"
    }
  ],
  "id": "picoctf-2024",
  "status": "review"
}
```

The decision may set `contest`, `title`, `type`, `startsAt`, `endsAt`, `description`, `participation`, and `challenges`. `challenges` is keyed by run id. Exit 2 writes one `decision.draft.json` in the contest workspace. Contest findings fill the top-level keys. Each challenge still in review gets a `challenges` entry, and a challenge that is now `ok` is dropped from the file. Resume reads that draft when `--decision` is omitted. It does not clone the source again, and it does not ingest a challenge that already has a snapshot. An accepted challenge with no new decision stays as it is. The contest window from the last run is kept, so a later edit can correct only the field that failed:

```sh
hg contest convert --resume --id picoctf-2024 --dest ../picoctf-2024 --auto
```

```json
{"endsAt": "2026-04-10T00:00:00Z"}
```

With the schedule on the first command, the contest and the challenges are written together:

```sh
hg contest convert ./challenges --contest picoctf-2024 --author "Ada" --auto \
  --dest ../picoctf-2024 --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z
```

Discovery:

- A child that only contains further challenge directories is expanded, including when it contains one challenge. `category/challenge` is one item.
- A child with handout files and no Docker is a static challenge. A directory with a README stays one challenge when its children have no README, Dockerfile, or `challenge.yaml`. Those children are the build inputs or the handout. A child with its own README is its own challenge.
- A Dockerfile in a build directory such as `src/` stays with the challenge that contains the rest of the files.
- A child that already has `challenge.yaml` is copied. It is not converted again.
- A static challenge takes its category from the parent directory when that name is `web`, `crypto`, `pwn`, `osint`, `mobile`, `blockchain`, `foren`, `forensic`, `forensics`, `rev`, `re`, or `reversing`. `misc` still asks for a decision. Set `category` to one of the finding's choices.

A challenge decision may include `entry`, `install`, `flag`, `handout`, `player`, and `sidecars`. `handout` is one of the finding's directory names when more than one directory could be the player files.

`contest.yaml` is a draft. Each ok or ready tree is copied to `<dest>/<id>/`. A review or error item is left out.

- Exit 0: every item is `ok` or `ready`. The snapshots stay under `<dest>/.hg/convert` and `<dest>/<id>/.hg/convert`. `hg contest convert --release --id <contest> --dest <dest>` removes the ones this contest created. A challenge workspace that already existed outside the destination is left in place.
- Exit 2 with `"scope": "contest"`: the window is not valid. No challenge was converted. `path` is the contest workspace.
- Exit 2 with `"scope": "challenges"`: at least one item is `review` and none is `error`.
- Exit 1: at least one item failed, or the contest destination could not be prepared.

A contest-scope exit 2 happens before `contest.yaml` exists. An agent on `hg-contest-convert` answers that window and resumes. Fill the draft and resume the contest command. One item can also resume with `hg challenge convert --resume --id <id> --dest ../picoctf-2024`. That reads the challenge draft, and it does not ingest the source again.

A challenges-scope exit 2 can happen after the destination already has `AGENTS.md`. The convert skill stops there. A person fills the contest draft and resumes so the remaining items are placed. Children already in the tree are ported from their own `AGENTS.md`.

Exit 0 writes `AGENTS.md` at the contest root and one `AGENTS.md` in each placed child. Open the destination and follow the contest file. The convert skill stays unloaded for the port.

The contest `AGENTS.md` is the coordinator. One worker owns one challenge directory. Start every worker in one batch. Each worker follows `<id>/AGENTS.md` and ports only that child: lint, and build plus run when that child is an instance. Workers do not edit `contest.yaml`, the contest README, the inventory, or the contest draft. The coordinator does not answer challenge findings and does not walk those directories. A `stop` finding is that challenge's result. The other workers keep going. A worker does not write a solver or a writeup unless the instruction for that child asks.

After every worker returns:

```sh
hg contest lint --path ../picoctf-2024
```

`hg contest convert --release --id picoctf-2024 --dest ../picoctf-2024` removes the snapshots this contest created after that lint passes and every accepted child is verified. Verification is `hg challenge verify` on a child whose solver and writeup are both real. Leave `spec.visibility: draft`.

`hg contest deploy` waits until someone asks to publish. Set `visibility: published` only then. Deploy checks image pins first and publishes only when `visibility` is `published`. The contest commands are [contest.md](contest.md).
