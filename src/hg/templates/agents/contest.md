# Conversion

This directory is the contest. It was written by `hg contest convert`. Continue the conversion from here. Do not load a convert skill to do that. The program writes `contest.yaml`. Do not edit `contest.yaml` or a child `challenge.yaml`. Each worker follows `<id>/AGENTS.md` and ports that child.

You are the coordinator. One subagent owns one challenge directory. Start every challenge subagent in one batch. Tell each worker to follow `<id>/AGENTS.md` and to own only that directory. Do not answer challenge findings. Do not walk those directories.

## Source

The repository snapshot is `.hg/convert/snapshot` in this directory. Each challenge snapshot is `<id>/.hg/convert/snapshot`. Leave both unchanged.

`.hg/run.json` is a local run. Releasing the snapshot does not remove it. Release removes `.hg/convert` only.

## Format

`hg contest lint` is the checker. Unknown keys fail. Do not copy a field, a port, a flag path, or an image pin from a sample contest.

Generated contests stay `spec.visibility: draft`. Dynamic flags are injected by `hg`. Do not bake a flag value into source, images, or the report.

Keep the original source immutable. A missing author, date, points, flag, digest, or architecture stays unresolved. A source fact the schema cannot represent, such as dynamic scoring, a VM, or an external service, stays unresolved.

## Exit 2

The scaffold command prints one JSON object. A contest-scope exit 2 writes no challenge trees. The snapshot and `decision.draft.json` are in `.hg/convert`. The JSON field `decision` is the draft path. Answer only contest-scope findings in that file: `contest`, `title`, `type`, `startsAt`, `endsAt`, `description`, and `participation`. A blank `""` or `null` is not an answer. Resume reads the draft when `--decision` is omitted. `--decision` uses that file instead. This does not copy the source again.

```sh
hg contest convert --resume --id <contest> --dest <contest>
```

A missing start is tomorrow at 00:00 in the local timezone. A missing end is seven days after the start. `contest-schedule` means that window is not valid: the end has to be after the start. Resume can set only the field that failed. Resume `hg contest convert` only for that contest window. Keys left out stay as proposed.

## Workers

After the window is valid, start one subagent per challenge directory. The coordinator keeps `contest.yaml`, the contest README, the inventory, and this draft. Workers do not hand-edit those files. A worker ports only its own child, as `<id>/AGENTS.md` describes.

A `stop` finding or a failed verify is that challenge's result. The other workers keep going. A worker finish note is not contest readiness.

After every worker returns:

```sh
hg contest lint --path <contest>
```

After that lint passes and every accepted child is verified:

```sh
hg contest convert --release --id <contest> --dest <contest>
```

`hg contest deploy` waits until someone asks to publish. Set `visibility: published` only then.
