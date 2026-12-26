---
name: hg-contest-convert
description: Convert a repository containing multiple CTF challenges into HunterGround contest format. Use when the user asks to import or convert an entire contest repository. Handle contest-level decisions, coordinate challenge conversion, and hand off challenge porting to generated AGENTS.md instructions.
---

# Convert a contest repository

Drive `hg` from a shell. This skill handles repository-level contest conversion and its decision process. It does not own the implementation or porting of individual challenges after the generated `AGENTS.md` files take over.

Individual challenge conversion decisions are handled by `hg-convert`. Do not duplicate its conversion rules here.

## Start a conversion

Identify the source repository and the intended contest metadata from the user's request.

The source can be:

- A local directory.
- A git repository URL.
- A tar or zip archive.

The current directory (`.`) can be used as the source.

Do not invent an author or other attribution. Ask for clarification when the required information cannot be determined from the source or the user's instructions.

The contest ID defaults to the slug of the source directory name. Use `--contest` when the user specifies a different ID.

Do not pass `--starts-at` or `--ends-at` unless the user supplies those values. When omitted, the start defaults to tomorrow at 00:00 in the local timezone, and the end defaults to seven days after the start.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

Start the conversion:

```sh
hg contest convert <source> \
  --contest <contest-id> \
  --author "<name>" \
  --auto \
  --dest <path>
```

Omit optional arguments when their defaults are appropriate. Do not invent an author or destination.

The command prints one JSON object. Read the complete result, especially its status, scope, findings, decision, and workspace or destination paths.

## Conversion workspace and snapshots

When `--dest` is supplied:

- The repository snapshot is stored at `<dest>/.hg/convert/snapshot`.
- Each challenge snapshot is stored at `<dest>/<challenge-id>/.hg/convert/snapshot`.
- The contest workspace contains a shared `decision.draft.json`.

The decision file holds contest-level decisions at the top level and individual challenge decisions under `challenges`, keyed by challenge run ID.

An accepted challenge remains accepted when its decision key is omitted from a subsequent resume. Do not resubmit decisions for already accepted challenges unless the toolkit reports that they need review again.

Do not delete or modify conversion snapshots during the conversion and porting process.

## Exit codes

- `0`: Conversion completed successfully.
- `1`: Command or decision error.
- `2`: Review is required at either contest or challenge scope.

### Exit 2: contest scope

A result with `scope: contest` means contest-level metadata needs review: `contest-id`, `contest-type`, `contest-participation`, or `contest-schedule`. No challenge has been converted.

Correct the indicated keys in `decision.draft.json`:

- `contest-id`: set `contest` to a valid contest slug.
- `contest-type`: set `type` to one of the finding's `choices`.
- `contest-participation`: set `participation` to one of the finding's `choices` for that contest type.
- `contest-schedule`: set `startsAt` and `endsAt` to valid RFC 3339 timestamps, with the end after the start, preserving the user's requested schedule and timezone intent.

Resume the conversion after correcting the decision.

This is a contest-level issue. Do not attempt to resolve it through individual challenge decisions.

### Exit 2: challenges scope

A result with `scope: challenges` means at least one challenge requires review and none has failed outright.

Review each challenge independently. Apply the finding dispositions and decision rules from `hg-convert`:

| Disposition | Action |
|---|---|
| `choose` | Select only a value listed in the finding's `choices`. |
| `map` | Supply a value that satisfies the expected schema. Use available suggestions as hints, not authoritative mappings. |
| `stop` | Report the finding and leave that challenge out of the converted contest. |
| `note` | Informational only; do not provide a decision. |

Write each challenge decision under its corresponding `challenges.<id>` entry in `decision.draft.json`.

Do not:

- Invent a base, package mapping, runtime, or image digest.
- Use a value that is not among the available choices.
- Attempt to override a `stop` finding.
- Supply an empty string or `null` as a decision.
- Re-submit decisions for challenges that have already been accepted.

A challenge with a `stop` finding must not prevent other challenges from progressing. Report the blocker and allow the remaining challenges to continue.

### Decision and resume

The decision file uses two levels:

- Top-level keys for contest-level decisions.
- `challenges.<id>` for individual challenge decisions.

For example, the structure is conceptually:

```json
{
  "startsAt": "2026-04-01T00:00:00Z",
  "endsAt": "2026-04-03T00:00:00Z",
  "challenges": {
    "<challenge-run-id>": {
      "<finding-key>": "<decision-value>"
    }
  }
}
```

Use the actual finding keys and expected values reported by the toolkit. Do not copy placeholder values from this example into a real decision file.

Resume the conversion:

```sh
hg contest convert --resume \
  --id <contest-id> \
  --dest <destination> \
  --auto
```

When `--decision` is omitted, resume reads the existing decision draft. Resume does not clone or reacquire the source repository.

Each challenge has a maximum of five resumes. If the same finding code remains unresolved on the next resume, stop that challenge, report the finding, and continue with the others. Do not repeatedly submit the same ineffective decision.

## Exit 1: command or decision error

Inspect the JSON result to identify whether the error concerns the command itself or a decision value.

- Correct the actual command or decision error.
- Resume once after making the correction.
- Do not retry with a weaker or fabricated decision.
- If the error persists, stop and report the result.

A challenge-specific failure should not unnecessarily terminate the conversion of other challenges. Follow the toolkit result and continue with the remaining challenges where possible.

## After conversion: handoff

The conversion workflow has two levels of generated instructions:

- The contest-root `AGENTS.md` coordinates the remaining repository-level porting work.
- Each challenge's `AGENTS.md` owns the porting work for that individual challenge.

When the destination contains the generated `AGENTS.md` instructions, stop this skill's conversion workflow and follow those instructions.

Do not independently continue porting challenge applications, reinterpret individual conversion decisions, or create solvers and writeups.

The responsibilities after handoff are:

| Work | Responsible instructions or skill |
|---|---|
| Coordinate the remaining contest repository work | Contest-root `AGENTS.md` |
| Port an individual challenge | That challenge's `AGENTS.md` |
| Convert an individual challenge's source and metadata | `hg-convert` |
| Author or repair solvers and writeups | `hg-solve`, when requested |
| Validate and deploy the completed contest | `hg-contest`, when requested |

Do not treat successful repository conversion as proof that every challenge is fully ported or verified.

## Snapshot release

Keep conversion snapshots available throughout the porting process. They preserve the original source material and evidence needed to investigate or complete the conversion.

Release snapshots only when:

1. All intended challenge directories have been placed in the contest tree.
2. The individual challenge porting work is complete.
3. Contest lint passes.
4. Required challenge verification has completed.
5. The user explicitly requests cleanup or authorizes release.

Use:

```sh
hg contest convert --release \
  --id <contest-id> \
  --dest <destination>
```

Do not release snapshots merely because the conversion command exits successfully.

## Boundaries

- Do not convert an entire contest by treating it as one individual challenge.
- Do not duplicate `hg-convert` decision logic.
- Do not override `stop` findings or fabricate decisions.
- Do not let one blocked challenge prevent unrelated challenges from progressing.
- Do not continue challenge porting after generated `AGENTS.md` instructions take ownership.
- Do not author or repair solvers and writeups as part of repository conversion.
- Do not release snapshots before porting and verification are complete.
- Do not publish or deploy the contest as part of conversion.
- Keep `spec.visibility: draft`. Do not change it to `published` unless the user explicitly requests publication.
