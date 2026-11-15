---
name: hg-challenge
description: Scaffold, lint, build, run, solve, and verify one HunterGround challenge. Use when the user asks to author, scaffold, build, run, solve, or verify a single challenge. Stay until hg challenge verify exits 0. A converted tree that still needs a solver or writeup uses hg-solve.
---

# Author one challenge

Drive `hg` from a shell. Scaffold writes the tree. Do not hand-write `challenge.yaml`, the Dockerfile, or the solver and writeup stubs that scaffold already writes.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

The destination must be missing or empty. Read `spec.runtime` in `challenge.yaml` and follow that tree.

## Image

`build` and `run` need Docker. Choose a base, pull it, then scaffold outside this repository.

```sh
hg bases search <query>
hg bases describe
hg bases pull <base>
hg challenge scaffold --base <base> --id <slug> --title "<title>" --author "<name>" --dest <path>
```

`hg bases search` ranks names and descriptions. `hg bases describe` prints every base, or one base, as JSON. Pick from `description`. `--base` accepts `web-flask` or `base/web-flask`.

From the tree, edit the app, `private/solve.sh`, and `private/writeup.md`. Stay in this loop until `hg challenge verify` exits 0. The same failure on the next run ends the loop.

```sh
hg challenge lint
hg challenge build
hg challenge run
hg challenge solve
hg challenge verify
```

`lint` checks the schema. Unknown keys fail. `build` tags `challenges/<category>/<id>:local`. `run` binds published ports on `127.0.0.1`, generates each dynamic flag, and prints the player connection. `solve` runs `scripts.test`. The script must print the flag on stdout. `verify` is the local gate: strict lint, the image build, run, the solver, then it removes the instance. CI does not run it. Do not hand-write `challenge.yaml` or the Dockerfile.

Scaffold writes `.github/workflows/build.yaml`. On push to `main` it pulls this challenge's base images, builds, pushes to GHCR, and commits `image.registry` and `image.digest` with `[skip ci]`. Pass `--no-ci` to skip it, or delete `.github/` to remove it. After that run is green, `git pull`, then `hg challenge push`. The push reads the pins from the local manifest and does not touch git. `hg images push` is the manual Docker Hub path when CI is not used.

## Static

A static challenge has no instance. Scaffold with `--category` and no `--base`. It does not need Docker or `hg bases pull`.

```sh
hg challenge scaffold --id <slug> --title "<title>" --author "<name>" --category <category> --dest <path>
```

From the tree, edit the handout inputs, `private/solve.sh`, and `private/writeup.md`. Stay in this loop until `hg challenge verify` exits 0. The same failure on the next run ends the loop.

```sh
hg challenge lint
hg challenge build
hg challenge verify
```

`build` runs `private/build.sh` and writes the handout under `dist/`. `hg challenge run` and `hg challenge solve` are for an image. `verify` is strict lint, the handout script, and the solver. `status` prints `static`. The generated workflow has no image to push. The walkthrough is `docs/examples/static-challenge.md`.

A tree written by `hg challenge convert` follows `AGENTS.md`: lint, and `build` plus `run` only when `spec.runtime` is not `static`. That file ports the service tree, including the Dockerfile, after the last decision resume. Scaffold still does not hand-write the Dockerfile. Writing `private/solve.sh` or `private/writeup.md` for that tree uses the `hg-solve` skill. The image walkthrough is `docs/examples/challenge.md`. Conversion is `docs/examples/convert.md`.
