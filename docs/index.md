---
title: Overview
description: What the HunterGround Toolkit (hg) does, supported runtimes, a quick-start loop, and a map of this documentation.
order: 0
---

# HunterGround Toolkit

HunterGround Toolkit (`hg`) is the command-line tool for authoring challenges and contests on [HunterGround](https://hunterground.io). It scaffolds a challenge or contest tree, validates `challenge.yaml` and `contest.yaml` against their schemas and semantic rules, builds and runs instances locally with Docker, checks solvers and writeups, converts existing CTF material into HunterGround trees, and registers records and handouts on the platform.

`hg` stands for **HunterGround Toolkit** (not Mercurial). It requires Python 3.11 or newer. Docker with Buildx is needed for container and scenario builds and local runs, and `git` is used by strict lint checks, git-based conversions, and `hg update`.

## What `hg` covers

- **Catalog of base and builder images**: curated runtime bases (`base/web-flask`, `base/pwn-socat`, `range/debian`, and more) and compile-stage builders (`builder/go`, `builder/rust`, `builder/cpp`, and more), published on Docker Hub under the `hunterground` organization. See [Bases and builders](bases.md).
- **Authoring manifests**: `challenge.yaml` (`apiVersion: hg.challenge/v1`) and `contest.yaml` (`apiVersion: hg.contest/v1`), with JSON schemas plus semantic lint rules for Dockerfiles, flags, ports, networks, users, and handouts. See [Manifest reference](manifest.md) and [Contests](contests.md).
- **Local development loop**: `lint`, `fmt`, `build`, `run`, `status`, `logs`, `exec`, `env`, `solve`, `verify`, `stop`, and `clean`. See [Local testing](testing.md).
- **Verification gate**: `hg challenge verify` runs strict lint, builds, starts a fresh instance, runs your solver, checks that its stdout proves the flag, and tears everything down. CI intentionally does not run `verify`.
- **Publishing**: GitHub Actions workflows that build and push images to GHCR and commit digest pins back to the repository, manual Docker Hub publishing with `hg images push`, and platform registration with `hg challenge push`, `hg challenge material`, and `hg contest deploy`. See [Publishing](publishing.md).
- **Conversion**: `hg challenge convert` and `hg contest convert` turn existing challenge directories, git repositories, or archives into HunterGround trees through a reviewable JSON decision workflow. See [Conversion](convert.md) and the [conversion walkthrough](examples/convert.md).
- **Agent skills**: five skills (`hg-challenge`, `hg-solve`, `hg-contest`, `hg-convert`, `hg-contest-convert`) that define responsibilities and completion criteria for AI agents while keeping `hg` as the deterministic execution layer. See [Agent skills](skills.md).
- **Exportable documentation**: `hg docs` lists, prints, serves, and exports these docs as either a multi-page static HTML site or a single self-contained HTML file. See [Toolkit and docs](toolkit.md) and the [CLI reference](cli.md).

## Runtimes at a glance

| Runtime | `spec.spawn` | Where members live | Flags | Docker needed locally |
| --- | --- | --- | --- | --- |
| `container` | `image` | `spec.services` | `dynamic` only | Yes |
| `container` | `compose` | `compose.yaml` (plus `spec.compose`) | `dynamic` only | Yes |
| `scenario` | `image` (required) | `spec.hosts` | `dynamic` only | Yes |
| `static` | omitted | none; players download `spec.files` | `static` or `regex` with `content` | No |

- **Instance-based challenges** (`container` and `scenario`) inject generated flags at runtime and pass them into containers as a `FLAGS` JSON payload. Published ports bind to `127.0.0.1` locally. `scenario` members run on Kata (`placement: kata` from range bases) and must pass a `ready-file` health check at `/run/hg/ready`.
- **Static challenges** (`static`) have no runtime graph. `hg challenge build` runs `scripts.build` to produce files in `dist/`; players download those files. `hg challenge solve` and `hg challenge verify` both build the handout and run the solver locally without `CHALLENGE_HOST`/`CHALLENGE_PORT` variables.

## Quick start

From a checkout of `hg-toolkit` (or after installing the wheel):

```sh
pip install -e .
hg doctor
hg bases pull web-flask

hg challenge scaffold --base web-flask --id web-hello-01 --title "Hello" \
  --category web --dest ../web-hello-01
cd ../web-hello-01
```

Scaffold writes a starting `challenge.yaml`, a Dockerfile on the chosen base, stub `private/solve.sh` and `private/writeup.md`, and `.github/workflows/build.yaml`. Strict lint and `verify` reject the stubs until you replace them with a real exploit and a real writeup.

For a container challenge, the iteration loop is:

```sh
hg challenge lint                 # schema + semantic checks (warnings are advisory)
hg challenge build                # scripts.build, then docker buildx to <name>:local
hg challenge run                  # starts graph on 127.0.0.1, prints connection and flags
hg challenge solve                # runs spec.scripts.test against the running instance
hg challenge logs --tail 100      # inspect service logs when something fails
hg challenge stop                 # stops containers, keeps the :local image
hg challenge verify               # strict lint + build + run + solve + cleanup
```

For a static challenge, scaffold with `--base none` (the default) and `--category`, edit `private/build.sh` and the manifest flag, then run `hg challenge lint`, `hg challenge build`, `hg challenge solve`, and `hg challenge verify`. No Docker is required.

End-to-end walkthroughs:

- [Author a challenge](examples/challenge.md): web challenge on `base/web-flask`, from scaffold to publish.
- [Author a static challenge](examples/static-challenge.md): downloadable handout with a fixed flag.
- [Author a contest](examples/contest.md): multi-challenge `contest.yaml` tree and `hg contest deploy`.
- [Convert a challenge](examples/convert.md): converting one challenge or a whole repository.

## Documentation map

| Page | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Installation, `hg doctor`, login and tokens, config files and environment variables, `hg update`, `hg version` |
| [Bases and builders](bases.md) | `hg bases` and `hg builders` commands, base/builder tables, `FROM` allowlist, build args, platform categories |
| [Manifest reference](manifest.md) | Every `challenge.yaml` field, flags, ports and health, players, networks, users, compose, files, and lint rules |
| [Local testing](testing.md) | `lint`, `fmt`, `digest`, `build`, `run`, `status`, `logs`, `exec`, `env`, `solve`, `verify`, `stop`, `clean` |
| [Publishing](publishing.md) | CI workflows on GHCR, `hg images list`/`push`, `hg challenge push`, `hg challenge material`, handout size limits |
| [Contests](contests.md) | `contest.yaml` schema, contest types, discovery and ordering, all `hg contest` commands, deploy and update rules |
| [Conversion](convert.md) | `hg challenge convert` and `hg contest convert`, sources, exit codes, findings and dispositions, decision keys |
| [Agent skills](skills.md) | The five skills, when each hands off, and `scripts/install-skills.py` options |
| [Toolkit and docs](toolkit.md) | Shell completion, `hg docs list`/`show`/`export`/`serve`, frontmatter and Markdown rules, hosting exported HTML |
| [Troubleshooting](troubleshooting.md) | Common lint, Docker, solver, auth, pin, and upload errors with causes and fixes |
| [CLI reference](cli.md) | Every command and flag, generated directly from the `hg` argument parser |
