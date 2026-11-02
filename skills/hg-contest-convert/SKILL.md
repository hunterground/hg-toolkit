---
name: hg-contest-convert
description: Convert a repository of CTF challenges into a HunterGround contest with hg contest convert. Use when the user asks to convert a directory, archive, or repository of many challenges into a contest.
---

# Convert a repository into a contest

This skill is part of the harness. Drive `hg contest convert` from a shell. It proposes the contest, then converts each challenge with the same rules as `hg challenge convert`, and prints one JSON object. Do not edit `contest.yaml`, `challenge.yaml`, or a Dockerfile. Do not stop after the first challenge that needs review.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

The walkthrough is `docs/examples/convert.md`.

## Convert

```sh
hg contest convert <source> --contest <contest> --author "<name>" --auto \
  --dest <path> --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z
```

`<source>` is a local directory, a git URL, or a tar or zip archive. `--ref` and `--subdir` apply to a git source. `--contest` defaults to the slug of the repository or directory name. `--title` defaults to that id and `--type` defaults to `open`.

`--dest` is the contest directory outside the source. A missing start or end is a `contest-schedule` finding. The command then exits 2, does not create `<dest>`, and does not convert challenges. `--auto` does not invent the schedule. Write a decision file and resume. This does not clone the source again:

```sh
hg contest convert --id <contest> --decision <file> --dest <path> --auto
```

The decision may set `contest`, `title`, `type`, `startsAt`, `endsAt`, `description`, `participation`, and `challenges`. `challenges` is an object keyed by run id. Each value uses the same keys as a challenge decision file, including `entry`, `install`, `flag`, `player`, and `sidecars`. A contest id must match the platform id rule. A type must be one the contest table allows.

The workspace is `~/.local/state/hg/convert/contests/<id>/`. It holds the snapshot and the contest plan. It is not the contest to author. `--beside` stores it at `<parent>/.hg/convert/contests/<id>/`, and each challenge workspace beside the same source.

Discovery of the challenges:

- A child that only contains further challenge directories is expanded, so `category/challenge` is one item per challenge.
- A child with handout files and no Dockerfile or compose file is a `static` item. It is not dropped.
- A child that already has `challenge.yaml` is `ready`. It is not ingested again.

Each ok or ready tree is copied to `<dest>/<id>/` when that child is missing, and `spec.challenges` records `path` and the next `sortOrder`. `contest.yaml` is a draft. A review or error item is left out of the contest.

The JSON `items` list reports `ok`, `ready`, `review`, or `error`.

- Exit `0`: every item is `ok` or `ready`. Continue with the hg-contest skill.
- Exit `2` with `"scope": "contest"`: the contest decision is incomplete. No challenge was converted. Branch on `findings[].code`.
- Exit `2` with `"scope": "challenges"`: at least one item is `review` and none is `error`. The other items are already in the contest.
- Exit `1`: stop. Do not retry an item that failed.

Argparse usage errors also exit 2 and write text to stderr with no JSON. Read `scope` only when stdout is a JSON object.

After a challenge review, use the hg-convert skill on that item. Resume it with `hg challenge convert --id <id> --decision <file> --dest <path>`. Do not ingest the source again. An item whose findings include `alpine-packages` is one of those. The Alpine packages section of hg-convert chooses the Debian names. `unpinned-sidecar` waits for `name@sha256:<64 hex>`. `boot-failed` after `run` is resumed the same way, by revising `install` and `entry` for the failing service.

After the trees are accepted, prove each one with the hg-convert skill (`lint`, `build`, `run`) and then lint and deploy the contest with the hg-contest skill. `run` does not mount sidecar `init` files.
