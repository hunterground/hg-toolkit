---
name: hg-convert
description: Convert one existing CTF challenge into a HunterGround tree with hg challenge convert. Use when the user asks to convert, port, or import a single challenge from a local directory, git URL, or archive.
---

# Convert one challenge

This skill is part of the harness. Drive `hg challenge convert` from a shell. The program proposes the base image and the platform slug. It writes the challenge tree only from an accepted plan. Do not edit `challenge.yaml` or a Dockerfile.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

The walkthrough is `docs/examples/convert.md`.

## Convert

```sh
hg challenge convert <source> --id <slug> --contest <contest> --author "<name>" --dest <path>
```

`<source>` is a local directory, a git URL, or a tar or zip archive. `--id` is the run name and, when `--contest` is omitted, the platform slug. With `--contest`, the platform slug is `<contest>-<id>` after both are normalized. Example: `--id web-login --contest picoctf-2024` proposes `picoctf-2024-web-login`.

`--dest` is an existing contest directory, outside the source. It must already contain `contest.yaml`, and `metadata.id` must match `--contest`. The challenge is written at `<dest>/<id>/`. Create that contest with `hg contest scaffold` or `hg contest convert`.

The workspace is `~/.local/state/hg/convert/<id>/` unless `HG_STATE_HOME` or `XDG_STATE_HOME` is set. `--beside` places a new workspace next to a local source, at `<parent>/.hg/convert/<id>/`. The workspace holds the snapshot and the plan. It is not the challenge to author. The slug library stays `<state>/slugs.json` either way.

The command prints one JSON object on stdout.

- Exit `0`: static validation passed. With `--dest`, report the slug and `<dest>/<id>/`. Without `--dest`, the tree is only the workspace at `<state>/<id>/tree/`. Continue with the hg-challenge skill.
- Exit `2`: stop. The findings are the only legal choices. Reason from those findings, write a decision file, and resume. Do not edit the tree yourself.
- Exit `1`: stop. Do not retry with a weaker decision.

## Exit 2

Write a decision file that resolves the findings, then resume. This does not copy the source again:

```sh
hg challenge convert --id <slug> --decision <file> --dest <path>
```

`--dest` must already contain `contest.yaml`. Pass `--contest` when that id was not stored on the first run.

Allowed decision keys are `author`, `base`, `candidate`, `category`, `description`, `entry`, `flag`, `install`, `packages`, `platform`, `player`, `sidecars`, `slug`, `solver`, and `title`. Keys left out of the file stay as the program proposed them. Never set `user`, `entrypoint`, or `from`. A base that is not in the catalog is rejected. Do not accept a flag that is still inside application source. `FROM php` older than 8 on a built member is a hard stop. A decision cannot override it.

On `multiple-bases`, `choices` is the legal names and `descriptions` maps each name to its catalog sentence. Set `base` to one of `choices`. On `no-base`, run `hg bases search` with the stack from the snapshot. `hg bases describe` prints the whole catalog.

`entry` names the file the base loads. One built member is `{"file": "chall.py", "to": "/app/app.py"}`. Several built members key that object by service name. `to` is `/app/app.py` for Flask and FastAPI, `/app/html/...` for PHP and nginx, and `/app/pwn` for one ELF on `base/pwn-socat`. The listen port stays the catalog port. An app that hardcodes another port is an edit of the copied app file, not a new `EXPOSE`.

`install` is a list of `{kind, file}` or `{kind, packages}`. Kinds are `pip`, `npm`, `composer`, and `apt`. A graph keys that list by service name. `apk` is never kept.

`flag` is `{path, type, service}`. `type` is `dynamic` for a container and `static` or `regex` for a handout.

`player` is the service that owns the published port. It is required only when more than one service publishes a port.

`sidecars` supplies `name@sha256:<64 hex>` for an `unpinned-sidecar` finding. Do not turn that sidecar into a build on an image outside the catalog, and do not leave a host mount in the tree.

`solver` is `upstream` when the snapshot contains a solver, or `stub` for local lint only.

Slug findings:

- `slug-taken`: replace `slug` with one of the listed `choices`.
- `slug-truncated`: accept the cut slug, or set another `slug` that still matches the platform id rule and is at most 64 characters.
- `platform-unknown`: the platform was not checked. Set `"platform": "unchecked"` only after that fact is reviewed. Do not treat the proposed slug as free.

Reason about a challenge only after exit `2`. Only the fields copied into the decision file are applied. A rejected file does not write a tree.

## Automatic conversion

`--auto` fills the safe findings before asking for a decision. A decision file still wins on any key it sets.

- `drops-privilege` does not block. The written Dockerfile drops `USER` and `ENTRYPOINT`.
- `missing-solver` sets `solver` to `stub`. Exit 0 then includes `"solver": "stub"`. The next step is a real `private/solve.sh`. `verify` refuses the stub.
- `slug-truncated` keeps the proposed slug.

These still stop, with no tree written: `slug-taken`, `multiple-bases`, `platform-unknown`, `no-candidate`, `multiple-candidates`, `no-base`, `unsupported-runtime`, `flag-in-source`, `flag-format`, `unpinned-sidecar`, `host-mount`, `alpine-packages`, and `player`. Resolve those in a decision file when a legal choice exists. A flag left in source has no accepting choice. A flag whose exact bytes are part of recovery and are not `flag{}`, `hg{}`, or `ctf{}` has no accepting choice. An opaque Alpine command has no accepting choice.

```sh
hg challenge convert <source> --id <slug> --contest <contest> --author "<name>" --auto
```

## Alpine packages

`alpine-packages` means the last stage installs packages with `apk`. The catalog base is Debian, so those commands cannot stay. Stop. Do not edit `challenge.yaml` or a Dockerfile, and do not let `--auto` choose the names.

Read the finding's `alpine`, `provided`, `runs`, `base`, and `opaque`. Then read `plan.json` (`dockerfile`, `base`) and the snapshot files those commands install from (`requirements.txt`, `package.json`, `Gemfile`, `go.mod`, `composer.json`, and similar). Use those only to see why each Alpine package is there.

Decide one Debian name, or an omission, for each name in `alpine`. Omit every name in `provided`. Usual mismatches: `py3-*` to `python3-*`, `build-base` to `build-essential`, `openssl-dev` to `libssl-dev`. Omit `musl-dev` on a glibc base unless a later compile still needs `libc6-dev`. Drop Alpine versions. Keep a package the following commands need, such as a compiler before `pip install` or a library the app imports.

Write the names into the decision file with the other findings, then resume:

```json
{"packages": ["build-essential", "libssl-dev"]}
```

`"packages": []` is legal when the base already has everything required.

`apk add --no-cache gcc musl-dev libffi-dev openssl-dev py3-pip` followed by `pip install -r requirements.txt` on `base/web-flask` becomes `"packages": ["build-essential", "libffi-dev", "libssl-dev", "python3-pip"]`.

When `opaque` is true, do not invent `packages`. There is no accepting choice until the source command can be split.

## What the source becomes

Inventory classifies the snapshot before a base is chosen:

- `container` — one Dockerfile, or a compose file with one built service. A flag bind, published port, and env are read from that compose file.
- `graph` — more than one service, or an `image:` service with mounted files. Each `build:` service is ported onto a catalog base. Each `image:` service stays a sidecar (`image.name` plus `image.digest`, no Dockerfile). A SQL dump or other challenge file mounted onto a sidecar is copied to `services/<member>/init/` and recorded as `init`. The output is `spawn: image` with `networks`, `dependsOn`, and env. There is no `compose.yaml`.
- `static` — no Dockerfile and no compose, and the directory has handout files. A flag literal is rewritten to `flag{}`, `hg{}`, or `ctf{}`. An accepted prefix stays, lowercased. Any other prefix becomes `flag{}`. The exact bytes stay when that same literal is in application source.

A bind of source files onto a built service becomes a `COPY`. A bind of the flag becomes the flag slot. A host path outside the challenge directory is `host-mount` and still blocks.

## Scaffold

The written Dockerfile is the catalog base, then one `apt-get install` when `packages` is non-empty, then `COPY` of dependency files, then the `install` `RUN` lines, then `COPY` of the app. `build.fromDigest` pins that base. Upstream `RUN`, `USER`, `CMD`, and account commands are left out so the base entrypoint can apply `FLAGS`. A Flask or FastAPI entry file (`app.py`, `chall.py`, `server.py`, or `main.py`) is copied to `/app/app.py`. One ELF on `base/pwn-socat` is copied to `/app/pwn`. The rest of the context is copied beside it. Flag files are not copied.

One built member keeps `image.name` as `challenges/<category>/<id>`. Several built members use `challenges/<category>/<id>-<member>`. Sidecars do not count toward that suffix.

`init` is recorded for a later runner. `hg challenge run` starts every member in `dependsOn` order. It does not mount `init` files. Do not expect it to.

## After exit 0

Continue with the hg-challenge skill from the tree path in the JSON: `lint`, then `build`, then `run`. `run` starts every member. A health-check failure is `boot-failed`. Revise `install` and `entry` for the failing service, and edit only the copied app file the plan names, then resume:

```sh
hg challenge convert --id <slug> --decision <file> --dest <path>
```

Still do not set `user`, `entrypoint`, or `from`.

Write `private/solve.sh` only after `run` is up, then run `hg challenge solve`. A stub solver still fails `hg challenge verify`. Publishing stays `hg challenge push`. The platform spawn of every member is later orchestrator work. This command does not write a second manifest for it.
