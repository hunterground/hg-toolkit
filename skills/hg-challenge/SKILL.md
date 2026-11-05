---
name: hg-challenge
description: Scaffold, lint, build, run, solve, and verify one HunterGround challenge. Use when the user asks to author, scaffold, build, run, solve, or verify a single challenge, including a tree written by hg challenge convert.
---

# Author one challenge

Drive `hg` from a shell. Scaffold writes the tree. Do not hand-write `challenge.yaml`, the Dockerfile, or the solver and writeup stubs that scaffold already writes.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

`build` and `run` need Docker. Choose a base, pull it, then scaffold outside this repository. The destination must be missing or empty.

```sh
hg bases search <query>
hg bases describe
hg bases pull <base>
hg challenge scaffold --base <base> --id <slug> --title "<title>" --author "<name>" --dest <path>
```

`hg bases search` ranks names and descriptions. `hg bases describe` prints every base, or one base, as JSON. Pick from `description`. `--base` accepts `web-flask` or `base/web-flask`. Omit `--base` for a static challenge and pass `--category`.

From the tree, while editing:

```sh
hg challenge lint
hg challenge build
hg challenge run
hg challenge solve
```

`lint` checks the schema. Unknown keys fail. `build` tags `challenges/<category>/<id>:local`. `run` binds published ports on `127.0.0.1`, generates each dynamic flag, and prints the player connection. `solve` runs `scripts.test`. The script must print the flag on stdout. Run `solve` again as the solver changes. `hg challenge verify` is the local gate: strict lint, build, run, solver, then it removes the instance. Run it once before pushing the tree. CI does not run it.

Scaffold writes `.github/workflows/build.yaml`. On push to `main` it pulls this challenge's base images, builds, pushes to GHCR, and commits `image.registry` and `image.digest` with `[skip ci]`. Pass `--no-ci` to skip it, or delete `.github/` to remove it. After that run is green, `git pull`, then `hg challenge push`. The push reads the pins from the local manifest and does not touch git. `hg images push` is the manual Docker Hub path when CI is not used.

A tree written by `hg challenge convert` continues here: lint, run, and solve it the same way. The walkthrough is `docs/examples/challenge.md`. A static handout is `docs/examples/static-challenge.md`. Conversion is `docs/examples/convert.md`.
