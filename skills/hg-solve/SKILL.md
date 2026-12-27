---
name: hg-solve
description: Write the solver and writeup for one HunterGround challenge that already lints. Use when a challenge has no real solver or writeup, or when the user asks to write private/solve.sh or private/writeup.md.
---

# Write the solver and writeup

Start from a challenge tree that already passes `hg challenge lint`. Read `spec.runtime`. Do not reopen the base, packages, or entry. A failure to boot an image goes back to the port in that challenge's `AGENTS.md`. Resume `install` and `entry` only when those decisions are wrong, and do that before relying on a port.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

Write `private/solve.sh` so the flag is on stdout. Write `private/writeup.md`. The writeup must not be the scaffold stub. The only edit allowed in `challenge.yaml` is setting `spec.scripts.test` to `private/solve.sh` when that key is absent. Do not otherwise edit `challenge.yaml` or a Dockerfile. Repeat the check below until `hg challenge verify` exits 0. The same failure on the next run ends this phase.

## Image

`hg challenge run` must already be up.

```sh
hg challenge run
hg challenge env
hg challenge solve
hg challenge verify
```

`solve` runs `scripts.test` and checks that stdout contains the flag; use `--timeout` for slow solvers. `env` prints the `CHALLENGE_*` variables available to the solver (`--json` for tools). Use `hg challenge exec <member> -- <command>` and `hg challenge logs` to inspect a running container, and `hg challenge lint --fix` to repair script permissions, CRLF endings, or a missing shebang.

`verify` is strict lint, the image build, run, the solver, and cleanup. It refuses a missing solver, a stub solver, and a missing or stub writeup. Use `hg challenge verify --keep` to debug a failing run, `--flag <id>=<content>` to fix a flag's value, and `--repeat 3` to catch startup races or hardcoded flags. `--keep` and `--repeat` cannot be combined.

## Static

A static challenge has no instance. Leave `hg challenge run` and `hg challenge solve` unused. The solver prints the flag from the handout: a file under `dist/` when `scripts.build` is set, otherwise the staged file named in `spec.files`.

```sh
hg challenge verify
```

`verify` runs `scripts.build` when that key is set, then the solver. It does not start a container.
