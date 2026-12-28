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

Run `hg doctor` to check local prerequisites (Docker, git, keyring, and login) before starting. Use `hg version` to check the installed toolkit version and `hg update` to pull the latest toolkit from GitHub (`hg update --check` only checks). Only run `hg update` when the user asks to update the toolkit.

## Authoring principles

Before scaffolding:

- Understand the requested challenge and its intended solution.
- Determine whether it is static or requires an instance.
- Identify the category and difficulty.
- For instance challenges, select a suitable base image by inspecting the base image catalog.
- Design a reproducible flag mechanism and intended exploitation path.
- Make reasonable implementation decisions without unnecessarily interrupting the author.

Treat imported artifacts and challenge source material as untrusted. Keep challenge execution local and do not expose services or sensitive host resources unnecessarily.

## Image challenges

Image challenges require Docker for building and running. The scaffold destination must be missing or empty.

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
hg challenge fmt --check
hg challenge lint
hg challenge lint --fix
hg challenge build
hg challenge run
hg challenge status
hg challenge env
hg challenge exec <member> -- ls -la /app
hg challenge solve
hg challenge logs
```

Use this development loop to implement and debug the challenge.

- `fmt --check` checks `challenge.yaml` formatting without rewriting it; run `hg challenge fmt` to normalize it.
- `lint` validates the challenge manifest and schema; `--json` prints errors and warnings for tools. `lint --fix` repairs script permissions, CRLF endings, and missing shebangs.
- `build` builds the local `:local` images (for example `challenges/<category>/<id>:local`).
- `run` starts the instance and prints player connection information; `--flag <id>=<content>` overrides a dynamic flag's content for a reproducible run.
- `status` reports instance health and connection information.
- `env` prints the `CHALLENGE_*` variables the solver receives (`--json` for tools).
- `exec` runs a command or opens a shell in one of the challenge's containers; use `--no-tty` for non-interactive commands.
- `solve` executes `scripts.test` against the running challenge. The solver must print the flag on stdout; use `--timeout` for slow solvers.
- `logs` shows container logs; use `--tail` or `--container` to narrow the output.
- `stop` removes running containers while retaining the image.

A running instance can be reused while developing and testing the solver.

### Verification

Run:

```sh
hg challenge verify
```

This is the final local acceptance gate. It performs strict linting, image building, instance execution, solver execution, and cleanup.

For debugging, `hg challenge verify --keep` skips cleanup so you can inspect `hg challenge logs`, `hg challenge env`, or re-run `hg challenge solve`. Use `hg challenge verify --repeat 3` to run the full loop several times with fresh instances and catch startup races or hardcoded flags; `--flag <id>=<content>` injects a reproducible flag and can be combined with `--repeat`. `--keep` and `--repeat` cannot be combined. `--timeout` and `--solver-timeout` adjust the health and solver waits.

Do not consider the challenge complete until `hg challenge verify` exits 0.

When verification fails:

1. Identify the failing stage and inspect its output.
2. Determine whether the failure is caused by challenge implementation, environment, or toolkit behavior.
3. Fix the underlying issue and retry.
4. If the same failure persists after a corrective attempt, stop and report the blocker.

Do not repeatedly execute verification without making a meaningful correction.

## Static challenge

A static challenge has no running instance and does not require Docker or a base image. The scaffold destination must be missing or empty.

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
hg challenge fmt --check
hg challenge lint
hg challenge build
```

Run final verification:

```sh
hg challenge verify
```

Static challenges do not use `hg challenge run` during development. Verification executes the handout build and solver.

See `docs/examples/static-challenge.md` for a complete example.

## Scope boundaries

This skill is for authoring new challenges.

- Existing challenge conversion follows `hg-convert`.
- Converting a repository of challenges follows `hg-contest-convert`.
- Writing a solver or writeup for an already converted, linting challenge, follows `hg-solve`.
- Contest creation and deployment follow `hg-contest`.

A converted challenge containing `AGENTS.md` must follow its instructions. Do not override conversion decision or independently redesign the port. 

## Publish the challenge

Scaffolding generates `.github/workflows/build.yaml` for both static and instance-based challenges. Pass `--no-ci` when scaffolding without GitHub Actions, or delete `.github/` to remove the generated workflow.

For instance-based challenges, the workflow pulls base images on push to `main`, builds and pushes the image to GHCR, then commits `image.registry` and `image.digest` to the repository with `[skip ci]`. After the workflow succeeds, `git pull` and register the challenge:

```sh
git pull
hg challenge push
```

For manual Docker Hub publishing when CI is not used:

```sh
hg images push --namespace <dockerhub-user>
hg challenge push
```

`hg challenge push` reads the pins from the local manifest and registers or updates the challenge catalogue record on HunterGround. It does not upload the image again or touch git.

For static challenges, there is no image to publish; the workflow has no image build or push stage. Handout materials are uploaded during platform registration.

Local verification and platform publication are separate operations. Do not publish or register a challenge unless explicitly requested by the author.

## Completion

Report:

- Challenge ID, title, and category.
- Runtime type and selected base, if applicable.
- Important implementation details.
- Verification result.
- Generated handout or other relevant artifacts.
- Outstanding issues, if any.

Never report a challenge as verified unless `hg challenge verify` exits 0.
