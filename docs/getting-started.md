---
title: Getting started
description: Install hg, check prerequisites with hg doctor, log in with a staff session or API token, and manage config, updates, and versions.
order: 10
---

# Getting started

## Requirements

- **Python 3.11 or newer.** `hg doctor` marks anything older as a `fail`.
- **Docker Engine with Buildx** for `container` and `scenario` challenges: scaffold reads base manifest digests through Docker, `hg challenge build` runs `docker buildx build`, and `run`/`verify` start containers. Static challenges do not need Docker.
- **Git** for `hg challenge lint --strict` git checks, git URL sources in `hg challenge convert`, and `hg update`.
- **An OS keychain backend for Python `keyring`** (optional): when no usable keyring backend exists, credentials are stored in a `0600` file under your config directory.

## Install

From a clone of `hg-toolkit`:

```sh
git clone https://github.com/hunterground/hg-toolkit.git
cd hg-toolkit
python3 -m pip install -e .
```

To also install test dependencies (`pytest`):

```sh
python3 -m pip install -e '.[dev]'
```

You can also install from a built wheel (`python3 -m pip install dist/hg_toolkit-*.whl`) or directly from GitHub without a checkout:

```sh
python3 -m pip install git+https://github.com/hunterground/hg-toolkit.git
```

All of these put `hg` on your `PATH`. Wheel builds bundle this documentation inside the package, so `hg docs` works even when `hg` is not installed from a git checkout. Verify the install:

```sh
hg --version
hg version
hg doctor
```

## Check your environment with `hg doctor`

`hg doctor` checks local prerequisites and prints a status table (`ok`, `warn`, `fail`). It exits `1` if any check is `fail` and `0` otherwise (`warn` never fails the command). `--json` prints a JSON object with `version`, `release`, `ok`, and `checks`.

| Check | `ok` | `warn` | `fail` |
| --- | --- | --- | --- |
| `python` | Python >= 3.11 | never | Python < 3.11 |
| `docker` | `docker` found on `PATH` | `docker` not installed | never |
| `docker-daemon` | `docker info` succeeds | skipped because `docker` is not installed | `docker` is installed but the daemon is unreachable |
| `docker-buildx` | `docker buildx version` succeeds | skipped because `docker` is not installed | `docker` is installed but Buildx fails |
| `git` | `git --version` succeeds | `git` not found on `PATH` | never (unless `git --version` fails) |
| `keyring` | OS keychain backend available | no usable keychain; secrets fall back to a local file | never |
| `login` | Stored profile found (`<email> @ <url>`) | no stored profile | never |
| `workspace` | `challenge.yaml` or `contest.yaml` in current directory | neither file in current directory | never |

Note that `login` checks the stored profile in the config directory; setting `HG_ACCESS_TOKEN` alone leaves `login` at `warn`. `workspace` only looks in the current directory.

## Where commands look for a challenge or contest

Most challenge commands accept `--path <dir>` (default: the current working directory). The path must itself contain `challenge.yaml` (or be the path to a `challenge.yaml` file). `hg` does **not** walk up parent directories to find a manifest.

Contest commands similarly accept `--path <dir>` and require `contest.yaml` directly in that directory (or `--path` pointing at the `contest.yaml` file). Inside a contest tree, pass `--path` explicitly for a child challenge (`--path ./web-note-01`) or the contest root (`--path ..`).

## Log in to the platform

Staff and publishing commands talk to `https://api.hunterground.io` by default. There are two ways to authenticate.

### Staff session with email and password

```sh
hg login --email staff@example.com
hg whoami
hg whoami --json
```

`hg login --email` prompts for your password (the password is never stored). It creates a staff session and stores the session tokens in the OS keychain when available, or in `credentials.json` otherwise.

### API token

Create an API token (`hgt_...`) in the HunterGround admin console, then either store it locally:

```sh
hg login --token
hg whoami
```

or pass it per command or in CI without storing anything:

```sh
HG_ACCESS_TOKEN=hgt_xxxxxxxxxxxx hg challenge push --path ../web-note-01
```

`hg login --token` prompts for the token, checks it against the server (a read of `/api/v1/challenge-images`), requires it to start with `hgt_` with no whitespace, then stores it and prints its display prefix. `hg whoami` prints `auth` (`api token`) and `prefix` when authenticated by API token (checking the token against `/api/v1/challenge-images`, since `/api/v1/internal/me` is outside API token scope); for a staff session it prints `email`, `username`, and `role`. `--json` prints the underlying dictionary.

Important behavior of credentials and tokens:

- `HG_ACCESS_TOKEN` takes precedence over any stored login. While it is set, the session talks to `HG_API_URL` (or the default origin), not the stored profile's URL, and ignores stored credentials. An `hgt_...` value is treated as an API token; any other non-empty value is treated as a session access token. `HG_ACCESS_TOKEN` is never written to the keychain or config files.
- `hg logout` removes a stored API token **only from this machine**; the token remains valid on the server until you revoke it in the admin console. For a staff session, `hg logout` calls the server logout endpoint (ignoring errors if the session already expired) and deletes local credentials. If `HG_ACCESS_TOKEN` is set in your shell, unset it before running `hg logout` so the command operates on your stored profile and origin.
- `hg login` accepts a hidden `--url` option to log in against a non-default API origin.

### API origin validation

`HG_API_URL` and the origin saved by login must be an HTTP(S) origin only: scheme plus host (and optional port), with no path, query string, fragment, or embedded user credentials. `https://` is required except for `localhost` and `127.0.0.1` (`http://127.0.0.1:8000` is accepted for local development). Non-conforming URLs are rejected with an error.

## Config directory and environment variables

`hg` stores its config and state in standard user directories:

- Config directory: `$XDG_CONFIG_HOME/hg`, or `~/.config/hg` when `XDG_CONFIG_HOME` is unset.
  - `config.json`: non-secret profile (`url`, `email`, `auth` method).
  - OS keychain: session tokens or stored API token when a working `keyring` backend is installed.
  - `credentials.json`: fallback secret store used when no keyring is available (or keyring writes fail). Created with mode `0600`; the config directory is created with mode `0700`.

Environment variables recognized by `hg`:

| Variable | Effect |
| --- | --- |
| `HG_API_URL` | Overrides the platform API origin for sessions (and for `HG_ACCESS_TOKEN` auth). Must pass origin validation. |
| `HG_ACCESS_TOKEN` | Bearer token used instead of stored credentials. An `hgt_...` value is treated as an API token; other values are treated as a session access token. Not persisted. |
| `HG_REGISTRY` | Default Docker Hub namespace (user or organization) for `hg images push` when `--namespace` is omitted. |
| `HG_STATE_HOME` | Overrides the root state directory used by conversion workspaces (default `$XDG_STATE_HOME/hg/convert` or `~/.local/state/hg/convert`). |
| `XDG_CONFIG_HOME` | Base directory for `hg` config; defaults to `~/.config`. |
| `XDG_STATE_HOME` | Base directory for `hg` state; defaults to `~/.local/state`. |

Docker credentials are separate: `hg` never runs `docker login` for you. Run `docker login` yourself before `hg images push` or pushing to a private registry, and configure GitHub credentials or `gh auth` for pushing to GitHub.

## Update the toolkit

For an editable install from a git checkout, `hg update` pulls the latest code and refreshes the package metadata:

```sh
hg update --check   # fetch and report how many commits behind, changing nothing
hg update           # git pull --ff-only and refresh the editable install
```

Options:

| Flag | Default | Meaning |
| --- | --- | --- |
| `--check` | off | Fetch and report behind count only; do not modify files or reinstall |
| `--remote` | `origin` | Git remote to fetch and pull from |
| `--branch` | current branch | Branch to pull |
| `--force` | off | Allow pulling even when the checkout has uncommitted changes |
| `--skip-install` | off | Pull only; skip `python -m pip install --no-deps -e .` |
| `--json` | off | Print the structured update result as JSON |

`hg update` locates the checkout that provides the running `hg` package (a git work tree containing `pyproject.toml`), runs `git fetch` and `git pull --ff-only <remote> <branch>`, and refreshes the editable install using the same Python interpreter (`sys.executable`) unless `--skip-install` is given. It refuses to pull over a dirty working tree unless `--force` is passed. Without `git`, it fails. For a wheel or non-git install it explains the manual alternative (`python3 -m pip install --upgrade git+https://github.com/hunterground/hg-toolkit.git`) instead of pulling.

## Show the version

| Command | Output |
| --- | --- |
| `hg --version` | Bare version string with program name (`hg 0.2.0`), from `argparse` |
| `hg version` | Release banner: version, codename, commit, Python version, and platform |
| `hg version --short` | `hg 0.2.0` single line |
| `hg version --json` | Release metadata dictionary plus `installed_version` (distribution metadata version) |

## Shell completion

`hg completion` generates completion scripts for Bash, Zsh, and Fish directly from the command tree. See [Shell completion](toolkit.md#shell-completion) for setup lines, and the [CLI reference](cli.md) for every command and flag.
