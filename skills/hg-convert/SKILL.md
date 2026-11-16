---
name: hg-convert
description: Convert one existing CTF challenge into HunterGround format. Use when the user asks to convert or port an individual challenge from a directory, Git repository, or archive. 

Answer exit 2 when the destination has no AGENTS.md yet. When AGENTS.md is in the destination, stop and let that file continue.
---

# Convert one challenge

Drive `hg` from a shell. This skill handles the initial conversion and decision phase for one existing challenge. It does not own the remaining application porting work after the generated `AGENTS.md` takes over, or solver and writeup authoring.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

## Start a conversion

Infer the source, challenge ID, and any optional author, contest, and destination details from what the user supplied. Ask for missing information only when it is required for the requested workflow.

Do not invent an author or destination.

`--dest` is optional. Without it, the conversion stays in its workspace. When `--dest` is supplied, it must be an existing contest directory containing `contest.yaml`, and `--contest` must identify that contest.

The source can be a local directory, Git URL, or archive.

```sh
hg challenge convert <source> --id <slug> --author "<name>" --auto
```

To place the converted challenge into an existing contest tree:

```sh
hg challenge convert <source> --id <slug> \
  --author "<name>" \
  --contest <contest-id> \
  --dest <contest-directory> --auto
```

The command creates a conversion workspace for the source snapshot, inventory, plan, and decisions. By default, workspaces are stored under the hg conversion state directory. Use `--state` to select another state directory or `--beside` to keep the workspace beside a local source directory. Do not use `--state` and `--beside` together.

Use `--ref` to select a Git reference and `--subdir` to select a challenge directory within a repository. Do not guess a reference or subdirectory when the source is ambiguous.

`--auto` applies safe defaults to findings that can be resolved without human judgment. It does not mean that all findings will be accepted automatically. Review the remaining findings and resolve them explicitly.

`--force` permits replacing existing conversion output. Do not use it merely to bypass an error or overwrite existing challenge work.

## Review conversion findings

The command prints a JSON result. Read the complete result, especially `status`, `path`, `findings`, and `decision`.

Exit codes:

- `0`: conversion decisions were accepted and the challenge tree was generated.
- `1`: command or decision error. Inspect the message, correct the cause, and retry.
- `2`: review required. Inspect the findings and prepare decisions.

Use the finding metadata to determine how each issue should be handled:

| Disposition | Meaning | Agent action |
|---|---|---|
| `choose` | A decision must select from available choices | Select a value from `choices` |
| `map` | A value must be supplied and validated | Provide a value matching the expected schema |
| `note` | Informational; no decision required | Leave unchanged |
| `stop` | Cannot be safely resolved through a decision | Stop and report the blocker |

Never invent a decision to close a `stop` finding. Do not remove evidence, fabricate package mappings, or bypass authoritative toolkit validation.

### Decision and resume loop

For exit code `2`:

1. Read every finding and its disposition.
2. Stop if any finding has disposition `stop`. Report it; do not attempt to override it.
3. For `choose`, select only a value listed in `choices`.
4. For `map`, provide a value that satisfies the expected schema.
5. Leave `note` findings unchanged.
6. Write the decisions to a JSON file and resume the conversion.

For example:

```sh
hg challenge convert --resume --id <slug> --decision decision.draft.json
```

Repeat when a subsequent run produces new actionable findings. The conversion allows at most five resumes. If the same finding code remainis unresolved after resume, stop and report the last JSON result. Do not keep retrying the same decision.

A decision file contains only supported decision keys. Do not add arbitrary fields or attempt to override toolkit policy.

## Decision guidance

### Base selection

Use the conversion plan, source snapshot, dependency files, and finding evidence to identify an appropriate HunterGround base.

For `multiple-bases`, inspect the evidence for every candidate:

- Prefer a candidate supported by an actual dependency file over candidates supported only by prose.
- If exactly one candidate has dependency evidence and all others have only prose evidence, it may be selected automatically.
- Treat source, image, and binary evidence as meaningful signals. Do not discard them to force a selection.
- If the evidence does not establish a clear candidate, leave it for review.

For `no-base`, inspect the snapshot to understand the challenge's actual stack and requirements before searching the base library:

```sh
hg bases search <query>
```

Use a query informed by the challenge's actual runtime, language, and services. Do not select a base merely because its name looks similar.

### Runtime and builder selection

Inspect the source configuration, dependency files, and runtime requirements before selecting a version or builder.

- Respect explicit version constraints where available.
- Do not assume `latest` is equivalent to a pinned release.
- Do not invent unpublished base tags or builder names.
- If the source requires an unsupported runtime, stop and report it.
- Keep build-time dependencies separate from runtime dependencies.

### Alpine package mapping

When the conversion reports `alpine-packages`, inspect the relevant Dockerfile commands, dependency files, and package usage in the source snapshot.

Use the finding's `suggestions` as hints, not authoritative mappings.

- Exclude packages already provided by the selected base (`provided`).
- Use known Debian equivalents where the mapping is clear.
- Inspect package purpose and usage before selecting an equivalent.
- Leave unmapped or ambiguous packages for review.
- Do not blindly translate every `apk add` argument into an `apt-get install` argument.
- If the package installation command is opaque and cannot be safely rewritten, stop and report the blocker.

### Candidate and challenge selection

When multiple challenge candidates are detected, inspect their contents and choose the candidate that corresponds to the requested challenge.

Do not combine unrelated challenge directories into one challenge. If the source contains multiple independent challenges, recommend separate conversions or the contest-conversion workflow.

### Handouts

Inspect the available handout sets and select the correct player-facing materials.

Do not include solution files, author-only materials, or unintended source files in player handouts. If the correct handout set cannot be established, request clarification.

### Solver handling

Conversion may detect an upstream solver, but this does not mean solver authoring is part of this skill.

Use the supported solver decision values:

- `upstream`: retain a solver found in the source.
- `stub`: use the generated solver stub.

Do not write or repair a solver as part of the conversion decision phase. Solver and writeup work is handled separately by `hg-solve`, when requested.

## After the command

When the generated destination contains `AGENTS.md`, stop this skill's workflow and follow the instructions in that file.

Do not independently continue the port, reinterpret conversion decisions, or start solver/writeup work. The generated instructions own the remaining conversion and porting process.

If no destination was supplied, the generated challenge tree and conversion workspace remain in the conversion workspace. Do not assume the challenge is ready for publication.

Keep conversion snapshots until the challenge has been fully converted and verified. Release them only when the user explicitly requests cleanup and the conversion is complete:

```sh
hg challenge convert --release --id <slug> --dest <contest-directory>
```

The `--release` option requires `--dest`. Do not use it for a standalone conversion without a destination tree.

A solver or writeup is a separate task handled by `hg-solve`, when requested.

## Boundaries

- Do not hand-write or guess HunterGround manifest fields to bypass conversion decisions.
- Do not invent base images, package mappings, runtime versions, image digests, or authors.
- Do not override `stop` findings.
- Do not continue porting after `AGENTS.md` takes ownership.
- Do not write or repair solvers and writeups as part of conversion.
- Do not publish or deploy challenges as part of conversion.
- Do not release conversion snapshots before the work is complete.

The walkthrough and examples are in `docs/examples/convert.md`.