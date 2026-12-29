---
title: Local testing
description: Scaffolding, lint and fmt, building, running, inspecting, solving, and verifying challenges locally.
order: 40
---

# Local testing

The local loop turns a scaffolded directory into a challenge whose solver proves the intended flag. Most subcommands take `--path` (default: the current directory), which must contain `challenge.yaml` or be `challenge.yaml` itself. None of them search parent directories.

| Command | Aliases | Main flags | What it does |
| --- | --- | --- | --- |
| `hg challenge scaffold` | `new` | `--base`, `--id`, `--dest`, `--category`, `--title`, `--author`, `--no-ci` | Writes a new challenge directory from a catalog template or a static handout skeleton. |
| `hg challenge lint` | `check` | `--path`, `--strict`, `--fix`, `--json` | Schema validation plus semantic checks. |
| `hg challenge fmt` | `format` | `--path`, `--check` | Normalizes `challenge.yaml` whitespace/formatting without changing its YAML value. |
| `hg challenge digest` | | `--path` | Prints `sha256:<64 hex>` of canonical JSON of `challenge.yaml` (does **not** lint). |
| `hg challenge build` | | `--path` | Runs `scripts.build` (when set) and checks `dist/` outputs; builds `:local` images or checks sidecars. Never pushes. |
| `hg challenge run` | | `--path`, `--timeout`, `--flag id=content` (repeatable) | Starts the graph locally, injects canary flags and passwords, waits for health, writes `.hg/run.json`. |
| `hg challenge status` | | `--path`, `--json` | Inspects live containers/networks and compares them with `.hg/run.json`. |
| `hg challenge logs` | `log` | `--path`, `--container`, `--tail`, `-f`/`--follow` | Runs `docker logs` on challenge containers. |
| `hg challenge exec` | | `--path`, `--no-tty`, `member`, command | Runs a command (default `sh`) in a challenge container via `docker exec`. |
| `hg challenge env` | | `--path`, `--json` | Prints the `CHALLENGE_*` environment variables a solver receives for the running graph. |
| `hg challenge solve` | | `--path`, `--script`, `--host`, `--port`, `--timeout` | Runs the solver script against the running graph (or locally for static). |
| `hg challenge verify` | | `--path`, `--timeout`, `--solver-timeout`, `--keep`, `--flag`, `--repeat` | Strict lint, build, fresh run, solver check, and cleanup. |
| `hg challenge stop` | | `--path` | Stops/removes challenge containers and networks and deletes `.hg/run.json`; keeps images. |
| `hg challenge clean` | | `--path` | Runs `stop` and removes built `<name>:local` images (base and sidecar images kept). |

## Scaffold a challenge

`hg challenge scaffold` (`alias: new`) requires `--id` and `--dest`:

| Flag | Default | Rule |
| --- | --- | --- |
| `--base` | `none` | A catalog base with a scaffold template (for example `web-flask`, `web-nginx`, `pwn-socat`, `range/debian`) or `none` for a static handout challenge. `hg bases list` shows which bases have templates (`STATUS` column `scaffold`). |
| `--id` | required | Stored as `metadata.id`. Must match `^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$` and be 3–64 characters. |
| `--dest` | required | Directory to create. Must not exist (or must be an **empty** directory), must not be a file, and must not be inside a checkout of the `hg-toolkit` repository itself (`destination is inside this repo` — pass a sibling path such as `../web-hello-01`). |
| `--category` | unset | **Only for `--base none`**, where it is required and must be one of the eight platform categories (`web`, `reversing`, `pwn`, `forensic`, `crypto`, `osint`, `mobile`, `blockchain`). Passing `--category` together with a real `--base` fails with `category is set by the base` because the base already determines the category. |
| `--title` | value of `--id` | Initial `metadata.title`. |
| `--author` | `author` | Initial `metadata.author`. |
| `--no-ci` | off | Skips writing `.github/workflows/build.yaml`. Without this flag the workflow is written for static and instance bases alike. |

What scaffold writes and resolves:

- **Instance or scenario base:** before creating any files, scaffold resolves the catalog base's Docker Hub manifest-list digest by running `docker buildx imagetools inspect --format '{{.Manifest.Digest}}' <hub-ref>`. If that fails (for example offline or with a registry error), scaffold fails with `cannot read digest of <hub-ref>` and leaves **no partial directory** behind. It then writes:
  - `challenge.yaml` with `runtime` from the base (`container` or `scenario`), `spawn: image`, `platform` from the base, `metadata.difficulty: 3`, `value: 100`, `state: hidden`, `version: "1"`, `description: "Replace this description."`, a single `dynamic` flag with the base's default `service`, `path`, `owner`, `mode` (no `format`, so default `flag{}`), one network `default` (`internal: true`, all members — just the one scaffold member), and `player` (`entry: <member>.<entry_port>`, `connection` from the base).
  - One built member in `services/<member>` (or `hosts/<member>` for `scenario`) with `build.context` (`services/<member>` or `hosts/<member>`), `dockerfile: Dockerfile`, `build.fromDigest` set to the resolved digest, `image.name` `challenges/<category>/<id>`, base ports, resources, and health check. Scenario members also get `users: [{name: player, passwordFrom: generated}]`.
  - Template files copied into that context directory (`Dockerfile` and starter app files).
  - `scripts: {test: private/solve.sh}` — note instance scaffolds do **not** set `scripts.build` unless you add one.
- **Static (`--base none`):** writes `runtime: static`, `metadata.category` from `--category`, `difficulty: 3`, `value: 100`, one flag `{"id": "flag", "type": "static", "content": "flag{replace-me}"}`, `scripts: {test: private/solve.sh, build: private/build.sh}`, `files: [{name: handout.txt, source: build}]`, and a `private/build.sh` that writes a placeholder handout into `dist/handout.txt`. It never contacts Docker Hub.
- **Shared files in every scaffold:** `.gitignore` containing exactly `dist/` and `.hg/` lines, `private/writeup.md` (stub), `private/solve.sh` (executable `0755` stub that prints `solve.sh is a stub` to stderr and exits 1; a different stub text is used for static), and `.github/workflows/build.yaml` unless `--no-ci`. Scaffold does **not** run `git init` and does not write a challenge `README.md`.

Replace `metadata.description`, edit the application, write `private/writeup.md` and `private/solve.sh`, and set a real flag or dynamic flag slot before running `verify`.

## Lint and fmt

### Plain lint (`hg challenge lint` / `hg challenge check`)

1. Resolves `root` (`--path`) and loads `challenge.yaml` (must be valid YAML and a mapping).
2. Validates against `src/hg/schema/challenge-v1.json`. **If schema errors exist, lint stops there** and returns only the schema errors (no semantic errors or warnings).
3. Otherwise runs semantic checks and collects all errors plus non-fatal warnings.

Exit code is `0` when `errors` is empty (warnings are fine) and `1` when any error exists. Non-JSON output prints warnings via `style.warn` and raises a `ToolError` containing all errors joined by newlines, or prints `lint passed`.

With `--json`, stdout is a single object (keys sorted) and exit code is `1` if `ok` is `false`:

```json
{
  "ok": true,
  "errors": [],
  "warnings": [],
  "fixed": []
}
```

Non-fatal warnings come from:

- Script hygiene on `scripts.test` and `scripts.build` when set and present: not executable, CRLF/CR line endings, or missing `#!` shebang.
- Handout `dist/` contents when `source: build` files are declared: `dist/<name> is missing; run hg challenge build`, `dist/<name> is empty`, and `dist/<name> is not listed in spec.files` for each non-dot file in `dist/` that is not in `spec.files`.

`--fix` runs `fix_challenge` **before** `check_challenge`:

- `fix_challenge` first calls `require_lint(root)` (non-strict). **If the manifest already has lint errors, `--fix` aborts with `ToolError` before `check_challenge` runs.**
- It only repairs the three script hygiene issues on existing `scripts.test` and `scripts.build` files: converts CRLF/CR to LF (`LF line endings`), prepends `#!/bin/sh\n` when the first line lacks `#!` (`shebang`), and adds `0o111` execute bits (`executable bit`).
- `--fix` does **not** fix schema errors, write Dockerfiles, or create `dist/` files. Applied repairs are listed in text output (`fixed ...`) and in the `"fixed"` array of `--json` output.

### Strict lint (`--strict`)

`hg challenge lint --strict` (also run automatically as the first step of `hg challenge verify`) adds these errors on top of non-strict lint:

- `private/writeup.md` must exist and its exact text must not equal the scaffold `WRITEUP` stub (`private/writeup.md is missing` or `private/writeup.md is still the scaffold stub`).
- `spec.scripts.test` must be set, exist inside the root, and not equal either scaffold solver stub (`scripts.test is missing` or `private/solve.sh is still the scaffold stub`).
- Every built member of `container`/`scenario` with `spawn: image` must set `build.fromDigest` (`<member> build.fromDigest is required`). For `spawn: compose`, every built compose service must be listed in `spec.compose.fromDigest` (`compose service <name> fromDigest is required`). Base digests are not required on `static` (no built members).
- No `dist/` bytes tracked in git: `git ls-files -- dist` must be empty (`dist/ bytes are tracked in git`).
- No `spec.files` name tracked in git: `git ls-files -- <name> dist/<name>` must be empty (`player file <name> is tracked in git`). Because `.gitignore` ignores `dist/` and `.hg/` from scaffold, normal handouts pass once built, but committing a file at the root named exactly like a `spec.files` entry trips this check.
- If `challenge.yaml` is inside a git work tree (`_manifest_rel` finds a repo) and git can read `main:<relative-path>`:
  - `metadata.id` must equal the `id` recorded on branch `main` (`metadata.id must stay '<id>' once main has an id`).
  - If `metadata.state` is `visible`, `git diff --name-only main -- services hosts compose.yaml` must be empty (`state visible cannot change services, hosts, or compose.yaml`) and `spec.files` must parse to the same list as on `main` (`state visible cannot change spec.files`). Note the diff check is against `main` (committed state), and `metadata.state: visible` is the manifest's own visibility field — new scaffolds default to `hidden`, which skips these last two checks.

Strict lint does **not** run Docker builds or the solver — `verify` does that next.

### Formatting (`hg challenge fmt` / `hg challenge format`)

`fmt` calls `require_lint(root)` first (non-strict; lint errors abort formatting without touching the file). Then:

- If the file contains no `#` character anywhere (so it has no YAML comments), `fmt` emits `yaml.safe_dump(data, sort_keys=False, default_flow_style=False)` when that round-trips to the same YAML value.
- Otherwise (comments present), `fmt` normalizes `\r\n` and `\r` to `\n` and strips trailing spaces/tabs from lines **only if** the result still parses to the identical YAML value (so trailing spaces inside block scalars are preserved). If stripping trailing spaces would change block scalar content, it normalizes only line endings.
- `--check` leaves the file untouched; if formatting would change it, `fmt` fails with `challenge.yaml is not formatted; run hg challenge fmt` (exit 1), otherwise prints `challenge.yaml is formatted` and exits 0. Without `--check`, it writes only when changed (`formatted ...` vs `challenge.yaml is already formatted`).

### Manifest digest (`hg challenge digest`)

Prints `sha256:<hex>` of `json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`. It resolves the challenge root and parses YAML to a dict, but does not run schema or semantic lint — use it as a content fingerprint of the manifest bytes' parsed structure.

## Build (`hg challenge build`)

`build_challenge` always calls `require_lint(root)` (non-strict) first. Then:

1. **Build script and handout files (all runtimes, including `static`):** if `scripts.build` is set, runs `["sh", str((root / scripts.build).resolve())]` via `subprocess.run` and fails with `<script> failed` on non-zero exit. Important: unlike `solve`/`verify`, `build` does **not** set `cwd` — `build.sh` inherits the working directory you ran `hg` from and your shell environment (no `CHALLENGE_*` variables added). Run `hg challenge build` from the challenge root (or make `build.sh` resolve paths relative to its own script directory, e.g. `cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"` — or simply `cd` at the top of `build.sh`) so relative `dist/...` writes land in the challenge's `dist/` that `_produce_files` checks. It then checks every `spec.files` entry with `source: build` exists as a file at `dist/<name>` (`dist/<name> was not produced` otherwise). If `scripts.build` is not set, `_produce_files` is not called (so a `static` challenge with only `staging` files and no build script succeeds doing nothing).
2. **Static runtime:** returns immediately after step 1 with no image tags (`[]`) and never invokes Docker.
3. **Instance runtimes (`container` and `scenario`):** determines host platform from `os.uname().machine` (`x86_64`/`amd64` → `linux/amd64`, `aarch64`/`arm64` → `linux/arm64`; anything else fails `unsupported host architecture: <machine>`). Note `build` always builds for the **host** platform locally, not for every entry in `spec.platform`.
   - **Built members** (each member with `build:` for `spawn: image`, or each built compose service for `spawn: compose`): tagged `<image.name>:local` (or `<service.image>:local` for compose) via `docker buildx build --load --platform <host-platform> --tag <tag> --file <dockerfile> --build-arg ... <context>`. Non-zero exit raises `docker build failed for <tag>`.
   - Before `docker buildx`, `_build_image` calls `ensure_image` on:
     - Every earlier `FROM` stage that matches a catalog **builder** (`builder/...`), pulled from Docker Hub and retagged to the bare tag if not already local.
     - The final `FROM` tag as written (for example `base/ruby:2.7` or `base/web-flask:latest`), unless already present via `docker image inspect` (in which case no pull happens).
     - Every `base.extra_inspect` tag (for `range/debian` this includes `range/pack/sshd:latest`).
     - If pulling a missing tag fails, build stops with `cannot fetch base image <tag> from <hub-ref>` (or `pulled <hub> but cannot tag it as <tag>` on retag failure).
   - **Catalog build args:** for each `(key, value)` in the final base's catalog `build_args`, `--build-arg key=value` is appended **only if** `key` is declared as an `ARG` in the Dockerfile (parsed from `ARG NAME...` lines). Bases like `range/debian` rely on this to inject `RANGE_DEBIAN_IMAGE` and `RANGE_PACK_SSHD_IMAGE` defaults.
   - **Sidecars and non-built services** are not built and not pulled by `build`:
     - `spawn: image` member without `build`: runs `docker image inspect <image.name>@<image.digest>` and fails `<ref> is not present locally` if missing.
     - `spawn: compose` non-built service with `image:`: runs `docker image inspect <service.image>` (the full digest-pinned `name@sha256:...` string from `compose.yaml`) and fails `<service.image> is not present locally` if missing.

`build` prints `built <tag>` for each built `:local` tag. It never pushes and never edits `challenge.yaml`.

## Run (`hg challenge run`)

`hg challenge run` requires non-strict lint, starts a fresh local graph, and writes `.hg/run.json`. It does **not** build images first — run `hg challenge build` yourself when you change Dockerfiles or code (or let `hg challenge verify` do both).

Flags:

- `--timeout <seconds>` (float, default `60`): maximum seconds to wait for `dependsOn` health probes and the player entry health probe.
- `--flag <id>=<content>` (repeatable): overrides the generated canary for a dynamic flag `id`. Validated against dynamic flag `id`s in the manifest before running: malformed values fail with `--flag must be <id>=<content> (got '...')`, unknown ids fail with a message listing expected dynamic flag ids, and duplicate ids in `--flag` are rejected. Non-dynamic flags cannot be overridden.

Before starting, `run` removes prior containers (`hg-<id>-<member>`, best-effort `docker rm -f`) and networks (`hg-<id>-<net>`) so stale state from an earlier run does not collide.

### Image spawn (`spawn: image`, including `scenario`)

- Containers are named `hg-<challenge_id>-<member.name>`, get `--hostname <member.name>` and label `hg.challenge.id=<challenge_id>`.
- Networks `hg-<id>-<network.name>` are created as ordinary Docker bridges (labelled `hg.challenge.id=<id>`), even when `networks[].internal` is `true`, so published port DNAT keeps working. Each container is started on its first network with `--network <net> --network-alias <member>` and connected to any remaining networks with `docker network connect --alias <member>` after `docker run`.
- Resources: `--memory <memoryMb>m`, `--cpus <cpuMhz/1000 rounded to 3 decimals, trailing zeros stripped>` (for example `500` → `0.5`, `1000` → `1`), and `--shm-size <shmMb>m` when `shmMb` is set.
- Images: built members run `<image.name>:local`; sidecars run `<image.name>@<image.digest>` (preflight `docker image inspect` checks all of them).
- Environment and injection:
  - Member `env` entries (`-e KEY=value`, skipping `FLAGS` and `USERS`).
  - `USERS` JSON (`{"users":[...]}` — each entry includes `name` and any manifest `uid`, `gid`, `group`, `groups`, `home`, `shell`, `gecos`, `locked` fields, plus `password` only when a password was generated or explicitly set; without `password` the runtime locks a new account. Base entrypoints read `USERS` to create the accounts).
  - `FLAGS` JSON (`{"flags": [...]}` with `path`, `content`, `owner`, `mode` for each dynamic flag targeting that member) on members that own dynamic flags. Base entrypoints read `FLAGS` at startup to write flag files with the requested owner and mode. A default generated flag content is `<format>{<32 lowercase hex>}` (for example `flag{a1b2...}`, 32 hex chars from `secrets.token_hex(16)`).
  - Passwords: `passwordFrom: generated` produces a 16-hex-character random password (`secrets.token_hex(8)`); explicit `password` passes through.
- Ports: each port with `publish: true` is bound to loopback as `-p 127.0.0.1:<host-port>:<container>` (with `/<protocol>` appended when not `tcp`), with an empty host port so Docker picks a free host port.
- Ordering: members are started in topological order (`dependsOn`). Before starting a dependent, `run` waits for each `dependsOn` member's health probe to pass. After containers start, it resolves published host ports and waits for the player entry health check. If entry health times out, the error message includes the health error plus all injected flag contents and user passwords to help debugging — and because `.hg/run.json` is only written after `run_challenge` returns, a failed `run` leaves no new state file (containers may still be running for inspection via `docker ps` and `logs`; run `hg challenge stop` to clean up).
- Output: `run` writes `.hg/run.json` (containing `connection`, `host`, `port`, `entry_container`, `entry_container_port`, `flags`, `users`, `containers`) and prints a table with `connection`, each `flag` (`id` and content), each `user` (`<member> <name>` and password), and each `container` (name and image).

### Compose spawn (`spawn: compose`)

- Project name is `hg-<metadata.id>`. `run` first runs a quiet `docker compose -f <compose-file> -p hg-<id> down --remove-orphans` (best-effort).
- `run` writes a temporary override YAML file (deleted afterwards) that:
  - Sets `container_name: hg-<id>-<service>` for every service.
  - Sets `image: <service.image>:local` for built services (so compose uses your locally built tag).
  - Adds `FLAGS` (and `USERS` from `spec.compose.users`) to `environment` on services that have non-empty payloads. Non-injected services do not get empty `FLAGS`/`USERS` injected.
  - Rewrites `ports` for services that publish ports to `127.0.0.1:<host-port>:<container-port>` bindings (loopback only).
- Runs `docker compose -f <compose-file> -f <override-file> -p hg-<id> up -d`.
- Entry health probe: HTTP `GET /` on the published port when the `player.entry` port label name is `http` or `https`, otherwise TCP connect. `dependsOn` between services is handled by Compose (`depends_on` in `compose.yaml`), not by `spec` members.

## Status, logs, exec, env, and lifecycle

### Status (`hg challenge status`)

`status` requires non-strict lint and asks Docker what is actually running (it does not require `.hg/run.json` to exist; the state file only fills in recorded connection, flags, users, and recorded host port).

- Summary values:
  - `running` — containers exist and all are in state `running`.
  - `partial` — some (not all) containers are running.
  - `stopped` — none running, but state file exists or at least one container exists in a non-`missing` state.
  - `not started` — none running and no recorded state.
  - `static` — static runtime (containers/networks lists are empty; `connection` is `""`).
- `report.ok` is true when `summary` is `running` or `static`. Exit code is `1` when `report.ok` is false, in both text and `--json` modes.
- Health: when the entry container is `running`, probes the entry once (`health` field `ok` or `failed`). If health fails, adds warning `player entry health check failed` — this warning alone does not change `summary` from `running` or make `ok` false.
- Port drift: if the live published port differs from `state["port"]`, adds warning `recorded port <old> does not match the published port <new>` and re-renders `connection` from the manifest template with the live port.
- `--json` keys: `summary`, `challenge_id`, `connection`, `flags` (`[{id, content}]`), `users` (`[{name, password}]` where `name` is `"<member> <user>"`), `containers` (`[{name, image, state, detail, ports}]`), `networks` (`[{name, present}]`), `health`, `warnings`, `ok`.

### Logs (`hg challenge logs` / `hg challenge log`)

Runs `docker logs` with optional `--follow` (`-f`) and `--tail <N>`:

- Container list comes from `containers` in `.hg/run.json` when non-empty, otherwise from manifest-derived names `hg-<id>-<member>` (or `hg-<id>-<service>` for compose), which calls `require_lint` first.
- `--container <name>` accepts either the full container name (`hg-web-xss-01-web`) or the short member/service name (`web`); anything else fails with `container '<name>' is not part of this challenge`.
- Without `--container`, all containers are shown; when more than one container is printed, `==> <name> <==` headers are written to stderr. `logs` streams directly to your terminal (`subprocess.run` without capture). If any `docker logs` invocation exits non-zero, `logs` fails with `docker logs failed for one or more containers`.
- Static challenges have no containers (`a static challenge has no containers`).

### Exec (`hg challenge exec`)

`hg challenge exec [member] [--no-tty] [--] [cmd ...]` runs `docker exec`:

- Resolves the target container from `.hg/run.json` container names or manifest names, using the same short/full `--container` resolution as `logs`.
- If `member` is omitted, it is only allowed when there is exactly one container; otherwise fails with `specify a member; available: ...`.
- Passes `-it` unless `--no-tty` is given (use `--no-tty` for scripts and non-interactive commands).
- Default command is `sh`. Because `member` is the first positional argument, put `member` before the command (for example `hg challenge exec --no-tty web -- sh -c 'cat /flag'`). Omitting `member` and writing `hg challenge exec --no-tty -- sh` would assign `sh` to `member` — so pass `member` explicitly whenever you pass a command.
- Exits with the exit code returned by `docker exec`.

### Solver environment (`hg challenge env` and `CHALLENGE_*`)

`hg challenge env` calls `plan_solve(root)` and prints only the `CHALLENGE_*` variables (sorted) — as a table by default or sorted JSON with `--json`. Warnings from `plan_solve` go to stderr.

`plan_solve` (shared by `env` and instance `solve`):

- Calls `require_lint(root)` (non-strict).
- Refuses `static` runtime (`a static challenge has no runtime graph to solve against; run the script directly or use hg challenge verify`).
- Requires `.hg/run.json` (`no running graph for this challenge; start one with hg challenge run`).
- Resolves port from `--port` if given, else `state["port"]`, else `docker port` lookup on `entry_container`/`entry_container_port`. If none can be found, fails with `cannot work out the player port for the running graph; re-run hg challenge run or pass --port`.
- Host is `--host` if given, else `state["host"]`, else `127.0.0.1`.
- Connection: uses the recorded `state["connection"]` string when present and neither `--host` nor `--port` was overridden. Otherwise re-renders from `player.connection` (`{url}` → `http://<host>:<port>`), adding warning `host/port overridden; re-rendered the connection from the manifest` or `run recorded no connection; rendered one from the manifest`.
- Recovers dynamic flag contents live from the containers by reading each dynamic flag's `path` via `docker exec <container> cat <path>` (container must be in recorded `state["containers"]`, and the file must be readable — errors tell you to start the graph with `hg challenge run` if not). It does **not** blindly trust the flag contents recorded in `.hg/run.json` (so changing the flag file inside a running container is reflected by `env` and `solve`).

Environment variables passed to the solver (on top of a full copy of your current shell environment `os.environ`):

| Variable | Value |
| --- | --- |
| `CHALLENGE_HOST` | Resolved host (normally `127.0.0.1` locally). |
| `CHALLENGE_PORT` | Resolved published host port as a decimal string. |
| `CHALLENGE_CONNECTION` | Rendered connection string (for example `http://127.0.0.1:49152` or `nc 127.0.0.1 49153`). |
| `CHALLENGE_FLAG_<ID>` | Live content of dynamic flag `<ID>`, where `<ID>` is uppercased with every run of non-alphanumeric characters replaced by `_` (`_env_slug`: `re.sub(r"[^A-Za-z0-9]+", "_", id).strip("_").upper()`). So flag id `main-flag` becomes `CHALLENGE_FLAG_MAIN_FLAG`. |
| `CHALLENGE_USER_<MEMBER>_<NAME>` | Password of user `<NAME>` on member `<MEMBER>` (both parts transformed with the same `_env_slug` rule), from `.hg/run.json` users (set to an empty string for declared users that have no password). |

Note for solver authors:

- Both `solve` and `verify` pass **your shell environment plus these `CHALLENGE_*` variables** on instance runtimes. On `static` they pass plain `os.environ.copy()` without adding any `CHALLENGE_*` variables — if you exported `CHALLENGE_*` variables in your shell yourself, the static script will still see those shell values.
- `solve` and `verify` also pass `cwd=<challenge root>` and invoke the script as `["sh", str(script_path)]` — so `#!/bin/sh` is not strictly required by the runner (though lint warns without a shebang and `--fix` adds `#!/bin/sh`), and relative paths inside the script resolve from the challenge root.
- `solve` with `--script <path>` runs that script instead of `spec.scripts.test` (path resolved relative to challenge root). Missing script file fails with `solver script not found: <rel>`.

### Stop and clean

| Command | Containers and networks | Images | `.hg/run.json` | `dist/` |
| --- | --- | --- | --- | --- |
| `hg challenge stop` | Removes `hg-<id>-<member>` containers and `hg-<id>-<net>` networks (or `docker compose -f ... -p hg-<id> down --remove-orphans` for compose). Missing resources are treated as success. For `static`, does nothing. | Keeps `:local` images and base/sidecar images. | Deletes `.hg/run.json` (`clear_state`). | Untouched. |
| `hg challenge clean` | Runs `stop` (for non-static). For `static`, returns immediately without calling Docker or `stop`. | Additionally removes built `<image.name>:local` (or built `<service.image>:local` for compose) tags via `docker image rm` if present. Sidecar images and base images are kept. | Deleted via `stop` (non-static). | Untouched. |

`clean` requires non-strict lint and prints `removed <tag>` for each removed image. Neither `stop` nor `clean` deletes `dist/` handouts — rebuild or clean `dist/` manually when iterating on handout scripts.

## Solving against a running instance (`hg challenge solve`)

`solve` requires non-strict lint and a script path (`--script` or `spec.scripts.test`, else `no solver script given and spec.scripts.test is not set`).

### Solver environment

For instance runtimes (`container` and `scenario`):

1. Builds the solver environment via `plan_solve` (`--host` and `--port` flags override host/port).
2. Calls `check_graph` which runs `docker inspect -f '{{.State.Running}}' <name>` on recorded containers — any container not running adds a non-fatal warning `<name> is not running` (stderr via `style.warn`).
3. Runs `sh <script>` with `cwd=<challenge root>` and timeout `--timeout` (default `120` seconds; `0` or negative disables the timeout, i.e. `None`). On timeout, Python raises `TimeoutExpired` internally which `run_solver` converts to exit code `124`, `timed_out=True` (captured partial stdout/stderr are preserved and printed).
4. Prints warnings to stderr, then writes the script's stdout verbatim to stdout (adding a trailing newline if missing so piped output stays tidy — note `solver_matches` ran on the original `stdout` before that newline) and the script's stderr to stderr. If a connection exists, prints `# target <connection>` dimmed to stderr.
5. Decides success with `solver_matches(stdout, flags, injected, logic)`:
   - Script must exit `0` and not have timed out.
   - `dynamic` flag matches when `content` (the recovered live flag) is non-empty and is a **substring** of stdout.
   - `static` flag matches when `content` is a substring of stdout (only relevant on static runtime).
   - `regex` flag matches when `re.search(content, stdout)` finds a match (only relevant on static runtime).
   - `spec.logic` default `any` requires at least one flag match (`any(checks)`); `all` requires every flag match (`all(checks)`). Zero flags yields `False`.
6. On failure prints one reason to stderr via `style.fail` and exits `1`:
   - `solver timed out after <timeout>s` (or `solver timed out` when timeout disabled — though disabling timeout means no timeout expiry can occur),
   - `solver exited non-zero`,
   - `solver did not print the flag`.

Because `solve` runs against the already-running graph, you can run it repeatedly while iterating on `private/solve.sh` without restarting containers.

## Static local loop

Static challenges never run Docker containers and receive no `CHALLENGE_*` variables injected by the toolkit:

1. `hg challenge build` runs `private/build.sh` (via `sh`) and verifies every `source: build` file exists in `dist/`. For `staging` files it checks nothing locally.
2. `hg challenge solve` on a static challenge calls `build_challenge` itself (so you do not need to run `build` separately), then runs `sh <script>` with `cwd=<challenge root>`, `env=os.environ.copy()` (your shell environment unchanged — `--host` and `--port` flags are ignored for static), and `timeout` from `--timeout`. It checks `not timed_out and code == 0 and solver_matches(stdout, flags, {}, logic)`: `static` flags check `content in stdout` and `regex` flags check `re.search(content, stdout)` (so your solver must print the flag, or text matching the regex, to **stdout**, not stderr).
3. Write `private/solve.sh` so it recovers the flag from the **built handout** (read `dist/<name>` directly, for example `cat dist/handout.txt` or an extraction script) rather than printing a hardcoded string — a hardcoded `echo flag{...}` passes `solve` and `verify` trivially without proving the handout is solvable, and reviewers check the writeup and solver.
4. Replace `private/writeup.md` with the real intended solution so strict lint (`--strict` and `verify`) passes.

## End-to-end verification (`hg challenge verify`)

`hg challenge verify` is the release gate you run locally before pushing images or records. It does not contact the HunterGround platform.

Sequence for `runtime: container` and `runtime: scenario`:

1. `require_lint(root, strict=True)` — full strict lint checklist above. Fails before building anything if writeup/solver stubs, `fromDigest`, or git checks fail.
2. `build_challenge(root)` — runs `scripts.build` if set and builds all `:local` images (with base/builder auto-pull as needed).
3. `run_challenge(root, ...)` — fresh instance with new random canary flags and generated user passwords (or values forced by `--flag id=content`). `--timeout` (default `60`) controls the health wait.
4. Runs `spec["scripts"]["test"]` (strict lint already guaranteed it exists and is not the scaffold stub) via `sh` with `cwd=root`, `env=os.environ.copy()` plus `CHALLENGE_HOST`, `CHALLENGE_PORT`, `CHALLENGE_CONNECTION`, `CHALLENGE_FLAG_<ID>`, and `CHALLENGE_USER_<MEMBER>_<NAME>` set directly from this fresh run's result (no `.hg/run.json` needed, and existing `.hg/run.json` is neither read nor written by `verify`).
5. Requires `not timed_out`, exit code `0`, and `solver_matches(..., logic)`. On failure raises `ToolError` with `<reason>` plus non-empty `stderr` (or `stdout` if stderr is empty) detail, where `<reason>` is `solver timed out after <t>s`, `solver exited non-zero`, or `solver did not produce the flag` (note `produce` here vs `print` in `solve`).
6. `finally`: unless `--keep` is passed, calls `clean_challenge(root)` — stops and removes all challenge containers and networks, clears `.hg/run.json` (in case an older run file existed), and removes built `<name>:local` images. Base images, pulled sidecar images, and `dist/` are kept. Cleanup runs even when build/run/solver failed (except failures in step 1 or step 2 before `try` — see below).

Exact cleanup boundary: in `verify_challenge`, `build_challenge` and strict lint happen **before** the `try` block. So if `build` fails, containers from an older manual `run` are left alone (and nothing from this verify was started). Once `run` is attempted, cleanup runs in `finally`.

For `runtime: static`:

1. `require_lint(root, strict=True)` (so non-stub writeup and solver, and clean git `dist/`/handout tracking, are still enforced).
2. `build_challenge(root)` then runs the solver with `os.environ.copy()` and `--solver-timeout`, checking the same matching rules with `solver_matches` and the same failure strings (`solver timed out after <t>s`, `solver exited non-zero`, `solver did not produce the flag`). No Docker and no cleanup of `dist/` needed.

Flags:

- `--timeout <seconds>` (float, default `60`): health wait timeout for instance `run`.
- `--solver-timeout <seconds>` (float, default `120`): solver script timeout. `0` or a negative number disables the solver timeout (`None`).
- `--flag <id>=<content>` (repeatable): same dynamic flag override rules as `run`, applied to every repeat run.
- `--keep`: skips cleanup so containers and built `:local` images stay up after verification (useful for debugging with `logs`/`exec`). Prints `verified (image kept)`. **Cannot be combined with `--repeat` greater than 1** (`--keep cannot be used with --repeat`). Remember `verify` does not write `.hg/run.json`, so if you use `--keep` afterwards, use `docker ps`/`logs`/`exec` or run `hg challenge run` before `hg challenge solve`/`env`.
- `--repeat <N>` (int, default `1`): runs the full strict-lint → build → run → solve → clean cycle `N` times, each with fresh flags (when `--keep` is not set, each iteration cleans before the next starts). `N < 1` fails with `--repeat must be at least 1`. Prints `verified <n>/<N>` per passing iteration and `verified <N>/<N>` at the end. If iteration `n` fails with a `ToolError`, the error is wrapped as `run <n>/<N> failed: <original error>`.

CI note: the scaffolded GitHub Actions workflow intentionally runs `hg challenge build` and pushes images, but **never** runs `hg challenge verify` or `hg challenge solve` — you are expected to run `verify` locally before pushing to `main`.

## Next steps

- Publish pinned images and platform records in [Publishing](publishing.md).
- Look up manifest fields and exact lint rules in the [Manifest reference](manifest.md).
- Diagnose common failures in [Troubleshooting](troubleshooting.md).
