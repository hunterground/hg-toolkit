---
name: hg-contest-convert
description: Convert a repository of challenges with hg contest convert. Answer a contest-scope exit 2. When the destination has AGENTS.md, stop and let that file continue. Leave visibility draft.
---

# Convert one contest

Infer the source, contest id, author, and destination from what the user supplied. Ask for any of those that are missing. Do not invent an author or a destination. Pass `--starts-at` and `--ends-at` only when the user supplied them. A missing start is tomorrow at 00:00 in the local timezone, and a missing end is seven days after the start.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

```sh
hg contest convert <source> --contest <contest> --author "<name>" --auto --dest <path>
```

`<source>` is a local directory, a git URL, or a tar or zip archive. `.` is the current directory. `--contest` defaults to the slug of that directory's name. A source starts the conversion. The command prints one JSON object.

With `--dest`, the repository snapshot is `<dest>/.hg/convert/snapshot` and each challenge snapshot is `<dest>/<id>/.hg/convert/snapshot`. One `decision.draft.json` in the contest workspace holds contest keys and `challenges` keyed by run id. A challenge that is already accepted stays accepted when its key is omitted. Five resumes is the bound for each challenge. The same finding code on the next resume ends that challenge. Report it and continue with the others.

## Exit 2

`scope: contest` means the window is not valid and no challenge was converted. Set `startsAt` and `endsAt` so the end is after the start, then resume. `scope: challenges` means at least one challenge needs review and none failed. For each review item, apply the `hg-convert` rules to that item's findings:

- `choose` or `map`: set the finding's `key` under `challenges.<id>`. A `choose` value must be one of `choices`. Use `suggestions` and do not invent a base, a package, or a digest.
- `stop`: report the finding and leave that challenge out.
- `note`: do not answer it.

A blank `""` or `null` is not an answer. Resume reads the draft when `--decision` is omitted. It does not clone the source again.

```sh
hg contest convert --resume --id <contest> --dest <path> --auto
```

## Exit 1

Resume once when the JSON says the command or a decision value is invalid. Stop a challenge whose finding is `stop`. Do not retry an item with a weaker decision. Later challenges still run.

## After the command

`scope: contest` is answered here, because no contest tree exists yet.

When the destination has `AGENTS.md`, stop. That file continues each challenge. The snapshots stay until `hg contest convert --release --id <contest> --dest <path>`. Leave `spec.visibility: draft`.
