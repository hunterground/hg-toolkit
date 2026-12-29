---
title: Contests
description: Contest manifest schema, type/participation rules, challenge discovery and ordering, and every hg contest command.
order: 55
---

# Contests

A contest is a directory containing `contest.yaml` plus one subdirectory per challenge (each with its own `challenge.yaml`). `hg contest` lints the contest manifest and each child challenge, previews discovery/order/points, creates contest records on the platform, links existing challenges, and deploys a whole contest tree.

## Contest manifest (`contest.yaml`)

Schema: `src/hg/schema/contest-v1.json` (Draft 2020-12), root `additionalProperties: false`.

```yaml
apiVersion: hg.contest/v1
kind: Contest
metadata:
  id: spring-2026
  title: Spring 2026
  description: Replace this description.
  # rules: Optional markdown/text rules shown on the platform.
  type: open
  # participation: individual   # optional; default depends on type
spec:
  startsAt: "2026-04-01T00:00:00Z"
  endsAt: "2026-04-03T00:00:00Z"
  visibility: draft
  # challenges:
  #   - path: web-note-01
  #     points: 150
  #     sortOrder: 0
  #     state: hidden
```

### `metadata`

| Field | Required | Constraint / meaning |
| --- | --- | --- |
| `id` | yes | Contest slug. Pattern `^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$`, 3–64 chars. |
| `title` | yes | Non-empty string. |
| `description` | yes | Non-empty string (schema requires it; scaffold defaults to `"Replace this description."`). |
| `rules` | no | String (may be empty when present in schema? schema says `type: string`; lint/body mapping passes through string). |
| `type` | yes | One of `open`, `mini-open`, `public-competition`, `private-competition`, `hiring-test`. |
| `participation` | no | `individual` or `team`. Default and allowed values depend on `type` (see below). |

### `spec`

| Field | Required | Constraint / meaning |
| --- | --- | --- |
| `startsAt` | yes | RFC 3339 datetime string with timezone (for example `2026-04-01T00:00:00Z`). A value without timezone is rejected. |
| `endsAt` | yes | RFC 3339 datetime with timezone. Must be after `startsAt`. |
| `visibility` | yes | `draft` or `published`. Controls whether `hg contest deploy` publishes the contest record after linking challenges. |
| `challenges` | no | Array of challenge entries (see below). Missing/empty means "discover children, default order/points/state". |

### Challenge entries (`spec.challenges[]`)

Each entry is an object with `additionalProperties: false`:

| Field | Required | Meaning |
| --- | --- | --- |
| `path` | yes | Child directory name containing `challenge.yaml` (relative contest child). Must exist among discovered child challenge dirs. A listed path that has no `challenge.yaml` fails lint/deploy (`spec.challenges path '<path>' has no challenge.yaml`). Duplicate paths are rejected. |
| `points` | no | Integer >= 0. Overrides the challenge's `metadata.value`. When omitted, defaults to the child challenge's `metadata.value` (or `0` if that value is missing/not an int). |
| `sortOrder` | no | Integer >= 0. When omitted, the discovered/list order index is used. |
| `state` | no | `visible` or `hidden` (default `hidden`). This is a local preview state in the contest manifest; it is not sent to the platform as challenge visibility and is not a publish switch. |

## Contest types and participation

Types are defined in `src/hg/schema/contest-types.yaml` and resolved by both lint and platform mapping:

| Type | Platform kind | Mode | Allowed participation | Default participation |
| --- | --- | --- | --- | --- |
| `open` | `open` | `jeopardy` | `individual` only | `individual` |
| `mini-open` | `mini_open` | `jeopardy` | `individual` only | `individual` |
| `public-competition` | `public` | `jeopardy` | `individual`, `team` | `individual` |
| `private-competition` | `private` | `jeopardy` | `individual`, `team` | `individual` |
| `hiring-test` | `hiring_test` | `jeopardy` | `individual`, `team` | `individual` |

If `metadata.participation` is omitted, the default is used. An explicit participation that is not allowed for the type fails lint (`contest type '...' does not allow participation ...`).

## Discovery and ordering

`hg` discovers contest challenges as **immediate child directories** of the contest root whose name-sorted entries contain `challenge.yaml` (`_discovered` uses `root.iterdir()` children only, not recursive descent).

Ordering/overrides (`discover_challenges`):

- Every listed `spec.challenges[].path` must correspond to a discovered child with `challenge.yaml`.
- Final order is: listed entries first, in the order they appear in `spec.challenges`, then any remaining discovered child directories in name-sorted order.
- For each entry, `points` defaults to child `metadata.value` when omitted; `sortOrder` defaults to the entry's position in the final ordered list; `state` defaults to `hidden`.
- A child with invalid/missing `metadata.id` or invalid points/sortOrder/state fails discovery.

## Commands

### Scaffold (`hg contest scaffold` / `hg contest new`)

```sh
hg contest scaffold \
  --id spring-2026 \
  --title "Spring 2026" \
  --type open \
  --starts-at 2026-04-01T00:00:00Z \
  --ends-at 2026-04-03T00:00:00Z \
  --dest ../spring-2026
```

Required: `--id`, `--type`, `--starts-at`, `--ends-at`, `--dest`. Optional: `--title` (defaults to `--id`), `--description` (default empty string in flag, scaffold writes `Replace this description.` when description is empty), `--rules` (default empty; omitted from metadata when empty), `--participation` (must be allowed by type), `--no-ci`.

Scaffold validates the id (`ID_RE`, 3–64 slug), type/participation, and the contest window (RFC 3339 + end after start). It creates `contest.yaml`, `.gitignore` (`dist/\n.hg/\n`), `README.md` (contest README), and `.github/workflows/build.yaml` unless `--no-ci`. It refuses a destination inside the `hg-toolkit` repo or an existing non-empty destination (same `ensure_new_dir` rule as challenge scaffold).

### Lint (`hg contest lint`)

```sh
hg contest lint --path .
hg contest lint --path . --strict
```

Loads `contest.yaml`, validates it against the contest schema, resolves type/participation, validates the contest window/body mapping, discovers child challenges, and lints each child with `hg` challenge lint rules. It fails when no child challenge directories are found (`no challenge directories found; add one with a challenge.yaml`). `--strict` applies strict challenge lint to every child.

On error, prints all errors joined by newlines and exits non-zero (`ToolError`). On success prints `lint passed`.

### Digest (`hg contest digest`)

```sh
hg contest digest --path .
```

Prints the canonical manifest digest (`sha256:...`) of `contest.yaml` (same canonical JSON digesting as challenge manifests). It resolves the contest root but does not run full lint.

### List challenges (`hg contest challenges`)

```sh
hg contest challenges --path .
hg contest challenges --path . --json
```

Runs contest lint/discovery and prints a table (`ORDER`, `CHALLENGE`, `POINTS`, `STATE`, `PATH`) or JSON array of `{sort_order, slug, points, state, path}`. Fails if the contest does not lint cleanly.

### Create contest record (`hg contest create`)

Creates a **draft** contest on the platform via admin API. This command does not read `contest.yaml`; it takes explicit flags:

Required: `--slug`, `--title`, `--starts-at`, `--ends-at`, `--type`. Optional: `--description`, `--rules`, `--participation`.

It validates type/participation and RFC 3339 window, then POSTs `/api/v1/admin/contests` with `published: false` and prints `created <slug> draft`.

### Add/link a challenge (`hg contest add-challenge` / `hg contest add`)

```sh
hg contest add-challenge <contest-slug> <challenge-slug> --points 250
hg contest add-challenge <contest-slug> <challenge-slug> --path ../web-01 --sort-order 1
```

Links an **existing** platform challenge to an existing contest (no push, no handout upload). It resolves the challenge by slug (`GET /api/v1/admin/challenges/<slug>`) and links by challenge id (`PUT /api/v1/admin/contests/<contest>/challenges`).

- `--path` (optional): local challenge tree used only to default points from `metadata.value`.
- `--points`: required when `--path` is omitted; when `--path` is given and `--points` omitted, defaults to `metadata.value`.
- `--sort-order`: defaults to `0`.

The target challenge must already exist on the platform (`run 'hg challenge push' first`).

### Publish contest (`hg contest publish`)

```sh
hg contest publish <contest-slug>
```

Calls `POST /api/v1/admin/contests/<slug>/publish` and prints `published <slug>`.

### Deploy (`hg contest deploy`)

```sh
hg contest deploy --path .
```

Deploy reads `contest.yaml` from the contest root and performs the full publish/link flow:

1. **Validates image publishability first** (`require_published_images`): for every discovered child whose `spec.runtime` is `container` or `scenario`, resolves the entry image reference (`_entry_instance`) and fails early if the image reference cannot be computed (for example missing digest/registry and no `--image` path — because deploy has no `--image` override, published image pins must already be present in each manifest or digest-pinned image refs must be usable).
2. **Upserts contest record** (`upsert_contest`): maps manifest to platform body via `contest_body` (includes `published: spec.visibility == "published"`). Creates contest when missing, otherwise updates (`PUT`) while preserving server-owned fields: `freeze_minutes`, `register_by`, `requires_approval`, `team_size_max`, `invite_ttl_minutes`, `allow_late_join`.
3. **Pushes and links each discovered child challenge** in discovered order:
   - `push_challenge(client, entry.root)` — record create/update only (no `publish=True`), so child challenge catalogue status is not forced to published by deploy.
   - `upload_handout(client, entry.root)` when a handout is available.
   - `link_challenge(...)` with the entry's `points` and `sort_order`. A public competition can reject linking a challenge that is already published (server-side rule surfaced as API error).
4. **Publishes contest** only when `contest_body(... )["published"]` is true (`spec.visibility: published`). Draft contests are deployed/updated but not published.

Output lines report contest `created`/`updated`, each linked challenge (`linked <challenge> to <contest> (<points> points)`), uploaded handouts, and `published <contest>` when published.

## Common notes

- Contest/challenge slugs use the same slug shape as challenges (`^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$`, 3–64 chars).
- `contest.yaml` `spec.challenges[].state` is local metadata for preview/organization; platform visibility is controlled by challenge status and contest publish state, not by this field.
- `hg contest deploy` does not run `hg challenge verify` and does not build/push Docker images. Build/push images and run `verify` before deploy.

## See also

- [Author a contest](examples/contest.md)
- [Publishing](publishing.md)
- [Manifest reference](manifest.md)
- [CLI reference](cli.md)
