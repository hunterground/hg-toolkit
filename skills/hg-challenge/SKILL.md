---
name: hg-challenge
description: Create, scaffold, implement, test, and verify a new HunterGround challenge using hg-toolkit. Use when the user asks to create or author a new challenge. Stay until hg challenge verify exits 0.
---

# Author one challenge

Use the `hg` CLI from a shell. The toolkit owns challenge scaffolding, manifest validation, building, running, and verification. Focus on designing and implementing the challenge itself.

Do not manually recreate the challenge structure. Use `hg challenge scaffold` and work from the generated tree.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

The destination must be missing or empty.

## Authoring principles

Before scaffolding:

- Understand the requested challenge and its intended solution.
- Determine whether it is static or requires an instance.
- Identify the category and difficulty.
- For instance challenges, select a suitable base image by inspecting the base image catalog.
- Design a reproducible flag mechanism and intended exploitation path.

make reasonable implementation decisions without unnecessarily interrupting the author.

Treat imported artifacts and challenge source material as untrusted. Keep challenge execution local and do not expose services or sensitive host resources unnecessarily.

## Image challenges

Image challenges require Docker for building and running.

Find and inspect a suitable base:

```sh
hg bases search <query>
hg bases describe <base>
hg bases pull <base>
```

Scaffold the challenge outside the toolkit repository:

```sh
hg challenge scaffold \
    --base <base> \
    --id <slug> \
    --title "<title>" \
    --author "<name>" \
    --dest <path>
```

The `--base` argument accepts names such as `web-flask` or `base/web-flask`.

Read the generated `challenge.yaml`, Dockerfile, and directory structure before implementing the challenge. 

Implement the application and environment according to the intended challenge design.

Replace the scaffold-generated:

- `private/solve.sh` with a working solver. Solution can be multiple part but the entrypoint is always `private/solve.sh`.
- `private/writeup.md` with a complete solution walkthrough.

Modify the generated Dockerfile and manifest when required, keeping them compatible with the toolkit schema.

### Development and testing

```sh
hg challenge lint
hg challenge build
hg challenge run
hg challenge status
hg challenge solve
```

Use this development loop to implement and debug the challenge.

- `lint` validates the challenge manifest and schema.
- `build` build the local image, tagged as `challenges/<category>/<id>:local`.
- `run` starts the instance and prints player connection information.
- `status` reports instance health and connection information.
- `solve` executes `scripts.test` against the running challenge. The solver must print the flag on stdout.
- `stop` removes running containers while retaining the image.

A running instance can be reused while developing and testing the solver.

### Verification

Run:

```sh
hg challenge verify
```

This is the final local acceptance gate. It performs strict linting, image building, instance execution, solver execution, and cleanup.

Do not consider the challenge complete until verification exits 0.

When verification fails:

1. Identify the failing stage and inspect its output.
2. Determine whether the failure is caused by challenge implementation, environment, or toolkit behavior.
3. Fix the underlying issue and retry.
4. If the same failure persists after a corrective attempt, stop and report the blocker.

Do not repeatedly execute verification without making a meaningful correction.



Scaffold writes `.github/workflows/build.yaml`. On push to `main` it pulls this challenge's base images, builds, pushes to GHCR, and commits `image.registry` and `image.digest` with `[skip ci]`. Pass `--no-ci` to skip it, or delete `.github/` to remove it. After that run is green, `git pull`, then `hg challenge push`. The push reads the pins from the local manifest and does not touch git. `hg images push` is the manual Docker Hub path when CI is not used.

## Static challenge

A static challenge has no running instance and do not require Docker or a base image. 

Scaffold with `--category` and no `--base`:

```sh
hg challenge scaffold \
    --id <slug> \
    --title "<title>" \
    --author "<name>" \
    --category <category> \
    --dest <path>
```

Implement the handout inputs and replace:

- `private/solve.sh`
- `private/writeup.md`

The handout build script is `private/build.sh`. It generates downloadable materials under `dist/`.

Validate and build the handout:

```sh
hg challenge lint
hg challenge build
```

Run final verification

```sh
hg challenge verify
```

Static challenge do not use `hg challenge run` or `hg challenge solve` during the development workflow. Verification executes the handout build and solver.

See `docs/examples/static-challenge.md` for a complete example.

## Scope boundaries

This skill is for authoring new challenges.

- Existing challenge conversion follows `hg-convert`.
- Converting a repository of challenges follows `hg-contest-convert`.
- Writing a solver or writeup for an already converted, linting challenge, follows `hg-solve`.
- Contest creation and deployment follow `hg-contest`.

A converted challenge containing `AGENTS.md` must follow its instructions. Do not override conversion decision or independently redesign the port. 

## Completion

Report:

- Challenge ID, title, and category.
- Runtime type and selected base, if applicable
- Important implementation details
- Verification result
- Generated handout or other relevant artifacts.
- Outstanding issues, if any.

Never report a challenge as verified unless `hg challenge verify` exits 0.

## Publish the challenge

Scaffolding generates `.github/workflows/build.yaml` for both static and instance-based challenges.

For instance-based challenges, the workflow builds and pushes the image to GHCR, then commits `image.registry` and `image.digest` to the repository with `[skip ci]`.

After the workflow succeeds:

```sh
git pull
hg challenge push
```

For manual Docker Hub publishing when CI is not used:

```sh
hg images push --namespace <dockerhub-user>
hg challenge push
```

For static challenges, there is no image to publish. The generated workflow has no image build or push stage. Handout materials are uploaded during platform registration.

`hg challenge push` registers or updates the challenge catalogue record on HunterGround. It does not upload the image again.

Local verification and platform publication are separate operations. Do not publish or register a challenge unless explicitly requested by the author.

Pass `--no-ci` when scaffolding without GitHub Actions, or delete `.github/` to remove the generated workflow.