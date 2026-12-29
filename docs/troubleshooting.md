---
title: Troubleshooting
description: Common hg errors for scaffolding, lint, Docker/build/run, solver/verify, auth, publishing, and docs export.
order: 75
---

# Troubleshooting

This page lists common failures and how to fix them. When reporting a bug, include the exact command, full error output, and `hg doctor --json` when relevant.

## Setup and environment

### `docker: command not found` / doctor reports docker missing

Cause: Docker CLI is not installed or not on `PATH`.

Fix: install Docker Engine + Buildx, then rerun:

```sh
hg doctor
```

`hg doctor` reports `docker`/`docker-daemon`/`docker-buildx` as warnings when Docker is missing (static-only workflows can still work).

### `docker info` or buildx check fails

Symptoms: `hg doctor` fails `docker-daemon` or `docker-buildx`; `hg challenge build` fails.

Fix:

- start Docker daemon / Docker Desktop
- ensure Buildx is available (`docker buildx version`)
- confirm you can run `docker info`

### `git` missing / not a git repo

`hg doctor` warns if `git` is missing. Some features need git:

- `hg challenge lint --strict` uses `git ls-files` / `git show main:...` / `git diff` checks
- git-source conversion uses git
- `hg update` requires a clean git checkout

Fix: install git and run commands inside a git repo when required.

## Scaffold and base/catalog issues

### `destination is inside this repo` / `destination is not empty`

`hg challenge scaffold` and `hg contest scaffold` refuse unsafe destinations.

Fix: choose a new empty directory outside the `hg-toolkit` repo (for example `../my-challenge`), or remove files from the empty target dir.

### `cannot read digest of ...` during scaffold

Cause: scaffold resolves the base image manifest-list digest via `docker buildx imagetools inspect ...` before writing the tree. Registry/network/Docker auth issues can fail this.

Fix:

- ensure Docker works and you have network access to Docker Hub
- retry later
- if you need offline work, use an existing scaffolded tree or a local workflow that already has `fromDigest` pinned

### `category is required when the base is none`

`hg challenge scaffold --base none` creates a static challenge and needs `--category` (one of the 8 platform categories).

### `category is set by the base`

Do not pass `--category` with a real base template; the base defines the default category.

## Lint / manifest errors

### `challenge.yaml: ...` schema errors

Cause: field name/type/value violates `src/hg/schema/challenge-v1.json` (unknown keys are rejected because objects are `additionalProperties: false`).

Fix: compare with [Manifest reference](manifest.md). Common issues:

- wrong enum value (`runtime`, `state`, `spawn`, `protocol`, `format`)
- missing required fields (`metadata.version`, `spec.runtime`, `spec.scripts`, etc.)
- wrong type (`version` must be string, `value` integer)

### `scripts.test is missing` / `scripts.build is missing`

Cause: script path is unset (where required) or points to a missing file.

Fix:

- set `spec.scripts.test` / `spec.scripts.build` to a path inside the challenge root
- create the script file
- make it executable (`chmod +x private/solve.sh`) and add `#!/bin/sh` (or run `hg challenge lint --fix`)

### `challenge.yaml is not formatted; run hg challenge fmt`

Cause: `hg challenge fmt --check` (or your workflow) detected formatting drift.

Fix:

```sh
hg challenge fmt --path .
```

### Strict lint failures

`hg challenge lint --strict` / `hg challenge verify` additionally require:

- `private/writeup.md` exists and is not the scaffold stub
- `scripts.test` exists and is not the scaffold stub
- built members have `build.fromDigest` (image spawn) / compose built services have `spec.compose.fromDigest`
- no tracked `dist/` bytes and no tracked `spec.files` names in git
- `metadata.id` unchanged from `main` once set there
- if `metadata.state` is `visible`, no changed `services/`, `hosts/`, `compose.yaml`, or `spec.files` vs `main`

Fix by replacing stubs, pinning digests, and keeping handout outputs out of git.

### `flag literal in ...`

Cause: a file under `services/` or `hosts/` (excluding `private/`, `.git`, `.hg`, etc.) contains a `flag{...}`/`hg{...}`/`ctf{...}` literal.

Fix: remove hardcoded flags from source/Docker context. Use dynamic flags in manifest and let the base entrypoint write `FLAGS`.

### `... needs both image.registry and image.digest`

Cause: one of `image.registry` / `image.digest` was set without the other on a built member.

Fix: set both (usually via `hg images push`) or remove both.

### `spec.player.entry port '<port>' must set publish: true`

Cause: player entry references a port that is not published.

Fix: set `publish: true` on that port and make sure it is the intended public entry.

### `spec.platform is required`

Cause: Dockerfile final `FROM` resolves to a catalog base, but `spec.platform` is missing/empty.

Fix: add `spec.platform: [linux/amd64, linux/arm64]` (or a valid subset supported by the base).

## Build / Docker issues

### `docker build failed for ...`

Fix checklist:

- run `hg challenge build --path .` again and read the Docker error
- confirm the final `FROM` is an allowlisted catalog base
- confirm required build args are declared as `ARG` in Dockerfile when the base needs them (`range/debian`)
- ensure Docker daemon and Buildx are healthy

### `cannot fetch base image ...`

Cause: local image missing and pull/retag from Docker Hub failed.

Fix: check network/registry access, `docker login` if needed for private registries (catalog bases are public), or pre-pull with `hg bases pull <name>`.

### `... is not present locally` (sidecar/non-built image)

Cause: sidecar digest-pinned image (or compose non-built image) is not present in local Docker image store.

Fix: pull the image and ensure the exact `name@digest` reference is inspectable locally. For compose non-built services, `docker pull` the pinned reference from `compose.yaml`.

### `dist/<name> was not produced`

Cause: `scripts.build` exited 0 but did not create the declared `source: build` file.

Fix: make build script write `dist/<name>` (and run from challenge root or `cd` inside script; see [Testing](testing.md#build-hg-challenge-build)).

## Run / status / solve issues

### `health check timed out for ...`

Causes:

- service did not start
- wrong healthcheck port/path/type
- app listens on wrong interface/port
- dependency never became healthy
- HTTP/TCP probe path not reachable

Fix:

```sh
hg challenge logs --tail 200 --path .
hg challenge status --path .
docker ps --filter label=hg.challenge.id=<id>
```

Check `spec.<member>.health`, container logs, and that the process listens on the declared container port. For `scenario` hosts, ensure `/run/hg/ready` is created.

### `no running graph for this challenge; start one with hg challenge run`

Cause: `hg challenge solve`/`env` needs `.hg/run.json` from an active run.

Fix: run `hg challenge run --path .` first (or use `hg challenge verify` for a fresh one-shot check).

### `cannot read ... from ...; the graph is not running`

Cause: solver env recovery tried to `docker exec cat <flag path>` but container/file is unavailable.

Fix: ensure graph is running (`hg challenge status`), rerun `hg challenge run`, and confirm flag `path/service` in manifest.

### `solver did not print the flag` / `solver did not produce the flag`

Cause: solver exited 0 but stdout did not satisfy flag matching (`logic: any/all`, dynamic/static/regex rules).

Fix:

- print the actual flag (or regex-matching text) to **stdout**
- confirm flag IDs/content expectations
- for instance challenges, use `CHALLENGE_*` env vars; for static challenges read from `dist/`
- run with more logging to stderr, then inspect solver script

### `--flag must be <id>=<content>` / unknown dynamic flag

Cause: bad `--flag` override format or id not present as a dynamic flag.

Fix: use `--flag flag=flag{test}` with an actual dynamic flag id from manifest.

### `specify a member; available: ...` (`hg challenge exec`)

Cause: multiple containers exist and no member was specified.

Fix:

```sh
hg challenge exec --path . web -- sh
```

Note: pass member before command. `hg challenge exec --no-tty -- sh` is parsed as member `sh` with no command.

## Verify / publish / images

### `hg challenge verify` fails on stubs

Cause: strict lint rejects scaffold `private/writeup.md` and `private/solve.sh` stubs.

Fix: replace both with real content, then rerun `hg challenge verify`.

### `run hg images push before publishing, or pass --image ...`

Cause: `hg challenge push` could not resolve a registry image reference for an instance challenge.

Fix:

- run `hg challenge build` then `hg images push --namespace <hub-user>`
- or pass `--image registry.example/repo@sha256:...`
- for compose, ensure service image is digest-pinned or pass `--image`

### `refusing :local image tag ...`

Cause: a local-only `:local` tag was used where a registry-pullable reference is required.

Fix: push the image and use the pinned digest/registry reference.

### `a static challenge has no image to push`

Cause: static challenges do not produce/publish runtime images.

Fix: remove `--image` / do not use `hg images push` for static challenges; publish the challenge record/material instead.

### `category 'range' is not on the platform` (or `misc`)

Cause: manifest uses a local catalog category not accepted by platform.

Fix: change `metadata.category` to one of `web,reversing,pwn,forensic,crypto,osint,mobile,blockchain` and also update built `image.name` paths to match (lint enforces the image name/category).

### `the platform stores one flag` / regex/static flag push errors

Cause: platform flag model is stricter than local manifest possibilities.

Fix:

- keep only one flag in manifest when pushing to platform
- do not use `regex` for platform push
- use `static` only for non-instance challenges
- use `dynamic` for instance challenges

### handout upload errors

Common causes:

- challenge not pushed yet (`challenge is not on the platform; run hg challenge push first`)
- missing `dist/<file>` for `source: build`
- `source: staging` included when using upload command (staging is bucket-managed)
- handout too large (>10 GiB hard limit; >25 MiB uses multipart)
- filename contains invalid characters (`"`, CR, LF)

Fix: build handout, push challenge record first, or pass `--file` to a valid local file.

## Auth / API issues

### `HG_ACCESS_TOKEN` / wrong profile / wrong origin

`HG_ACCESS_TOKEN` overrides stored credentials and uses `HG_API_URL` (or default origin), ignoring stored profile URL.

Fix:

- unset `HG_ACCESS_TOKEN` if you want stored profile behavior
- set `HG_API_URL` to the intended API origin
- rerun `hg login` / `hg whoami`

### `api url must use https`

Only `http://localhost...` / `http://127.0.0.1...` are allowed as plain HTTP for local development.

### `admin API tokens start with hgt_`

Cause: token format invalid for `hg login --token`.

Fix: paste the full `hgt_...` token.

## Docs issues

### `no docs index found ... pass --source`

Cause: `hg docs` could not locate a docs directory containing `index.md`.

Fix:

- run inside the toolkit repo (with `docs/index.md`), or
- pass `--source /path/to/docs`, or
- install a package that bundles docs

### Broken links / anchors in `hg docs export --strict`

Cause: a Markdown link points to a missing page/file or a missing `#anchor`.

Fix:

- ensure target `.md` page exists in docs
- ensure heading anchor exists (GitHub-style slug)
- use `hg docs export -o site --strict` locally to see warnings

### `hg docs serve` port/address errors

Use a valid port (`0-65535`). If port is busy, pick another:

```sh
hg docs serve --port 8001
```

## Still stuck

Collect diagnostics:

```sh
hg doctor --json
hg version --json
hg challenge lint --path . --json
```

For runtime issues, also include `hg challenge status --json`, relevant `docker logs`, and the exact command you ran.
