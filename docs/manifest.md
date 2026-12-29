---
title: Manifest reference
description: Complete reference for challenge.yaml fields, flags, members, compose, ports, health, users, files, and lint rules.
order: 30
---

# Challenge manifest

Every challenge directory has a `challenge.yaml` manifest at its root. `hg` validates it against `src/hg/schema/challenge-v1.json` (JSON Schema Draft 2020-12) and then applies semantic checks in `src/hg/lint.py`.

Important rules to know up front:

- **Unknown keys are rejected.** The root object and every nested object in the schema set `additionalProperties: false`. A typo in a field name fails schema lint before semantic checks run.
- **Location:** commands find the challenge root only when `--path` (default: current directory) contains `challenge.yaml` directly, or is itself the path to `challenge.yaml`. `hg` never walks up parent directories. See [Where commands look for a challenge or contest](getting-started.md#where-commands-look-for-a-challenge-or-contest).
- **`spec.scripts` is required, but its keys are optional in plain lint.** Schema requires the `scripts` mapping (which may even be `{}`), and semantic lint checks `scripts.test` and `scripts.build` only when they are set (except `scripts.build`, which is required whenever any `spec.files` entry uses `source: build`). In practice every challenge sets `test`: `solve` needs it (unless `--script` is passed), and strict lint and `verify` require `scripts.test` plus a non-stub `private/writeup.md`.
- **Schema and semantic checks differ.** `hg challenge lint` runs both schema validation and semantic checks. Semantic rules below marked *(lint)* are enforced by `hg challenge lint` and by every command that calls `require_lint` (`build`, `run`, `solve`, `status`, `logs` fallback, `fmt`, `clean`, `verify`).

## Top-level shape

| Key | Required | Type | Values and rules |
| --- | --- | --- | --- |
| `apiVersion` | yes | string | Must be exactly `"hg.challenge/v1"`. |
| `kind` | yes | string | Must be exactly `"Challenge"`. |
| `metadata` | yes | object | Identity and platform metadata; see [metadata](#metadata). |
| `spec` | yes | object | Runtime, flags, scripts, and graph or files; see [spec](#spec). |

## metadata

All fields live under `metadata`. Only `source` is optional.

| Field | Required | Type and constraint | Meaning |
| --- | --- | --- | --- |
| `id` | yes | string, 3–64 chars, `^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$` | Canonical slug (for example `web-note-01`). Also used on the platform as the challenge slug. Strict lint forbids changing it from the id on git branch `main` once set there. |
| `title` | yes | non-empty string | Display title on the platform. |
| `category` | yes | slug `^[a-z][a-z0-9-]{0,63}$` | Category slug. Lint accepts any matching slug, but **pushing to the platform requires one of the eight platform categories**: `web`, `reversing`, `pwn`, `forensic`, `crypto`, `osint`, `mobile`, `blockchain` (`misc` and `range` are local-only catalog categories). |
| `description` | yes | non-empty string | Player-facing description (markdown text sent to the platform). |
| `difficulty` | yes | `"easy"`, `"medium"`, `"hard"`, or integer 1–10 | On push, labels map to `easy` → 3, `medium` → 6, `hard` → 9; integers pass through. |
| `author` | yes | non-empty string | Author handle. |
| `value` | yes | integer 0–10000 | Base points value. On contests, overrides the challenge's default points unless an entry sets `points`. |
| `state` | yes | `"hidden"` or `"visible"` | Visibility state in the manifest (note: this is not `"draft"` or `"published"` — platform publication status is controlled by `hg challenge push --publish`). `state: visible` triggers strict-lint protection against editing `services`, `hosts`, `compose.yaml`, or `spec.files` relative to `main`. |
| `version` | yes | non-empty string | Content version. `hg images push` and CI tag registry images with `<version>`; it must be a valid Docker tag for `hg images push`. |
| `source` | no | non-empty string | Optional provenance string (for example the upstream repository a challenge was converted from). |

## spec

| Field | Required | Type and values | Meaning |
| --- | --- | --- | --- |
| `runtime` | yes | `container`, `scenario`, `static` | Execution model. See [Runtimes at a glance](index.md#runtimes-at-a-glance). |
| `spawn` | for `container` | `image` or `compose` | `container` requires `spawn: image` or `spawn: compose`. `scenario` requires `spawn: image`. `static` must omit `spawn`. |
| `platform` | when built on a catalog base | array of unique items from `linux/amd64`, `linux/arm64` | Target platforms. Required *(lint)* whenever a Dockerfile's final `FROM` resolves to a catalog base, and must be a subset of that base's platforms. `build` builds for the host architecture regardless. |
| `placement` | no | `docker` or `kata` | Placement hint. `range/*` bases default to `kata`; scenario challenges run on Kata on the platform (locally `run` uses ordinary Docker containers). |
| `logic` | no (default `any`) | `any` or `all` | How solver stdout is matched against multiple flags: `any` requires at least one flag match; `all` requires every flag match. The solver must also exit 0 within the timeout. |
| `flags` | yes | array, at least 1 item | Flag definitions; see [Flags](#flags). |
| `scripts` | yes | object with optional `test` and `build` | Paths (relative to challenge root, non-empty strings) to scripts run via `sh`. Only `test` and `build` keys are allowed. `build` is required by lint when a `spec.files` entry has `source: build`; `test` is required by `--strict`, `verify`, and `solve` (without `--script`). |
| `files` | for `static` (min 1); optional otherwise | array of `file` objects | Handout / download files; see [Scripts and files](#scripts-and-files). |
| `hints` | no | array of `{content, cost}` | Hints synced to the platform on push. See [Hints and topics](#hints-and-topics). |
| `topics` | no | array of non-empty strings | Converted to `tags` on `hg challenge push`. |
| `services` | for `container` + `image` spawn | array of `member` objects | Containers of a `spawn: image` graph. Must be non-empty. Forbidden for `scenario` and `spawn: compose`. |
| `hosts` | for `scenario` | array of `member` objects | Hosts of a `scenario` graph (non-empty). Forbidden for `container`. |
| `networks` | for `image` spawn | array of `network` objects | Docker networks connecting members. Must cover every member. Forbidden for `spawn: compose`. |
| `player` | for `container` and `scenario` | `{entry, connection}` | Player entry point and connection template. Required by lint on `container` and `scenario`; omit it on `static` (schema permits it and lint ignores it there). |
| `compose` | for `spawn: compose` (optional subfields) | `{file, fromDigest, users}` | Compose configuration. Forbidden on `spawn: image` (`spawn image must not set spec.compose`). |

## Flags

`spec.flags` must have at least one entry, and every flag `id` must be unique *(lint)*. Each flag object allows only these keys: `id` (required, non-empty string), `type` (required), `path`, `owner`, `mode`, `service`, `content`, `format`.

`format` is optional on any flag and must be `"flag"`, `"hg"`, or `"ctf"` (`PREFIXES` in `src/hg/flags.py`, default wrapper is `flag`).

### Instance flags (container and scenario)

Instance runtimes (`container` and `scenario`) inject fresh dynamic flags into each instance; they never store a fixed flag in `challenge.yaml`.

- `type` must be `"dynamic"`.
- `content` **must be omitted** (lint rejects `must not set content`).
- `path` is required *(lint)* and must be absolute, with no `..` path component.
- `owner` is required *(lint)* and must match `^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+$` — `user:group` with letters, digits, `_`, `.`, or `-` and no spaces (for example `ctf:ctf` or `root:root`).
- `mode` is required *(lint)* and must be a four-digit octal string matching `0[0-7]{3}` (for example `"0400"` — quote it in YAML so it stays a string).
- `service` is required *(lint)* and must name a member in `services` or `hosts`.
- `format` (optional) selects the prefix `flag`, `hg`, or `ctf`.

At runtime `hg` generates a flag body of 32 random lowercase hex characters (`secrets.token_hex(16)`) wrapped as `<format>{<body>}` (`flag{...}` by default). On the platform, dynamic flags are pushed as a template `<format>{%random%}` so the platform generates the same shape per team/instance.

Example:

```yaml
flags:
  - id: flag
    type: dynamic
    format: flag
    service: web
    path: /app/flag.txt
    owner: ctf:ctf
    mode: "0400"
```

### Static flags (static runtime only)

Static challenges have no instance and use `static` or `regex` flags with `content`:

- `static`: `content` is required and must fullmatch `(?i)(?:flag|hg|ctf)\{[^}\n]+\}` — i.e. `flag{...}`, `hg{...}`, or `ctf{...}` (case-insensitive prefix, non-empty body with no `}` or newline inside). When `format` is also set on a `static` flag, `content` must start with `<format>{` case-insensitively (lint: `spec.flags[N].format does not match content`). On `regex` flags, `format` is not compared against `content` (it is only used for dynamic flag templates).
- `regex`: `content` is required and must compile as a Python regular expression (`re.compile`).

`static` and `regex` flags on a `container` or `scenario` challenge are lint errors (`a static flag is only valid on a static challenge`).

### Platform push limit on flags

Even though `challenge.yaml` allows multiple flags (combined by `logic`), **the HunterGround platform stores one flag per challenge** (`hg challenge push`):

- Pushing more than one flag fails with an error (`the platform stores one flag...`).
- `regex` flags cannot be pushed to the platform (`the platform does not accept regex flags`).
- `static` flags can only be pushed on challenges without an instance (`requires_instance` is false). `dynamic` flags are only for instance challenges and set `flag_template` to `<format>{%random%}`.

## Scripts and files

`spec.scripts` keys:

- `test`: path to the solver script (`private/solve.sh` by convention). When set, it must resolve inside the challenge root to an existing file (lint: `scripts.test is missing`). Lint emits non-fatal warnings when it is not executable (`scripts.test (private/solve.sh) is not executable; run chmod +x private/solve.sh`), contains CR or CRLF line endings (`has CRLF line endings`), or lacks a `#!` first line (`has no shebang`). Fix all three with `hg challenge lint --fix`. Strict lint and `verify` fail with `scripts.test is missing` when it is unset or missing.
- `build`: path to a build script (`private/build.sh` by convention). Required when any `spec.files` entry has `source: build` (`scripts.build is required when a file source is build`). Same path and hygiene warnings as `test`.

Both scripts are executed as `sh <absolute-path>`. For `scripts.test` (`solve`/`verify`), `cwd` is set to the challenge root. For `scripts.build` (`build`), `cwd` is inherited from wherever you ran `hg` — run `build` from the challenge root or `cd` inside `scripts.build` (see [Local testing](testing.md#build-hg-challenge-build)).

`spec.files` entries have keys:

| Key | Required | Constraint |
| --- | --- | --- |
| `name` | yes | Schema pattern `^[A-Za-z0-9._-]{1,128}$`; lint additionally requires a plain filename (not `.` or `..`, no `/` or `\`) and unique across `spec.files`. |
| `source` | yes | `build` or `staging`. |
| `sha256` | for `staging` | 64 lowercase hex characters (`^[0-9a-f]{64}$`). Required by lint when `source: staging`. |

Semantics of `source`:

- **`build`**: produced locally by `scripts.build` into `dist/<name>`. When any file uses `source: build`:
  - `scripts.build` must be set and exist *(lint)*.
  - `.gitignore` must contain a line that is exactly `dist/` (after stripping whitespace) — otherwise lint errors `dist/ must be gitignored when a file source is build`.
  - Plain `lint` emits warnings if `dist/<name>` is missing (`dist/<name> is missing; run hg challenge build`), empty (`dist/<name> is empty`), or if a non-hidden file in `dist/` is not listed in `spec.files`.
  - `build` (and therefore `verify` and static `solve`, which call `build_challenge`) fails if `dist/<name>` does not exist after `scripts.build` runs. Note `build_challenge` only runs `scripts.build` and `_produce_files` when `scripts.build` is set — with a `staging`-only `files` list and no `scripts.build`, `build` does nothing and succeeds.
  - `hg challenge push` and `hg challenge material` upload `source: build` files from `dist/`. See [Handouts and material uploads](publishing.md#handouts-and-material-uploads).
- **`staging`**: bytes already staged in the platform's player bucket, identified by `sha256`. Lint requires `sha256`. `hg challenge push` / `material` (without `--file`) **refuse** to upload them (`source: staging lives in the player bucket; this command only uploads source: build files from dist/`). Local `hg challenge build` ignores them (`_produce_files` only checks `source: build`). Note that `static` runtime only requires `spec.files` to be non-empty — you can declare a `staging` file without `scripts.build`.
- **Git tracking (applies to every `spec.files` entry, any `source`):** strict lint fails with `dist/ bytes are tracked in git` if `git ls-files -- dist` in the challenge root is non-empty, and with `player file <name> is tracked in git` if `git ls-files -- <name> dist/<name>` returns anything (so a handout source committed at the challenge root under its `name` also fails). `verify` runs strict lint first and therefore enforces this.

## Hints and topics

- `spec.hints` is an array of `{content, cost}` where `content` is a non-empty string and `cost` is an integer >= 0. Schema allows any number of entries, but **the platform accepts at most 4 hints** (`MAX_HINTS = 4`); pushing more than 4 fails on the platform.
- Hints are sent to the platform in list order (`position` 1, 2, ...) without `cost` (`{position: 1, content: "..."}` — cost is managed on the platform).
- **Only push `hints` when you intend to overwrite platform hints:** when `spec.hints` is absent, `hg challenge push` leaves existing platform hints untouched. When `spec.hints` **is present** (even as `hints: []`), `hg` deletes all existing hints on the platform and recreates them — which resets players' hint unlocks.
- `spec.topics` (list of non-empty strings) is sent as `tags` on push. Strictly non-empty strings are enforced by schema; on update, existing server tags are preserved if the body omits tags.

## Image spawn members

For `runtime: container, spawn: image` and for `runtime: scenario, spawn: image`:

- Members live in `spec.services` (`container`) or `spec.hosts` (`scenario`).
- `build.context` for a member named `<name>` **must be exactly** `services/<name>` (for `services`) or `hosts/<name>` (for `hosts`). Lint compares the literal string (`context_raw != expected`), so `./services/web` or a shared context fails. `private/` is forbidden in the context path.
- `build.dockerfile` defaults to `"Dockerfile"` and must stay inside that context directory (no absolute path, no `..`).
- Member names must be unique (`name` pattern `^[a-z][a-z0-9-]{0,63}$`).

### Member fields

Every `member` object has `additionalProperties: false` and allows only:

| Field | Required | Type / rules |
| --- | --- | --- |
| `name` | yes | Slug `^[a-z][a-z0-9-]{0,63}$`, unique within the member list. |
| `build` | for built members | `{context, dockerfile?, fromDigest?}` — see [Built members](#built-members). |
| `image` | for sidecars, or to pin a built member | `{name, registry?, digest?}` — see [Built members](#built-members) and [Sidecar members](#sidecar-members). |
| `ports` | no | Array of `{name, container, protocol, publish}` (all four required; `name` non-empty string unique per member, `container` int 1–65535, `protocol` `tcp` or `udp`, `publish` boolean). Port names are checked for duplicates. |
| `health` | effectively yes *(lint)* | `{type, port?, path?, status?, command?}` — `_check_health` runs on every member: `container` members fail `<name> health type must be tcp, http, or exec` without a valid health block; `scenario` hosts fail `host <name> health must be ready-file at /run/hg/ready` without one. See [Ports and health](#ports-and-health). |
| `resources` | yes *(lint)* | `{memoryMb, cpuMhz}` — both required integers; `memoryMb` 1–8192, `cpuMhz` 1–4000. Missing `resources` fails lint (`resources are required`). |
| `env` | no | Array of `{name, value}` (both strings; `value` may be empty). See [Environment variables](#environment-variables). |
| `shmMb` | no | Integer 1–4096; passed as `--shm-size <n>m` to `docker run`. |
| `users` | no | Array of user objects; see [Users](#users). |
| `dependsOn` | no | Array of member names that must be healthy before this member starts; see [dependsOn](#dependson-and-start-order). |
| `init` | no | Array of `{source, path}`; see [init files](#init-files). |

A member must have **either `build` or a digest-pinned `image`** — otherwise lint fails with `<name> needs a build or an image digest`.

### Built members

A member with `build:` is built by `hg challenge build`:

- `image.name` must equal the canonical challenge image name *(lint)*:
  - `challenges/<category>/<id>` when there is exactly one built member (including built compose services),
  - `challenges/<category>/<id>-<member>` when there is more than one built member.
  - Note the count is of **built** members: one built service plus one digest-pinned sidecar uses `challenges/<category>/<id>`, not the `-<member>` suffix.
- `image.registry` and `image.digest` may be added beside `build` to record the published image: either **both** are set or neither (`<member> needs both image.registry and image.digest`). When both are set, `registry` must match `^[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)+$` (a repository path containing at least one `/`, e.g. `ghcr.io/owner/repo/web` — note lowercase repository characters only, so uppercase registry hosts or tags are not allowed here) and `digest` must be `sha256:` plus 64 lowercase hex characters. `hg images push` and CI fill these in.
- `build.fromDigest` is optional in schema and plain lint, but **required by `--strict`** on every built member (`<member> build.fromDigest is required`). Must be `sha256:<64 hex>`. It records which digest of the base image the build was pinned against; `build` itself builds the tag referenced by the Dockerfile `FROM` / `ARG` default.
- Dockerfile requirements (`_check_dockerfile`, `_platform_subset`):
  - Must exist, have at least one `FROM`, and its final `FROM` must pass the catalog allowlist (`base/...`, `range/...`, or `bot/xss-puppet` image tags — see [Bases and builders](bases.md#dockerfiles-the-from-allowlist-and-build-args)).
  - Final stage must not contain `ENTRYPOINT` or `USER` instructions.
  - `spec.platform` must be set and a subset of the base's `platforms`.
- Flag literal scan: `lint` scans `services/` and `hosts/` recursively (skipping `.git`, `.hg`, `.hg-harness`, `.github`, `private/`, symlinks, and files larger than 1,000,000 bytes) for strings matching `flag{...}`, `hg{...}`, or `ctf{...}` (`ACCEPTED_RE`, case-insensitive wrapper). Any match is a lint error `flag literal in <path>` — never bake flags into handouts, source code, or Dockerfiles outside `private/`. (`private/` is not scanned by `_scan_tree`.)

### Sidecar members

A member without `build` and with `image.digest` is a **sidecar** — an auxiliary service (database, bot, chain node) that uses an already-published image rather than a locally built one:

- `image.name` must be non-empty and **must not start with `challenges/`** (`sidecar <name> image.name must not be a challenge image`).
- `image.digest` is required and must be `sha256:<64 hex>`.
- `image.registry` is optional on sidecars (schema pattern applies if set).
- `hg challenge build` does **not** build or pull sidecars. It checks `docker image inspect <image.name>@<image.digest>` and fails with `<ref> is not present locally` unless that exact digest reference already exists in your local Docker daemon. Pull and retag sidecars before `build`/`run` (for example `docker pull bot/xss-puppet:latest` — ensure `docker image inspect <name>@<digest>` resolves, which is true when `<name>` is the pulled repo and the local image's RepoDigest matches).
- Sidecars participate in `networks`, `ports`, `health`, `dependsOn`, and `flags` just like built members. A member with both `build` and `digest` is treated as **built** by lint (`if has_build: ... elif has_digest:`), not as a sidecar.

### Ports and health

`ports[]` entries:

- `name`: non-empty string; port names on one member must be unique. Choose `http` or `https` if you want `{url}` in `player.connection` (see below).
- `container`: container port number, 1–65535.
- `protocol`: `tcp` or `udp`. Local `run` appends `/udp` to the Docker `-p` binding for `udp`. **The platform rejects UDP player entry ports** on push (`player entry port is udp`).
- `publish`: `true` publishes the port to `127.0.0.1` on a random free host port locally; `false` keeps it internal to the member's Docker networks only. `player.entry` must point to a port with `publish: true` *(lint)*.

`health` object:

- Schema keys: `type` (`tcp`, `http`, `exec`, or `ready-file`), `port` (int 1–65535), `path` (string), `status` (int 100–599, default 200 locally), `command` (string). Only `type` is schema-required, but lint rules below apply.
- On `container` members:
  - `type` must be `tcp`, `http`, or `exec` (`ready-file` is rejected on container members).
  - `tcp` and `http` require `health.port` to equal one of the member's `ports[].container` values.
  - `http` requires `path` starting with `/`.
  - `exec` requires a non-empty `command`.
- On `scenario` hosts: `health` must be `type: ready-file` with `path: /run/hg/ready`. The host must create that file when it is ready to serve players.

How local `run` checks health (`wait_health`):

- For `dependsOn` dependencies and the player entry: probes are checked every 0.2 s until `--timeout` (default 60 s), then fail with `health check timed out for <container>`.
- `http` on a published entry port: raw HTTP/1.0 `GET <path>` to `127.0.0.1:<host-port>` from the host; succeeds when the status line code equals `health.status` (default 200).
- `tcp` on a published port: TCP connect to `127.0.0.1:<host-port>` from the host.
- `tcp` or `http` without a published host port (for example an unpublished `dependsOn` service): runs inside the container via `docker exec <container> sh -c "python -c ..."` — note this requires a `python` executable in that container's `PATH`.
- `ready-file`: `docker exec <container> test -f <path>`.
- `exec`: `docker exec <container> sh -c "<command>"` — exit code 0 means healthy.
- Only the player entry probe and `dependsOn` member probes are waited on by `spawn: image` local runs (other members without `dependsOn` references start in parallel).

### Environment variables

`env` is a list of `{name, value}`:

- `FLAGS` and `USERS` are reserved. Lint rejects setting either in member `env` (or in compose `environment`). `hg` injects them itself.
- URL host check: for any `value` starting with `http://` or `https://`, `http_host(value)` extracts the URL hostname; unless it is `localhost` or a dotted numeric IPv4-looking host, that hostname must be one of the member names (or compose service names) (`<member> env host '<host>' is not a member`). So `value: http://db:8080` passes when a member named `db` exists, and `value: http://db:8080` fails when `db` is not a member (put `db` and `web` on a shared network in `networks`). Values without an `http://` or `https://` scheme (such as `db:5432` or a bare hostname) are not checked by this rule.
- At `run`, each `env` entry becomes `-e NAME=value` on `docker run` (excluding `FLAGS`/`USERS`).

### Users

`users` declares accounts the base image's entrypoint should create from the `USERS` JSON environment variable. Schema for each user object:

| Key | Constraint |
| --- | --- |
| `name` | Required; string matching `^[^:\s/]+$` (no colon, whitespace, or slash). Unique within the member's `users` list *(lint)*. |
| `uid` | Integer 0–4294967295. On `scenario` runtimes, cannot be one of the reserved host-image uids `{33, 101, 102, 103, 104, 65533}` or `105..149` *(lint)*. |
| `gid` | Integer 0–4294967295. Requires `group` to also be set *(lint)*. |
| `group` | String `^[^:\s/]+$`. |
| `groups` | Array of unique `^[^:\s/]+$` strings (supplementary groups). |
| `home` | String starting with `/`. |
| `shell` | String starting with `/` (for example `"/bin/sh"`). |
| `gecos` | String (account comment). |
| `locked` | Boolean. |
| `passwordFrom` | Literal string `"generated"`. **Cannot be combined with `password`** (schema `"not": {"required": ["passwordFrom", "password"]}`). |
| `password` | Non-empty string with no newline, carriage return, or NUL. Cannot be combined with `passwordFrom`. |

Lint checks duplicate `name` within each member (also applies to `spec.compose.users`), `gid` requiring `group`, and reserved scenario `uid` values.

Behavior at local `run` and in solver environment:

- `passwordFrom: generated` generates a random password (`token_hex(8)`, 16 hex characters) and includes `"password"` in the `USERS` entry.
- A static `password` is passed through verbatim in `USERS`.
- With neither `passwordFrom` nor `password`, `password` is omitted from `USERS` so the base runtime creates the account with a locked password.
- Generated and static passwords are both recorded in `.hg/run.json` and exported to solvers as `CHALLENGE_USER_<MEMBER>_<NAME>` (see [Solver environment](testing.md#solver-environment)).

### init files

`init` is an array of `{source, path}`:

- `source` must be a file that exists **relative to the challenge root** (`(root / source).is_file()` — lint: `<member> init source '<source>' is missing`). Paths outside the root via `..` are not schema-blocked if the resolved path is an existing file, but keep sources inside the tree and out of `private/` so platform builds can use them.
- `path` must match `^/[^\s]+$` in schema (an absolute path with no whitespace) and start with `/` in lint.

`init` describes files the **platform runtime** places into the member at deployment time. Note that local `hg challenge run` (`_plan_image`) does **not** mount `init` files into containers — only `env`, `FLAGS`, `USERS`, `ports`, `shmMb`, `resources`, and networks are wired locally. Keep local solver tests independent of `init`-only files (or copy test fixtures into the image in `Dockerfile`).

### dependsOn and start order

`dependsOn` lists member names that must become healthy before this member starts:

- Lint rejects depending on yourself (`<name> dependsOn itself`), depending on a non-member (`dependsOn '<dep>' is not a member`), and dependency cycles (`dependsOn cycle at <name>`).
- `topological_members` orders members so dependencies are created before dependents (preserving manifest order otherwise).
- For `spawn: image`, `run` inserts a health-probe wait for each `dependsOn` target before the dependent's `docker run` step. If a dependency fails its health check within `--timeout`, `run` aborts with `health check timed out for hg-<id>-<dep>`.

### Networks

`networks` is an array of `{name, members, internal?}`:

- `name`: slug `^[a-z][a-z0-9-]{0,63}$`.
- `members`: array of strings, each naming an existing member in `services` or `hosts` (`network member '<m>' is not a service or host`).
- Required and non-empty for `spawn: image` (`image spawn requires networks`), and **every member must appear in at least one network's `members` list** (`networks must list every member (missing [...])`).
- Forbidden on `spawn: compose`.
- `internal` (boolean, optional): locally, `run` deliberately creates ordinary Docker bridges named `hg-<id>-<network.name>` (with label `hg.challenge.id=<id>`) even when `internal: true`, because Docker's `--internal` bridge driver disables port DNAT and breaks published ports. The first matching network is attached at `docker run --network ... --network-alias <member>`; any additional networks for that member are attached with `docker network connect --alias <member>` after the container starts.

Example:

```yaml
networks:
  - name: front
    members: [web]
  - name: back
    members: [web, db]
```

Here `web` sits on both `front` and `back`, and `db` sits only on `back`. Make sure every member you expect to reach over the network shares a network — being on two disconnected networks prevents communication.

### Player entry

`spec.player` is required for `container` and `scenario` runtimes (`spec.player is required`):

- `entry`: string `<member>.<port>`. The member part must exist in `services`/`hosts` and the port part must be a port `name` on that member. That port must set `publish: true` (`must set publish: true`).
- `connection`: non-empty template string. Allowed placeholders: `{url}`, `{host}`, `{port}`, `{user}`. Any other `{token}` is an unknown-token lint error.
  - `{url}` is replaced by `http://127.0.0.1:<host-port>` locally (also `http://...` on platform when protocol resolves to `http` — see [Publishing](publishing.md#player-entry-and-protocol)). Lint requires the entry port's `name` to be `http` or `https` when `connection` contains `{url}`.
  - `{host}` → host (`127.0.0.1` locally), `{port}` → published host port.
  - `{user}` → **left as literal text locally**: `render_connection` in `src/hg/run.py` only replaces `{url}`, `{host}`, and `{port}`. `{user}` is allowed by lint for platform-side substitution, but `hg challenge run` and local solver `CHALLENGE_CONNECTION` will contain a literal `{user}` if you use it. When the username is fixed, write it explicitly in `connection`, for example `ssh -p {port} ctf@{host}`.

Examples of valid `player` blocks:

```yaml
player:
  entry: web.http
  connection: "{url}"
```

```yaml
player:
  entry: app.tcp
  connection: "nc {host} {port}"
```

## Scenario members

`runtime: scenario` is for Kata-isolated range VMs/hosts (for example `range/debian`):

- `spawn` must be `image`.
- `hosts` must be non-empty and `services` must be omitted.
- Member `build.context` must be `hosts/<name>` (never `services/...`).
- `health` must be `{type: ready-file, path: /run/hg/ready}` on every host.
- `placement: kata` is set by scaffold for `range/*` bases.
- Reserved `uid` rules apply to `users` (see [Users](#users)).
- Flag rules are the same as `container` (`dynamic` flags only, absolute `path`, `owner`, `mode`, `service` naming a host).
- Locally `hg challenge run` runs scenario hosts as regular Docker containers (no Kata hypervisor locally); `scenario` requires Docker locally just like `container`.

## Compose spawn

`runtime: container, spawn: compose` runs a Docker Compose file instead of `spec.services`:

- Forbidden on `spec` for `spawn: compose`: `services`, `hosts`, `networks` (`spawn compose must not set services, hosts, or networks`). Also do not put a root `compose.yaml` in an `image`-spawn challenge — `image` spawn forbids any `compose.yaml` at the challenge root.
- `spec.compose` fields (all optional in schema):
  - `file`: path to the compose file relative to challenge root (default `"compose.yaml"`). Must stay inside the challenge root, must not be under `private/`, and must exist.
  - `fromDigest`: map of **built** compose service name → `sha256:<64 hex>`. Keys must be built services (`spec.compose.fromDigest['<name>'] is not a built compose service`). Strict lint requires an entry for every built compose service.
  - `users`: map of **compose service name** → list of `user` objects (same schema and `gid`/`group`/duplicate-name lint rules as member `users`; unknown service keys fail `spec.compose.users['<name>'] is not a compose service`).

Compose file parsing and lint rules (`parse_services` in `src/hg/compose.py` and `_lint_compose`):

- Top-level `services` mapping must be non-empty. Each service name must match `^[a-z][a-z0-9-]{0,63}$` (member slug pattern).
- **Forbidden service keys** (when set to anything other than `false`, `null`, `[]`, or `""`): `privileged`, `network_mode`, `pid`, `ipc`, `cap_add`, `devices`, `security_opt`, `sysctls`, `user`.
- **Forbidden volumes**: no host path binds (source starting with `/`, `.`, or `~`, or long-syntax `type: bind`) and no mounting `docker.sock`.
- `build` may be a string (context path) or mapping (`context`, `dockerfile`, default dockerfile `"Dockerfile"`):
  - Built service build context must resolve inside the challenge root and must not contain `private/` (unlike `services/<name>`, compose build contexts are not forced to a fixed subpath, only inside root and not `private/`).
  - `dockerfile` must stay inside the build context.
  - Built Dockerfiles obey the same `FROM` allowlist, `ENTRYPOINT`/`USER` ban, and `spec.platform` subset rules.
  - Built services **must** declare `image: challenges/<category>/<id>` (one built service) or `challenges/<category>/<id>-<service>` (multiple built services). Any other `image` value is a lint error.
- Non-built services must set `image: name@sha256:<64 hex>` (digest-pinned reference in `compose.yaml` itself — lint checks `service.image` string matches `^.+@sha256:[0-9a-f]{64}$`).
- `environment` (mapping or `KEY=VALUE` list): must not set `FLAGS` or `USERS`, and `http(s)://<host>` values must name compose services (same URL-host rule as `env`).
- `ports`: every entry must have a numeric container port (string `"8080"`, `"8080:8080"`, `"8080/tcp"`, int `8080`, or long-syntax `{target: 8080}`). The parser extracts container ports for `ports` publishing and player entry checks.
- Labels (mapping or `key=value` list): any label starting with `hg.port.` declares a named port mapping `hg.port.<port_name>: "<container_port>"` (value must be digits). These labels are how compose challenges name ports:
  - `spec.player` is required. `player.entry` `<service>.<port>` must name a compose service with label `hg.port.<port>` (`compose service <service> needs label hg.port.<port> set to a container port`), and that container port must also appear in the service's `ports:` list (`port '<port>' is not published on <service>`).
  - `connection` tokens follow the same rules as `image` spawn (`{url}` requires port name `http` or `https`).
- `spec.flags` for compose: `names` are the compose service names, and each flag's `service` must name a compose service (`_check_flags(spec, names, "container", errors)`). Flags are injected via `FLAGS` on the target compose service. `spec.compose.users` are injected via `USERS` per service.

How local `build` and `run` handle compose:

- `build` builds each built service with `docker buildx` to `<service.image>:local` and verifies non-built services have `service.image` (the digest-pinned string) present locally via `docker image inspect`.
- `run` invokes `docker compose -f <compose-file> -f <temp-override.yml> -p hg-<challenge-id> up -d` (after a best-effort `down --remove-orphans`). The generated temporary override sets `container_name: hg-<id>-<service>`, `image: <service.image>:local` for built services, injects `FLAGS`/`USERS` into `environment`, and rewrites `ports` bindings to `127.0.0.1:<random>:<container_port>` for every `ports:` entry.
- Compose local `run` health check probes only the entry port (HTTP `/` expecting 200 when the entry port name is `http` or `https`, otherwise TCP connect). It does not read member `health:` blocks because `spawn: compose` has no `spec.services` health objects — compose's own `healthcheck` and `depends_on` in `compose.yaml` are used by `docker compose` itself. `stop` and `clean` run `docker compose ... down --remove-orphans`, and `clean` also removes built `<service.image>:local` tags.

## Static manifests

A minimal static manifest:

```yaml
apiVersion: hg.challenge/v1
kind: Challenge
metadata:
  id: crypto-xor-01
  title: Xor Starter
  category: crypto
  description: Recover the flag from the ciphertext.
  difficulty: easy
  author: alice
  value: 100
  state: hidden
  version: "1"
spec:
  runtime: static
  flags:
    - id: flag
      type: static
      format: flag
      content: "flag{example_static_flag}"
  scripts:
    test: private/solve.sh
    build: private/build.sh
  files:
    - name: handout.zip
      source: build
```

Rules specific to `static`:

- Must not set `spawn`, `services`, `hosts`, or `compose` (`static runtime must not set spawn, services, hosts, or compose`).
- Must set non-empty `spec.files` (`static runtime requires spec.files`).
- `flags` entries must be `static` or `regex` with `content`.
- Omit `player` — it is not required (or checked) on `static`.
- Docker is never used by `build` (it runs `scripts.build` and checks `dist/`) or `solve`/`verify` for static challenges. See [Static local loop](testing.md#static-local-loop).

## Image naming

`challenge_image_name(category, challenge_id, member, multiple=...)` in `src/hg/catalog.py` computes the canonical logical `image.name`:

| Built members in graph | `image.name` for each built member |
| --- | --- |
| 1 | `challenges/<metadata.category>/<metadata.id>` |
| 2 or more | `challenges/<metadata.category>/<metadata.id>-<member.name>` |

Sidecars do not affect the count, and sidecar `image.name` must not start with `challenges/`. Locally, built images are tagged `<image.name>:local` (so `image.name` itself must never contain `:local` or any tag). In registries, `/` in `<logical>` is flattened to `-` by `hg images push` and CI — see [Publishing](publishing.md).

## Lint summary

`hg challenge lint` returns schema errors immediately when JSON Schema validation fails (semantic checks do not run on schema-invalid documents). Otherwise it runs semantic checks and collects all errors rather than stopping at the first one, alongside non-fatal warnings.

| Result | Exit code | `--json` fields |
| --- | --- | --- |
| No errors (warnings allowed unless strict promotion — strict adds errors, warnings stay warnings) | `0` | `{"ok": true, "errors": [], "warnings": [...], "fixed": [...]}` |
| Any error | `1` | `{"ok": false, "errors": [...], "warnings": [...], "fixed": [...]}` |

See [Local testing](testing.md#lint-and-fmt) for every warning, `--fix` behavior, and the complete `--strict` checklist, and [Contests](contests.md) for `contest.yaml`.
