---
title: Bases and builders
description: Catalog base and builder images, hg bases and hg builders commands, the Dockerfile FROM allowlist, build args, and categories.
order: 20
---

# Bases and builders

HunterGround base images are the allowed runtime environments for instance challenges. Builder images provide toolchains for multi-stage compilation. Both are published on Docker Hub under the `hunterground` organization and defined in `src/hg/catalog.py`.

## Naming and tags

Catalog images have a path-like local name such as `base/web-flask:latest` or `builder/cpp:latest`. On Docker Hub, the slash in the repository path is flattened to a hyphen under the `hunterground` org:

| Kind | Catalog name (used in Dockerfiles) | Docker Hub image pulled by `hg` |
| --- | --- | --- |
| Base | `base/web-flask:latest` | `hunterground/base-web-flask:latest` |
| Range base | `range/debian:latest` | `hunterground/range-debian:latest` |
| Bot base (no template) | `bot/xss-puppet:latest` | `hunterground/bot-xss-puppet:latest` |
| Builder | `builder/cpp-cross:latest` | `hunterground/builder-cpp-cross:latest` |

`hg bases pull` and `hg builders pull` run `docker pull --platform <host-platform> <hub-ref>` and then `docker tag <hub-ref> <catalog-ref>`. Your Dockerfiles therefore reference the bare catalog name (`base/web-flask:latest`); lint recognizes that name (and version tags of it such as `base/php:7.4`) as allowlisted. Missing base and builder images are also fetched and retagged automatically when `hg challenge build` or the CI workflow needs them.

Most catalog images are published for both `linux/amd64` and `linux/arm64`. The exception is `builder/anchor`, which is `linux/amd64` only.

## Base commands (`hg bases`)

`hg bases` manages catalog base images on your machine.

| Command | Alias | Arguments and flags | Behavior |
| --- | --- | --- | --- |
| `hg bases list` | `ls` | `--json` | Table (`BASE`, `STATUS`, `LISTEN`, `NOTE`) of all 33 bases. `STATUS` is `scaffold` for bases with a scaffold template and `later` for bases without one. `--json` prints a JSON array of `{name, status, listen, note}` objects. |
| `hg bases describe [name]` | `show` | optional `name` | Prints a JSON object `{"bases": [...]}` of full catalog records (image, ports, health, category, resources, versions, build args, platforms, template): one record when `name` is given, all 33 when omitted. |
| `hg bases search <query>` | | required `query` | Ranks bases by match against name and description (empty query fails with `search query is empty`). Prints `{"bases": [...]}` where each hit is a full catalog record plus a `score` field, sorted by descending score then name (`{"bases": []}` when nothing matches). |
| `hg bases pull [name ...]` | | zero or more names | With no names, pulls all catalog bases (plus extra pack images such as `range/pack/sshd:latest` for `range/debian`) and retags them locally. With names, pulls only those. Continues past missing Hub images and exits non-zero at the end with `cannot fetch base image(s): ...`; a failed local `docker tag` retag stops immediately. |
| `hg bases remove <name>...` | | one or more names | Removes the local catalog tag and the Hub tag for each named base. |
| `hg bases clean` | | none | Removes the local catalog and Hub tags for every catalog base. |

Names passed to `describe`, `pull`, and `remove` resolve through the catalog and accept either the full name (`base/web-flask`, `range/debian`) or a unique short leaf (`web-flask`, `debian`). If a short leaf matches more than one base, the command fails and lists the candidates so you can use the full `base/...` name.

Removal safety rules:

- A tag that is already absent counts as removed; `remove` and `clean` are idempotent.
- If both the bare local tag and the Hub tag exist but point to **different** image IDs, neither is removed and the command reports `kept <name>; the local tag and the hub tag are different images` (and exits non-zero after processing the rest).
- Only `:latest` catalog/Hub tags are removed. Version tags (such as `base/php:7.4`), architecture-specific tags, and your built challenge images are never touched by `bases remove` or `bases clean`.

## Builder commands (`hg builders`)

`hg builders` works the same way for compile-stage images. Builder names resolve with or without the `builder/` prefix (`cpp` or `builder/cpp`). `hg builders list --json` returns `{name, platforms, note}` records.

| Command | Alias | Behavior |
| --- | --- | --- |
| `hg builders list` | `ls` | Table (`BUILDER`, `PLATFORMS`, `NOTE`) of the 11 builders; `--json` for JSON. |
| `hg builders pull [name ...]` | | Pulls all builders (or the named ones) from `hunterground/builder-*` and retags to `builder/<name>:latest`. Same continue-on-missing, fail-at-end behavior as `bases pull`. |
| `hg builders remove <name>...` | | Removes local and Hub `:latest` tags for the named builders, with the same different-image guard. |
| `hg builders clean` | | Removes local and Hub `:latest` tags for all catalog builders. |

Builders are not allowed as the final `FROM` of a challenge image. They are used in an earlier build stage (`FROM builder/go AS build`) and their output binary is copied into a final stage that starts from an allowlisted `base/...` image. `hg challenge build` pulls a missing catalog builder stage automatically, and the generated CI workflow discovers builder `FROM` lines and pulls them too.

| Builder | Platforms | Toolchain / contents |
| --- | --- | --- |
| `builder/common` | `linux/amd64`, `linux/arm64` | Shared compile helpers |
| `builder/cpp` | `linux/amd64`, `linux/arm64` | gcc, clang, cmake |
| `builder/cpp-cross` | `linux/amd64`, `linux/arm64` | GNU cross gcc and sysroots |
| `builder/rust` | `linux/amd64`, `linux/arm64` | rustc and cargo |
| `builder/go` | `linux/amd64`, `linux/arm64` | Go with cgo |
| `builder/java` | `linux/amd64`, `linux/arm64` | Temurin JDK, Maven, Gradle |
| `builder/zig` | `linux/amd64`, `linux/arm64` | zig and zig cc |
| `builder/foundry` | `linux/amd64`, `linux/arm64` | forge |
| `builder/scarb` | `linux/amd64`, `linux/arm64` | scarb and starknet-devnet |
| `builder/kafel` | `linux/amd64`, `linux/arm64` | kafel to BPF (seccomp filter compilation) |
| `builder/anchor` | `linux/amd64` only | Anchor and Agave (Solana) |

## Dockerfiles, the `FROM` allowlist, and build args

Lint checks every Dockerfile built by the challenge (`services/<member>/Dockerfile` or `hosts/<member>/Dockerfile` for image spawn, and each built compose service's Dockerfile).

Rules enforced by `hg challenge lint`:

1. The Dockerfile must exist and have at least one `FROM`.
2. The **final** `FROM` must match an allowlisted catalog base: either the exact catalog `image` (for example `base/ruby:latest`) or a version tag on the same repository (for example `base/ruby:2.7` or `base/php:7.4`). Digests in `FROM` (`base/web-flask@sha256:...`) and tags with slashes are **not** matched by the allowlist — use `build.fromDigest` to record the digest instead. Earlier build stages (such as `FROM builder/cpp AS build`) are not required to be catalog bases, and CI's base-pull step recognizes catalog `builder/...` `FROM` images to pre-pull them.
3. The final build stage must **not** set `ENTRYPOINT` or `USER`. Base images provide the entrypoint contract that writes `FLAGS`, creates `USERS`, and starts the service. (`USER` and `ENTRYPOINT` in an earlier `AS build` stage are fine.) Lint also rejects flags hardcoded in files under `services/` or `hosts/` (outside `private/`, in files of 1 MB or less) matching `flag{...}`, `hg{...}`, or `ctf{...}` case-insensitively.
4. When the final `FROM` resolves to a catalog base, `spec.platform` must be present and be a subset of that base's platforms. Every catalog base lists `linux/amd64` and `linux/arm64`, so `platform: [linux/amd64, linux/arm64]` or `platform: [linux/amd64]` both pass.

How `hg challenge build` builds:

- Runs `scripts.build` first if `spec.scripts.build` is set (for any runtime), then verifies every `spec.files` entry with `source: build` exists as `dist/<name>`.
- Builds each built member with `docker buildx build --load --platform <host-platform> --tag <image.name>:local --file <dockerfile> <context>`. Host architecture maps to `linux/amd64` on `x86_64`/`amd64` and `linux/arm64` on `aarch64`/`arm64`. The tag is always `:local` and uses `image.name` from `challenge.yaml` — `build` never pushes.
- Passes catalog build args as `--build-arg KEY=value` **only for `ARG` names declared in your Dockerfile**. For a standard base `base/web-flask`, the default is `BASE_WEB_FLASK_IMAGE=base/web-flask:latest`. The ARG name is derived from the base name by uppercasing path parts (`base/web-flask` → `BASE_WEB_FLASK_IMAGE`, `bot/xss-puppet` → `BOT_XSS_PUPPET_IMAGE`, `range/root` → `RANGE_ROOT_IMAGE`). Scaffolded Dockerfiles always declare `ARG <NAME>_IMAGE=<default>` before `FROM ${<NAME>_IMAGE}`.
- `range/debian` declares a second build arg, `RANGE_PACK_SSHD_IMAGE` (default `range/pack/sshd:latest`), and `hg bases pull` / `build` fetch that pack image alongside `range/debian:latest`.
- **Sidecars** (members with `image` and `image.digest` instead of `build`): `build` does not pull them. It checks `docker image inspect <image.name>@<digest>` and fails if that exact digest reference is not already present locally. Pull and retag sidecars yourself before running `build` or `run`.
- **Non-built compose services**: `image:` in `compose.yaml` must be a digest-pinned reference (`name@sha256:<64 hex>`) that exists locally. Built compose services must have `image: challenges/<category>/<id>...` matching the naming rule in [Manifest reference](manifest.md#compose-spawn) and are tagged `<image>:local` locally.

`build.fromDigest` (and `spec.compose.fromDigest` for compose) is `sha256:` plus 64 lowercase hex characters. Scaffold fills it with the base's manifest-list digest at scaffold time. Strict lint (`hg challenge lint --strict`, and therefore `hg challenge verify`) requires it on every built member and every built compose service, while plain `lint` does not. `build` itself builds the tag in your Dockerfile's `FROM` / `ARG` default — so when you change a Dockerfile base tag (for example to `base/php:7.4`), update `fromDigest` to that tag's manifest-list digest as well (`docker buildx imagetools inspect base/...` or the digest scaffold wrote).

## Runtime contract inside base images

Catalog base images share an entrypoint contract with `hg`:

- Dynamic flags are described in `challenge.yaml` (`path`, `owner`, `mode`, `service`). At `run`/`verify` time `hg` generates flag content (default `flag{` + 32 hex characters, or the `format` prefix `flag`/`hg`/`ctf` when set) and passes a compact JSON payload via the `FLAGS` environment variable:
  ```json
  {"flags":[{"path":"/app/flag.txt","content":"flag{...}","owner":"ctf:ctf","mode":"0400"}]}
  ```
  The base entrypoint writes each file, sets owner and mode, and then execs the service.
- Generated or static `users` are passed the same way in `USERS` (`{"users":[...]}`).
- Do not set `FLAGS` or `USERS` yourself in `spec.env` or `environment` — lint rejects them because `hg` owns those two variables.
- Locally, `run` creates normal Docker bridge networks (ignoring `internal: true` when creating them) because Docker's `--internal` flag disables port DNAT and would make published player ports unreachable. Published ports are bound to `127.0.0.1` only. `internal` and `placement: kata` are honored by the platform's orchestrator; locally `scenario` hosts run as regular Docker containers too.

## Categories: local catalog values vs platform values

`metadata.category` in `challenge.yaml` passes schema/lint when it matches `^[a-z][a-z0-9-]{0,63}$`. However, **the platform only accepts these eight categories** (`CATEGORIES` in `src/hg/catalog.py`, also used by `hg challenge push` and scaffold's `--category` check):

`web`, `reversing`, `pwn`, `forensic`, `crypto`, `osint`, `mobile`, `blockchain`.

Some catalog bases carry local-only categories in their defaults:

- `base/python-socat`, `base/nodejs-socat`, `base/python-numpy` have default category `misc`.
- `range/debian` (and `range/root`) have default category `range`. Range challenges on the platform belong in a real platform category such as `pwn`, `forensic`, or `web`.

Scaffold with a base sets `metadata.category` from the base and rejects `--category` (`category is set by the base`). Before pushing such a challenge to the platform, edit `metadata.category` in `challenge.yaml` to one of the eight platform categories — and **also update `image.name` on every built member** (from `challenges/misc/<id>` or `challenges/range/<id>` to `challenges/<new-category>/<id>`), because lint checks `image.name` against `metadata.category`.

## Base catalog reference

All 33 bases are below. All run on `linux/amd64` and `linux/arm64`, default to `placement` unset (`docker` on the platform) except the two `range/*` bases which set `placement: kata`, and use `mode: "0400"` for their flag file. "Scaffold `--base`" is the value accepted by `hg challenge scaffold --base <value>` (32 values including `none`; `bot/xss-puppet` and `range/root` have no template). Every catalog base's image tag — including `bot/xss-puppet:latest` and `range/root:latest` — passes lint's final-`FROM` allowlist.

For a full `challenge.yaml` built from a base, run `hg bases describe <name>` to see every default field (`memoryMb`, `cpuMhz`, `health`, `ports`, `connection`).

### Web, language, pwn, and service bases

Default member is `web` for web/language bases and `app` for pwn/socat bases. Every row here has flag path `/app/flag.txt` and mode `"0400"`.

| Catalog base (`:latest`) | Scaffold `--base` | Default category | Ports (`name:container/proto`, all published) | Health | `player.connection` | Flag path and owner | Default `memoryMb` / `cpuMhz` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `base/web-nginx` | `web-nginx` | `web` | `http:80/tcp` | `http` 80 `/` | `{url}` | `/app/flag.txt`, `nginx:nginx` | 128 / 200 |
| `base/web-php-nginx` | `web-php-nginx` | `web` | `http:80/tcp` | `http` 80 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-php-apache` | `web-php-apache` | `web` | `http:80/tcp` | `http` 80 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-flask` | `web-flask` | `web` | `http:5000/tcp` | `http` 5000 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-fastapi` | `web-fastapi` | `web` | `http:8000/tcp` | `http` 8000 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-express` | `web-express` | `web` | `http:8000/tcp` | `http` 8000 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-sinatra` | `web-sinatra` | `web` | `http:4567/tcp` | `http` 4567 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/web-django` | `web-django` | `web` | `http:8000/tcp` | `http` 8000 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 384 / 500 |
| `base/web-uwsgi` | `web-uwsgi` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 256 / 400 |
| `base/web-openresty` | `web-openresty` | `web` | `http:80/tcp` | `http` 80 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 256 / 400 |
| `base/web-rails` | `web-rails` | `web` | `http:3000/tcp` | `http` 3000 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 512 / 500 |
| `base/web-tomcat` | `web-tomcat` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 768 / 1000 |
| `base/web-spring` | `web-spring` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 768 / 1000 |
| `base/web-native` | `web-native` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/java` | `java` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 512 / 500 |
| `base/python` | `python` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/nodejs` | `nodejs` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/ruby` | `ruby` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/php` | `php` | `web` | `http:8080/tcp` | `http` 8080 `/` | `{url}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/pwn-socat` | `pwn-socat` | `pwn` | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/pwn-xinetd` | `pwn-xinetd` | `pwn` | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/pwn-qemu` | `pwn-qemu` | `pwn` | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 256 / 400 |
| `base/pwn-qemu-system` | `pwn-qemu-system` | `pwn` | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 512 / 1000 |
| `base/python-socat` | `python-socat` | `misc` (local only) | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/nodejs-socat` | `nodejs-socat` | `misc` (local only) | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 128 / 200 |
| `base/python-gmpy2` | `python-gmpy2` | `crypto` | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 512 / 500 |
| `base/python-numpy` | `python-numpy` | `misc` (local only) | `tcp:5000/tcp` | `tcp` 5000 | `nc {host} {port}` | `/app/flag.txt`, `ctf:ctf` | 512 / 500 |

PHP versions: `base/php`, `base/web-php-nginx`, and `base/web-php-apache` list versions `8.4`, `8.3`, `8.2`, `8.1`, `7.4`, `7.2`, `7.1`, `7.0`, and `5.6` in the catalog. `hg challenge convert` selects `version` for PHP sources (see [Conversion](convert.md#php-and-runtime-versions)). If you point a Dockerfile's `ARG` at `base/php:7.4`, lint's `FROM` allowlist still matches it to `base/php`, and you should update `build.fromDigest` to the digest of `base/php:7.4`.

### Blockchain, bot, and range bases

| Catalog base | Scaffold `--base` | Default category | Runtime / placement | Member | Ports | Health | `player.connection` | Flag (path, owner, mode) | Resources (MB / MHz) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `base/eth` | `eth` | `blockchain` | `container` / docker | `chain` | `http:8080/tcp`, `rpc:8545/tcp` (both published) | `tcp` port 8545 | `{url}` | `/flag`, `ctf:ctf`, `0400` | 1024 / 1000 |
| `base/cairo` | `cairo` | `blockchain` | `container` / docker | `chain` | `http:8080/tcp`, `rpc:5050/tcp` (both published) | `tcp` port 5050 | `{url}` | `/flag`, `ctf:ctf`, `0400` | 1024 / 1000 |
| `base/solana` | `solana` | `blockchain` | `container` / docker | `chain` | `http:8080/tcp`, `rpc:8899/tcp` (both published) | `tcp` port 8899 | `{url}` | `/flag`, `ctf:ctf`, `0400` | 1024 / 1000 |
| `bot/xss-puppet` | no template | `web` | `container` / docker | `web` | `report:3000/tcp` (`publish: false`) | `tcp` port 3000 | `{url}` | `/app/flag.txt`, `ctf:ctf`, `0400` | 2048 / 500 |
| `range/root` | no template | `range` (local only) | `scenario` / `kata` | `box` | none | `ready-file` `/run/hg/ready` | `""` (empty) | `/flag`, `root:root`, `0400` | 256 / 500 |
| `range/debian` | `range/debian` | `range` (local only) | `scenario` / `kata` | `box` | `ssh:22/tcp` (published) | `ready-file` (port 22, `/run/hg/ready`) | `ssh -p {port} player@{host}` | `/flag`, `root:root`, `0400` | 256 / 500 |

Notes on special bases:

- **Blockchain bases** (`eth`, `cairo`, `solana`) expose an HTTP service on `8080` and a chain RPC port (`8545`, `5050`, or `8899`). Both ports are marked `publish: true`, health checks the TCP RPC port, and the flag lives at `/flag` rather than `/app/flag.txt`.
- **`bot/xss-puppet`** is an admin-bot sidecar image (`report` port 3000 not published to players). It is in the catalog and allowed as a digest-pinned sidecar in `services`, but has no scaffold template. Its default `connection` is `{url}` in the catalog, which only makes sense if you reference an `http`/`https` port on another service as `player.entry`.
- **`range/root`** has no scaffold template and no published ports. **`range/debian`** is the scaffoldable scenario base: `hg challenge scaffold --base range/debian` writes `hosts/box/Dockerfile` from template `range-debian`, `runtime: scenario`, `spawn: image`, `placement: kata`, a `box` member with SSH port 22, `ready-file` health at `/run/hg/ready`, `users` with a generated `player` password, and `/flag` owned by `root:root` mode `0400`. Scenario hosts must write `/run/hg/ready` when they are ready to serve players. On `scenario` members, `uid` values in `{33, 101, 102, 103, 104, 65533}` and `105..149` are reserved for base image accounts and rejected by lint.
