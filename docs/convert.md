---
title: Conversion
description: Convert existing challenges and contest repositories into HunterGround trees with reviewable JSON decisions.
order: 60
---

# Conversion

`hg` can convert existing CTF material into HunterGround challenge/contest trees. Conversion is a **review + decision** workflow: `hg` inspects the source, records findings, and asks for explicit decisions where it cannot safely guess (base image, port, flag path, packages, etc.).

Use the normal `hg challenge ...` commands for authoring from scratch; use conversion when importing existing material.

## Commands

| Command | Purpose |
| --- | --- |
| `hg challenge convert [source] [flags]` | Convert one challenge source into a HunterGround challenge tree. |
| `hg contest convert [source] [flags]` | Convert a contest/repository source into a contest workspace/tree and per-challenge runs. |

Both commands print a single JSON object to stdout and exit with a structured status (see [Exit codes and JSON status](#exit-codes-and-json-status)).

## Sources

`<source>` can be:

- a local directory (or `.` for current directory)
- a git URL (`https://...`, `ssh://...`, `git@...`, or a local path passed as a git source when used with git-source semantics supported by the converter)
- a `.tar` / `.zip` archive

Useful source flags:

| Flag | Meaning |
| --- | --- |
| `--ref <ref>` | Git ref to fetch/checkout for a git source. |
| `--subdir <path>` | Subdirectory inside the source to convert (useful for mono-repos). |
| `--resume` | Resume an existing convert workspace by `--id` (takes no source). |
| `--id <name>` | Conversion run name/workspace id. Required to start a new run; also required with `--resume` and `--release`. |
| `--dest <dir>` | Destination root. For a challenge conversion, copies/writes the converted tree into a contest/challenge destination (behavior depends on scope; see below). Must be safe (not inside the toolkit repo / not an unsafe existing tree). |
| `--contest <id>` | Contest id/slug context for challenge conversion. Required when starting a challenge conversion with `--dest`. |
| `--beside` | Place workspace beside the source (mutually exclusive with `--state`; only valid for local source-dir workflows). |
| `--state <dir>` | Override convert state/workspace root (mutually exclusive with `--beside`). |
| `--force` | Overwrite/replace an existing snapshot or generated services when the converter needs to redo generation. |
| `--dry-run` | Inspect and report without writing generated output. |
| `--keep-going` | Continue past some per-item failures in contest conversion where supported. |
| `--decision <file.json>` | Apply a decision JSON file (or use the generated `decision.draft.json` conventions when resuming). |
| `--auto` | Accept safe/default automated decisions where the converter allows it (still may stop on ambiguous findings). |
| `--release` | Finalize a completed conversion workspace (requires `--id`; for contest/challenge release flows requires destination context as applicable). |

> Exact flag availability is command-specific (`challenge convert` vs `contest convert`); run `hg challenge convert --help` / `hg contest convert --help` or see [CLI reference](cli.md).

## Exit codes and JSON status

Conversion commands emit one JSON object on stdout.

| Exit code | Meaning | Typical `status` |
| --- | --- | --- |
| `0` | Completed / ready for next deterministic step | `ok` |
| `1` | Conversion failed | `error` |
| `2` | Needs review/decisions (or blocked by unresolved findings) | `review` |

Common JSON fields include `status`, `scope` (`challenge` or `contest`), workspace/run identifiers, `next` commands, and finding/decision details. When a decision is needed, the converter writes a draft decision file under the convert workspace and points to it in JSON/stdout guidance.

## Workspace layout and resume

The converter stores state under a convert workspace (not in `challenge.yaml`). Typical locations:

- default state root: `$HG_STATE_HOME/convert` or `$XDG_STATE_HOME/hg/convert` or `~/.local/state/hg/convert`
- per-run workspace: `<state>/contests/<id>/` for contest scope or `<state>/<id>/` for challenge scope (contains the run state and staged tree/snapshot as needed)
- when using `--dest` with challenge conversion, the run workspace may live under the destination challenge tree (for example `<dest>/<id>/.hg/convert`); `--dest` wins over `--beside`/`--state`

Resume flow:

```sh
hg challenge convert ./upstream --id web-login
# inspect output / decision draft
hg challenge convert --resume --id web-login --decision /path/to/decision.json
```

`--resume` continues the named workspace. `--decision` supplies answers for findings. Omitted `--decision` on resume may read the workspace draft decision file (`decision.draft.json`) when present; empty string / `null` values are not treated as real answers. A decision file is not merged blindly over old answers except through the converter's decision application rules.

## Findings and decisions

When conversion cannot make a safe choice, it emits findings with codes and asks for decisions. Common dispositions include:

- `choose` — pick one of the offered options.
- `map` — provide a mapping/value (for example package name mapping, port mapping, or explicit field value).
- `note` — informational; no blocking value required.
- `stop` — conversion cannot proceed safely for that path.

Decision keys are limited to an allowlisted set (converter `ALLOWED_DECISION_KEYS`, e.g. fields like `base`, `builder`, `category`, `description`, `entry`, `flag`, `handout`, `install`, `packages`, `platform`, `player`, `sidecars`, `slug`, `solver`, `title`, `version`, `author`, `candidate`; contest-scope decisions may include contest window/type/participation/challenges). Unknown keys (such as `entrypoint`, `from`, `user`) are rejected.

Typical decision shapes:

```json
{
  "decisions": {
    "base": "base/web-flask",
    "port": 5000,
    "flag": {
      "path": "/app/flag.txt",
      "mode": "0400",
      "owner": "ctf:ctf"
    },
    "packages": ["python3-pip"]
  }
}
```

`packages` is a list (use `[]` for “no packages needed”). Some package mappings suggest distro/base equivalents (for example Alpine `build-base` -> Debian/Ubuntu `build-essential`, `openssl-dev` -> `libssl-dev`, `py3-*` -> `python3-*`) but the converter may still ask you to confirm.

`install` decisions describe how dependencies should be installed (supported types include `pip`, `npm`, `composer`, `apt` depending on context).

`sidecars` decisions must identify images precisely (for example `name@sha256:<64hex>` or an object with name/digest/image@digest as required by the converter).

## What conversion generates

For challenge conversion, the converter creates/updates a normal HunterGround challenge tree:

- `challenge.yaml` (regenerated from decisions/snapshot)
- `services/<name>/Dockerfile` (or host layout for scenario-style outputs when applicable)
- `private/solve.sh` and `private/writeup.md` when available/selected by conversion result
- `.hg/convert/` workspace metadata/state (until released)

Generated Dockerfiles are normalized for HunterGround base contracts:

- upstream runtime `FROM` is mapped to an allowed `base/...` image
- original `RUN`/`USER`/`CMD`/runtime setup is translated into the generated Dockerfile/build layout as needed
- final stage should not set `USER`/`ENTRYPOINT` for catalog-base contract (the base entrypoint handles `FLAGS`/`USERS`)
- build stages may use `COPY --from=build ...`

Solver/writeup outcomes reported by conversion:

- `solver`: `upstream`, `stub`, or absent (do not use `stub` unless the decision/output explicitly requests it)
- `writeup`: `copied` or `absent`

Always replace stubs and verify the converted challenge.

## Porting after decisions

After you answer decisions and resume:

- changes to `base`, `packages`, `install`, `entry`, `builder`, or `version` may require regenerating `services/` and re-porting build/runtime files
- unchanged answers can preserve existing ported files (including an existing `private/solve.sh` / `writeup.md`)
- `challenge.yaml` is regenerated

For static/file handout conversions, a `source: staging` handout may be represented in manifest metadata but local upload commands only upload `source: build` files from `dist/` (see [Publishing](publishing.md#handouts-and-material-uploads)).

## Verify and release

After conversion produces a runnable tree:

```sh
cd <converted-challenge>
hg challenge lint --strict
hg challenge build
hg challenge verify
```

When satisfied, release the conversion workspace (removes `.hg/convert` state and keeps the final tree; keeps `.hg/run.json` only if present as local run state):

```sh
hg challenge convert --release --id <id> --dest <dest>
```

(`--release` requires the conversion id and the correct destination context for the run.)

## Contest conversion

`hg contest convert` converts contest/repo sources. It can create/populate a contest workspace and per-challenge conversion runs.

Useful flags include `--contest`, `--id`, `--type` (default `open`), `--starts-at` / `--ends-at` (defaults may be generated, e.g. tomorrow 00:00 local start / +7 days end), `--title`, `--dest`, `--resume`, `--decision`, `--auto`, and `--keep-going`.

Contest-scope decisions can include contest metadata/window and per-challenge mapping keys (`contest`, `title`, `type`, `startsAt`, `endsAt`, `description`, `participation`, `challenges`, etc.) when the converter asks.

After contest conversion, review generated child challenges, run `hg challenge verify` in each, then use [contest commands](contests.md) (`lint`, `challenges`, `deploy`).

## PHP and runtime versions

When converting older web stacks, pick a base image whose runtime matches the challenge code instead of forcing the code onto a mismatched default.

Examples:

- PHP 5.x / legacy Laravel 5 / old CakePHP apps often need an older PHP base (for example `base/php:5.6` / `base/php:7.x` family, depending on the code) rather than `base/web-php`'s default modern runtime.
- Python 2 / old Node / old Ruby challenges should use a matching versioned base when available.

If the exact base is not in the catalog, do not invent a catalog name. Use the closest supported base and record the required adaptation in decisions/conversion notes, or stop with a finding when the runtime cannot be represented safely.

After changing a Dockerfile base tag, make sure `build.fromDigest` matches that tag's manifest-list digest and re-run `hg challenge build` / `hg challenge verify`. See [Bases and builders](bases.md).

## See also

- [Conversion walkthrough](examples/convert.md)
- [Manifest reference](manifest.md)
- [Testing](testing.md)
- [CLI reference](cli.md)
