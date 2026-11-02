---
name: hg-contest
description: Scaffold, lint, and deploy one HunterGround contest. Use when the user asks to create, check, or deploy a contest, including one written by hg contest convert.
---

# Author one contest

Drive `hg` from a shell. A contest is one `contest.yaml` plus one directory per challenge. Scaffold writes the tree. Do not hand-write `contest.yaml`.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

Scaffold outside this repository. The destination must be missing or empty. `--starts-at` and `--ends-at` are RFC 3339, and the end must be after the start.

```sh
hg contest scaffold --id <slug> --title "<title>" --type open \
  --starts-at 2026-04-01T00:00:00Z --ends-at 2026-04-03T00:00:00Z \
  --dest <path>
```

`--type` is `open`, `mini-open`, `public-competition`, `private-competition`, or `hiring-test`. `open` and `mini-open` are individual. The other types accept `--participation individual` or `--participation team` and default to individual.

Put each challenge in a child directory that holds `challenge.yaml`. Author a new child with the hg-challenge skill. A contest written by `hg contest convert` is already a tree of children: lint it here, then deploy it.

```sh
hg contest lint --path <path>
hg contest deploy --path <path>
```

`lint` checks `contest.yaml` and every child challenge. `deploy` creates or updates the contest, pushes each challenge, and uploads handouts built into `dist/`. Log in first with `hg login`. Publish each instance image with `hg images push` before deploy. With `visibility: draft` the contest stays unpublished. Set `visibility: published` before deploy when the contest should go live.

The walkthrough is `docs/examples/contest.md`.
