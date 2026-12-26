---
name: hg-contest
description: Scaffold, author, validate, and deploy one HunterGround contest. Use when the user asks to create, check, or deploy a contest, including one produced by hg contest convert.
---

# Author one contest

Drive `hg` from a shell. A contest is one `contest.yaml` plus one directory per challenge. 

This skill owns the contest structure, metadata, challenge collection, validation, and deployment. Use `hg-challenge` to author and verify each new challenge. Do not duplicate its challenge-authoring workflow.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

## Create the contest

Collect the contest ID, title, type, start and end times, and destination. Ask for missing information rather than inventing contest details.

The `--starts-at` and `--ends-at` must be RFC 3339 timestamps. The end must be after the start. Confirm the intended timezone when the user's dates do not specify one.

Scaffold outside this repository. The destination must be missing or empty.

```sh
hg contest scaffold \
  --id <slug> \
  --title "<title>" \
  --type <type> \
  --starts-at <start> --ends-at <end> \
  --dest <path>
```

Supported types:

- `open`
- `mini-open`
- `public-competition`
- `private-competition`
- `hiring-test`

`open` and `mini-open` are individual contests. Other types accept `--participation individual` or `--participation team`, defaulting to individual.

Scaffold creates `contest.yaml`, a README.md, `.gitignore`, and `.github/workflows/build.yaml`. Do not create `contest.yaml` from scratch.

Keep `spec.visibility: draft` unless the user explicitly asks to publish the contest.

## Add challenges

Every immediate child directory containing `challenge.yaml` is included in the contest.

For each new challenge, use the `hg-challenge` skill. It owns the challenge implementation, solver, writeup, and `hg challenge verify` acceptance loop.

For an existing converted challenge, follow its `AGENTS.md` first. Do not redo conversion or porting decisions here. Once the challenge work is complete, continue with contest-level validation.

A contest can contain both image-based and static challenges.

Edit the generated `contest.yaml` to set the description and, when needed, configure `spec.challenges`:

- `path` identifies a child directory.
- `points` overrides the challenge's `metadata.value`.
- `sortOrder` controls scoreboard order.
- `state` controls local preview visibility (`visible` or `hidden`); it is not the platform visibility of the challenge.

A child with `challenge.yaml` is included even if it is not listed in `spec.challenges`. Use the list when ordering challenges or overriding points. A listed path without `challenge.yaml` is invalid.

## Validate

Run contest-level lint after adding or changing challenges:

```sh
hg contest lint --path <path>
hg contest lint --path <path> --strict
hg contest challenges --path <path>
hg contest digest --path <path>
```

`lint` checks `contest.yaml` and every child challenge. The `--strict` additionally requires strict challenge metadata, including real solver and writeup files and image digest pins where applicable. It does not replicate `hg challenge verify`.

New challenges must already have passed `hg challenge verify` through `hg-challenge`. For converted challenges, follow their `AGENTS.md` and use `hg-solve` where solver or writeup work remains.

Do not deploy a contest with unresolved lint failures or unfinished challenge work. Report blockers rather than weakening validation or inventing missing metadata.

## Build and deploy

Scaffold generates `.github/workflows/build.yaml`. On push to `main`, the workflow builds each child with an image, pushes the image to GHCR, and commits `image.registry` and `image.digest` pins back to the repository with `[skip ci]`. Static challenges are skipped.

When using this workflow:

1. Push the contest repository to `main`.
2. Wait for the build workflow to finish successfully.
3. Pull the commit containing the image pins.
4. Run contest lint again, including strict lint.
5. Deploy when the user has requested deployment.

```sh
git pull
hg login --email <email>
hg contest deploy --path <path>
```

`deploy` reads image pins from the local tree. It does not push Git or run `docker push`. It creates or updates the contest, pushes its challenges, and uploads handouts already built into `dist/`.

When CI is not used, follow the manual image publishing path with `hg images push` for each image challenge before deploying. Do not assume an image is available to the platform just because it builds locally.

`--no-ci` skips workflow generation. It does not build or publish images.

Only deploy when the user explicitly requests deployment. Only set `visibility: published` when the user explicitly requests publication. A draft deployment is still a platform operation and can register or update its challenges.

## Existing catalogue challenges

When the challenges already exist in the HunterGround catalogue, they do not need to be scaffolded or pushed again. Use the platform contest commands to create the contest and link the existing challenge slugs:

```sh
hg contest create \
  --type <type> \
  --slug <slug> \
  --title "<title>" \
  --starts-at <start> --ends-at <end>

hg contest add-challenge <slug> <challenge-slug> --points <points>
```

Publish only when explicitly requested:

```sh
hg contest publish <slug>
```

This workflow does not use a local `contest.yaml`.

## Converted contests

A contest produced by `hg contest convert` already has a contest tree and challenge directories.

If the destination contains `AGENTS.md`, follow it before continuing. Do not redo conversion decisions or challenge porting. Once its instructions are complete, validate the contest with the commands above and deploy only when requested.

The walkthrough is `docs/examples/contest.md`.
