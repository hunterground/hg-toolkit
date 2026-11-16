# Conversion

This directory is the contest. It was written by `hg contest convert`. Continue the conversion from the generated state. Do not restart the initial conversion or load a convert skill to repeat decisions already made by the program.

The program writes `contest.yaml`. The contest coordinator owns contest-level decisions and coordination. Do not hand-edit `contest.yaml`, child `challenge.yaml` files, challenge service files, or challenge metadata. Each challenge worker follows `<id>/AGENTS.md` and owns that child directory.

You are the coordinator:

- Own contest-level conversion findings, `contest.yaml`, the contest README, inventory, and the contest decision draft.
- Delegate challenge-level findings and porting to challenge workers.
- Do not answer challenge-level findings yourself.
- Do not walk or modify challenge directories.
- Do not write solvers or writeups.
- Do not release snapshots or deploy the contest without explicit authorization.

Use one worker per challenge directory. Start all challenge workers in one batch when parallel subagents are available. Tell each worker to follow its `<id>/AGENTS.md` and own only that directory. If parallel execution is unavailable, process the challenge directories independently and subsequentially, preserving the ownership boundaries.

## Source

The repository snapshot is `.hg/convert/snapshot` in this directory. Each challenge snapshot is `<id>/.hg/convert/snapshot`. Leave both unchanged.

`.hg/run.json` is a local run. Releasing the snapshot does not remove it. Release removes `.hg/convert` only.

## Format

`hg contest lint` is the checker. Unknown keys fail. Do not copy a field, a port, a flag path, or an image pin from a sample contest.

Generated contests stay `spec.visibility: draft`. Dynamic flags are injected by `hg`. Do not bake a flag value into source, images, or the report.

Keep the original source immutable. A missing author, date, points, flag, digest, or architecture stays unresolved. A source fact the schema cannot represent, such as dynamic scoring, a VM, or an external service, stays unresolved.

## Exit 2

The scaffold command prints one JSON object. Inspect its `scope` before deciding what to do.

### Contest scope

A contest-scope exit 2 writes no challenge trees. The snapshot and `decision.draft.json` are in `.hg/convert`. The JSON field `decision` is the draft path.

Answer only contest-scope findings in the contest decision draft. Contest-level keys include:

- `contest`
- `title`
- `type`
- `startsAt`
- `endsAt`
- `description`
- `participation`

A blank `""` or `null` is not an answer. Resume reads the draft when `--decision` is omitted. `--decision` uses that file instead. This does not copy the source again.

```sh
hg contest convert --resume --id <contest> --dest <contest>
```

A missing start is tomorrow at 00:00 in the local timezone. A missing end is seven days after the start. `contest-schedule` means that window is not valid: the end has to be after the start. Resume can set only the field that failed. Resume `hg contest convert` only for that contest window. Keys left out stay as proposed.

Do not answer challenge-level findings in this draft. Resolve the contest-scope findings, then resume the contest conversion.

### Challenges scope

A challenges-scope exit 2 means the contest-level scaffold exists, but one or more challenge conversions need decisions.

Challenge decisions belong to the individual challenge workers. The decision draft contains challenge-level findings under `challenges.<id>`. Do not answer, remove, or rewrite those findings yourself.

Start a worker for each challenge directory that has been generated. Each worker follows its own `<id>/AGENTS.md`, answer only its own challenge findings, and resume that challenge conversion as instructed there.

A challenge-level `stop` finding exclude that challenge from successful conversion. It does not prevent other challenge workers from continuing. Keep the result and reason in the contest inventory or coordination notes; do not weaken a stop decision to force acceptance.

A challenge omitted from a later resume because it was already accepted remains accepted. Do not resubmit decisions for accepted challenges.

If the contest conversion requires another resume after workers have handled their findings, preserve the existing accepted results and do not overwrite child decisions. Follow the CLI's generated decision draft and resume instructions; never replace it with an invented decision structure.

## Workers

After the contest window is valid and challenge directories have been generated, start one worker per challenge directory.

The coordinator keeps ownership of :

- `contest.yaml`
- The contest README
- The contest inventory
- The contest-level decision draft.

Workers own only their individual child directories, as described by their generated `AGENTS.md`. A worker may make only the child-level edits explicitly permitted by that file. In particular, a worker may make the narrowly permitted `spec.scripts.test` change when the child instructions allow it; this does not grant the coordinator permission to edit child manifests.

Do not asks workers author solvers or writeups unless that work was explicitly requested. Do not treat a missing solver or writeup as permission to create one.

### Worker completion report

Collect a completion report from every worker. Each report should identify:

- Challenge ID and directory.
- Conversion outcome: accepted, stopped, or blocked
- Whether challenge-level findings were resolved.
- WHether implementation porting is complete.
- WHich checks passed: lint, build, run, and verify, as applicable
- Whether solver and writeup work was requested and completed.
- ANy unresolved source facts, unsupported features, or blockers.

Distinguish these states:

- **Ported:** The challenge implementation has been adapted and passes the applicable implementation checks.
- **Verified:** `hg challenge verify` has passed, including the solver.
- **Blocked:** A stop finding, unsupported source feature, failed check, or unresolved decision prevents completion.

A ported challenge is not necessarily fully verified. Do not require a worker to invent a solver or writeup merely to report porting completion.

A worker finish note is not contest readiness.

## Contest validation

After every worker returns, review the reports and confirm that all intended challenge directories have reached an acceptable state.

A challenge with a stop finding or unresolved blocker must be reported as excluded or blocked. Do not silently count it as converted.

Run the contest-level checker:

```sh
hg contest lint --path <contest>
```

If the contest requires strict validation, use the strict mode supported by the installed CLI. Do not claim that contest lint executes solvers or boots challenge instances; challenge-level checks are the responsibility of each worker.

Contest readiness requires:

1. Contest-level decisions are resolved.
2. Every intended challenge has completed its porting work.
3. Challenges that were explicitly required to be verified have passed `hg challenge verify`.
4. Contest lint passes.
5. Excluded, blocked, or not-fully-verified challenges are clearly reported.

Do not claim full verification for a challenge when its solver or writeup was not requested and `hg challenge verify` was consequently not run.

## Snapshot release

Do not release individual challenge snapshots from workers. The contest coordinator owns aggregate snapshot release.

Release only after all intended challenge porting work is complete, contest lint passes, and all required challenge verification has completed. A challenge excluded by a stop finding must not be represented as accepted.

Snapshot release is destructive to the conversion snapshot. Obtain explicit user authorization before running it.

When authorized, run:

```sh
hg contest convert --release --id <contest> --dest <contest>
```

This removes `.hg/convert` snapshots. It does not remove `.hg/run.json`.

Stop after release. Do not deploy or publish the contest as part of conversion.

## Deployment and publication

`hg contest deploy` is a separate operation. Do not deploy unless explicitly asked.

Generated contests remain:

```yaml
spec:
  visibility: draft
```

Do not change visibility to `published`, run a publish command, or otherwise make the contest public unless the user explicitly asks to publish it.