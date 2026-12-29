---
title: Publishing
description: Build and push images to registries, register challenges on the platform, upload handouts, and deploy contest trees.
order: 50
---

# Publishing

Publishing has three parts that are intentionally separate:

1. **Build and publish images** (locally with `hg images push`, or in GitHub Actions on GHCR) so `challenge.yaml` records a real registry digest.
2. **Register or update the challenge on the platform** with `hg challenge push` (metadata, flag mode, and the pullable image reference). `hg challenge push` never uploads Docker image layers itself.
3. **Upload player handouts** with `hg challenge material` or as part of `hg challenge push`.

For contests, `hg contest deploy` runs the push+material+link sequence for every child challenge and then creates/updates/publishes the contest record. See [Contests](contests.md).

## Authentication

Platform commands (`hg challenge push`, `hg challenge material`, `hg contest create/add-challenge/publish/deploy`) require a configured `hg` profile and credentials. Log in first:

```sh
hg login --email you@example.com
# or, for a fine-grained admin API token:
hg login --token
hg whoami
```

Docker Hub / GHCR pushes use your local Docker credentials (`docker login ...`) — `hg` never runs `docker login` and never stores registry passwords. See [Getting started](getting-started.md#log-in-to-the-platform).

## Challenge images (`hg images`)

These commands operate on a challenge tree (`--path`, default current directory) and only on **built** members. Static challenges have no images. `spawn: compose` challenges are not published by `hg images push` (use `hg challenge push --image ...` with a digest-pinned compose `service.image`).

### `hg images list` / `hg images ls`

```sh
hg images list --path .        # table
hg images list --path . --json # JSON array
```

Prints one row per built member:

| Field | Meaning |
| --- | --- |
| `member` | Member name in the manifest. |
| `local` (`LOCAL`) | Local build tag `<image.name>:local`. The table dims it when the tag is not present locally. |
| `reference` (`REFERENCE`) | Pinned published reference `<image.registry>@<image.digest>` when both are present in `challenge.yaml`; otherwise `-` / `null`. |

`--json` prints `[{"member","local","present","reference"}, ...]`.

### `hg images push`

```sh
hg challenge build --path .
hg login-docker-hub               # or: docker login
hg images push --path . --namespace your-dockerhub-user
```

What it does (in order):

1. Reads `challenge.yaml` and refuses `runtime: static` (`a static challenge has no image to push`) or `spawn: compose` (`spawn compose is not published by hg images push; pass --image to hg challenge push`).
2. Resolves the registry namespace from `--namespace` or the `HG_REGISTRY` environment variable (a Docker Hub user or org matching `^[a-z0-9][a-z0-9._-]*$`). Missing/invalid namespace fails before any Docker command.
3. Requires `metadata.version` to be a valid Docker tag (`^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$`).
4. Checks that every built member's local image `<image.name>:local` exists (`docker image inspect`). If any is missing it fails with `... is not present; run hg challenge build` and does not edit the manifest.
5. For each built member, tags `<image.name>:local` as `<namespace>/<logical-with-slashes-replaced-by-dashes>:<version>` (for example `challenges/web/web-note-01` → `xathrya/challenges-web-web-note-01:1`), runs `docker push`, then reads `RepoDigests` from `docker image inspect` to find the pushed registry digest (`sha256:...`).
6. Only after **all** pushes and digests succeed does it edit `challenge.yaml`, inserting/updating `image.registry` (repository, no tag) and `image.digest` under each built member's `image:` block.

Notes:

- `hg images push` never logs in to Docker and never stores registry credentials.
- The manifest is edited only after every push has a registry digest; a failed push/tag/inspect leaves `challenge.yaml` unchanged.
- `registry` and `digest` pins recorded by `hg images push` are the inputs `hg challenge push` uses to compute the platform's pull reference (`image.registry@image.digest`). Run `hg images push` before `hg challenge push` unless you pass `--image`.
- Re-running with a new `metadata.version` publishes a new tag and rewrites the digest pins.

## GitHub Actions image publishing (GHCR)

`hg challenge scaffold` and `hg contest scaffold` write `.github/workflows/build.yaml` by default (pass `--no-ci` to skip). The workflows:

- Trigger on `push` to `main` and on `workflow_dispatch`.
- Skip when the actor is `github-actions[bot]` (prevents loops on the pin-commit push).
- Run on `ubuntu-24.04` with `permissions: contents: write, packages: write`.
- Check out the repo, install Python 3.11 and the `hg` toolkit from the `hunterground/hg-toolkit` GitHub repository, log in to GHCR with `docker/login-action` using `GITHUB_TOKEN`.
- Pull only the catalog base/builder images referenced by the challenge Dockerfiles (resolved through the catalog), then run `hg challenge build --path .` (or for contests, loop over every immediate child dir that contains `challenge.yaml` and build each).
- Tag and push each built `:local` image to `ghcr.io/<owner-lowercased>/<repo>/<flattened-logical>:<metadata.version>`.
- Resolve the pushed manifest digest with `docker buildx imagetools inspect --format '{{.Manifest.Digest}}'` (falling back to `RepoDigests`), then write `image.registry` and `image.digest` into `challenge.yaml` (in place, via a small embedded Python script).
- Commit changed `challenge.yaml` pin files back to `main` with message `Pin GHCR digests [skip ci]` and push.

Important CI behavior:

- CI builds and pushes images; it does **not** run `hg challenge verify` / `hg challenge solve` and does not register records on the HunterGround platform. Run `hg challenge verify` locally before pushing to `main`.
- After CI commits pins, run `git pull` before `hg challenge push` / `hg contest deploy` so your local manifest contains the pinned `image.registry` and `image.digest`.
- The workflow pins use the GHCR owner/repo path (`ghcr.io/<owner>/<repo>/<flattened-logical>`). If you publish to Docker Hub with `hg images push` instead, that writes your Docker Hub namespace pins locally.

## Register a challenge (`hg challenge push`)

```sh
hg login --email you@example.com
hg challenge push --path .                  # create draft / update, upload handout if present
hg challenge push --path . --publish        # also set platform status to published
hg challenge push --path . --image registry.example/challenges/web/xss@sha256:...
hg challenge push --path . --difficulty 6
hg challenge push --path . --file dist/handout.zip
```

`hg challenge push` creates or updates the platform challenge record (admin API) and then uploads the handout if one is available (or `--file` is given). It **does not push Docker image layers**.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--path` | `.` | Challenge root (directory containing `challenge.yaml`, or path to it). |
| `--image` | unset | Registry reference the orchestrator can pull. Used as the image override (must not be a `:local` tag). |
| `--difficulty` | `metadata.difficulty` | Platform difficulty 1–10. `easy`/`medium`/`hard` in the manifest map to 3/6/9; integers pass through (must be 1–10). |
| `--publish` | off | Sets `status: "published"` on the request. Omitted status means: draft on create, keep existing status on update (so a deploy/push does not accidentally unpublish or publish early). |
| `--file` | unset | Handout file to upload instead of packaging `spec.files` from `dist/`. |

Behavior details:

- **Create vs update:** looks up the challenge by slug (`metadata.id`) via `GET /api/v1/admin/challenges/<slug>`. Missing → `POST` create; found → `PUT` update. The command prints `created <slug> <status>` or `updated <slug> <status>`.
- **Slug and identity:** platform slug is `metadata.id`. `category` must be one of the platform categories (`web`, `reversing`, `pwn`, `forensic`, `crypto`, `osint`, `mobile`, `blockchain`); local catalog categories like `misc` or `range` are rejected (`category 'range' is not on the platform ...`).
- **Body fields:** sends slug, title, description, category, difficulty, `requires_instance` (`true` for `container`/`scenario`, `false` for `static`), and `tags` from `spec.topics` (non-empty strings only). It omits `status` unless `--publish` is passed.
- **Flags (platform stores one flag):**
  - Exactly one `spec.flags` entry is required for push (`the platform stores one flag; this challenge has N`).
  - `regex` is rejected (`the platform does not accept regex flags`).
  - `static` flag is allowed only on non-instance challenges (`static` runtime). Push sends `flag` content and `flag_mode: "static"`.
  - `dynamic` flag is allowed only on instance challenges and sends `flag_mode: "dynamic"` plus `flag_template` `<format>{%random%}` (`flag`/`hg`/`ctf`, default `flag`).
- **Instance image resolution (container/scenario):** computes `docker_image`, `container_port`, and `protocol` from `player.entry` and member ports/health:

  #### Player entry and protocol
  - `--image` override (trimmed) is used if present and must be a registry reference (must contain `/` or `@`; a bare name is rejected) and must not use a `:local` tag.
  - Otherwise uses `image.registry@image.digest` when `registry` is present (and `digest` must be `sha256:<64 hex>`).
  - Otherwise uses `<image.name without tag>@<image.digest>` when both are present.
  - Otherwise accepts a digest-pinned `image.name` (`name@sha256:...`) as-is.
  - If nothing usable is present: `run hg images push before publishing, or pass --image with a registry reference`.
  - Static challenges refuse `--image` (`a static challenge has no image to push`).
  - `protocol` is `http` when the entry port resolves to HTTP (`health.type` is `http`, or the connection template contains `{url}`); otherwise `tcp`. A UDP entry port is refused (`player entry port is udp; the platform only accepts http or tcp`).
  - For `spawn: compose`, the entry must reference a compose service port label (`hg.port.<port>`) that is also published in `ports:`. The image reference comes from `--image` or the service's digest-pinned `image` (`registry_image` with `digest=None`).
- **Hints:** if `spec.hints` is **present**, push validates it (max 4 hints, each item a mapping with non-empty `content`) and then **deletes all existing platform hints and recreates them** in manifest order (`position` 1-based) — this resets hint unlocks. If `spec.hints` is absent, existing platform hints are left untouched.
- **Existing record preservation:** on update, `push` preserves server-side `review_factor` (when non-zero), `is_legacy` (when true), existing `tags` when the request omits tags, and existing `writeup` when the local push would not send one.
- **Writeup:** `private/writeup.md` is sent as `writeup` only when the file exists and is not exactly the scaffold stub.
- **Handout upload:** after the record is created/updated, `push` tries to upload a handout (see below). If upload fails after a successful create/update, the command raises `ToolError("<challenge-dir>: challenge record <created|updated>; <upload error>")` — the record exists, but the handout may not.

## Handouts and material uploads

`hg challenge material` uploads the player handout for a challenge that is already on the platform. `hg challenge push` performs the same upload step automatically when a handout is available.

```sh
hg challenge material --path .
hg challenge material --path . --file dist/handout.zip
```

Rules:

- The challenge must already exist on the platform (`challenge is not on the platform; run hg challenge push first`).
- Without `--file`, `hg` reads `spec.files` and uploads only entries with `source: build` from `dist/<name>`. If there are no `spec.files` and no `--file`, `hg challenge push` skips the upload; `hg challenge material` fails with `no spec.files to upload; pass --file`.
- `source: staging` entries are refused by this command (`source: staging lives in the player bucket; this command only uploads source: build files from dist/`).
- A single build file is uploaded as-is with content type `application/octet-stream`. Multiple build files are zipped into a temporary `<slug>-handout.zip` (`application/zip`, deflated) and uploaded as that archive.
- `--file` overrides the manifest: the file is uploaded as-is. Name ending with `.zip` (case-insensitive) uses `application/zip`, otherwise `application/octet-stream`.
- Empty files are rejected (`handout is empty`).
- Maximum sizes: 25 MiB (`MAX_UPLOAD_BYTES`) for the single-request multipart upload path; larger files up to 10 GiB (`MAX_LARGE_BYTES`) use a signed multipart upload flow. Files above 10 GiB are rejected.
- Large uploads (`> 25 MiB`): `hg` opens an upload session (`POST .../attachment/uploads`), uploads each part to a presigned URL (`PUT`) with up to 4 attempts per part and backoff, reports `uploaded part X/Y` to stderr, completes the upload (`POST .../complete`), and aborts the upload (`DELETE`) on failure. The part size comes from the server response; `hg` validates the server's `part_count`.
- Attachment filenames must not contain `"`, CR, or LF.
- `dist/` handout files must exist locally (`missing dist/<name>`). Build them with `hg challenge build`.

## Contest deploy (`hg contest deploy`)

See [Contests](contests.md#deploy-hg-contest-deploy) for the full contest deployment model. Summary: `deploy` requires every instance child challenge to be publishable (image reference resolvable), upserts the contest record, pushes every child challenge record (without forcing publish), uploads each handout, links challenges with points/sort order, and publishes the contest only when `contest.yaml` has `spec.visibility: published`.
