---
title: Agent skills
description: The bundled hg agent skills, their responsibilities and handoffs, and how to install them.
order: 65
---

# Agent skills

This repository includes five agent skills under `skills/`. The skills define task responsibilities and completion criteria; the `hg` CLI remains the deterministic execution layer.

## Bundled skills

| Skill | Purpose | Main handoff / boundary |
| --- | --- | --- |
| `hg-challenge` | Create or fix a challenge in this repository layout. | Uses normal `hg challenge ...` commands; may set `spec.scripts.test` in `challenge.yaml` only when missing. |
| `hg-solve` | Write or repair `private/solve.sh` and prove the challenge is solvable. | May edit `private/solve.sh` (and supporting solver files) but must not edit `challenge.yaml` except setting `spec.scripts.test` when absent. |
| `hg-contest` | Build or maintain a contest tree (`contest.yaml` + child challenges). | Uses `hg contest ...` and challenge commands; keeps contest metadata/order/points coherent. |
| `hg-convert` | Convert one source into a HunterGround challenge. | Runs `hg challenge convert` start/resume/release loops; answers `choose`/`map` decisions only when the destination has no `AGENTS.md` yet, up to 5 resumes, stops on repeated same finding code or once `AGENTS.md` exists, and resumes once on exit 1 for invalid command/decision value. |
| `hg-contest-convert` | Convert a contest/repo source into a contest workspace/tree. | Handles contest-window decisions first, then hands off per-challenge conversion work to `AGENTS.md`/challenge convert workers as directed. |

## Where skills live

```text
skills/
  hg-challenge/SKILL.md
  hg-contest/SKILL.md
  hg-contest-convert/SKILL.md
  hg-convert/SKILL.md
  hg-solve/SKILL.md
scripts/
  install-skills.py
```

## Install skills (`scripts/install-skills.py`)

Install/symlink the bundled skills into a tool's skills directory:

```sh
python scripts/install-skills.py
python scripts/install-skills.py --tool codex --scope user
python scripts/install-skills.py --tool all --copy
```

Options:

| Flag | Values / default | Meaning |
| --- | --- | --- |
| `--tool` | `cursor` (default), `claude`, `codex`, `agents`, `opencode`, `all` | Target tool(s). `all` installs to every tool target. |
| `--scope` | `project` (default), `user` | Project-local install or user-home install. |
| `--project` | repo path (default: script's repo root) | Project containing `skills/` (used for project scope). |
| `--copy` | off | Copy skill directories instead of creating symlinks. |
| `--force` | off | Replace an existing real directory at destination (symlinks are replaced normally). |

Target directories:

| Tool | Project scope | User scope |
| --- | --- | --- |
| `cursor` | `.cursor/skills` | `~/.cursor/skills` |
| `claude` | `.claude/skills` | `~/.claude/skills` |
| `codex` | `.codex/skills` | `~/.codex/skills` |
| `agents` | `.agents/skills` | `~/.agents/skills` |
| `opencode` | `~/.config/opencode/skills` | `~/.config/opencode/skills` (always this path) |

Notes:

- Default mode creates symlinks to `skills/<name>` in this repo; use `--copy` when the tool cannot follow symlinks.
- `opencode` is always installed to `~/.config/opencode/skills` even when `--scope project` is selected.
- The repo `.gitignore` ignores installed skill directories (`.claude/`, `.codex/`, `.cursor/`, `.agents/skills/`).

## Skill usage guidance

- Prefer skills when an agent is doing a matching workflow (author challenge, solve, contest, convert). The skill should still use `hg` commands for lint/build/run/verify/push/deploy.
- `hg-solve` must prove the solve path (`hg challenge verify` / solve loop) rather than hardcoding flags.
- Conversion skills should preserve the review/decision trail (`.hg/convert` workspace) until release.

## See also

- [CLI reference](cli.md)
- [Testing](testing.md)
- [Conversion](convert.md)
