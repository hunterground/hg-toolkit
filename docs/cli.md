---
title: CLI reference
description: Every hg command, option, and example, generated from the argument parser.
order: 80
---

# CLI reference

This page is generated from the `hg` argument parser (`src/hg/cli/parsers/`) by
`src/hg/docsite/cliref.py`. Every command also accepts `-h` / `--help`, and `hg --version`
prints the toolkit version. Shell completion is available via `hg completion`
(see [Shell completion](toolkit.md#shell-completion)).

## Command groups

- [`hg docs`](#hg-docs): Read, export, or serve the toolkit documentation
- [`hg bases`](#hg-bases): List, describe, search, pull, or remove base images
- [`hg builders`](#hg-builders): List, pull, or remove builder images
- [`hg images`](#hg-images): List or push challenge images
- [`hg challenge`](#hg-challenge): Scaffold, check, run, and publish a challenge
- [`hg contest`](#hg-contest): Scaffold, check, and deploy a contest

### Account commands

| Command | Description |
| --- | --- |
| [`hg login`](#hg-login) | Sign in with a password or store an API token |
| [`hg logout`](#hg-logout) | Sign out and remove the stored token |
| [`hg whoami`](#hg-whoami) | Show the signed-in account |

### Toolkit commands

| Command | Description |
| --- | --- |
| [`hg version`](#hg-version) | Show the toolkit version |
| [`hg doctor`](#hg-doctor) | Check local authoring prerequisites |
| [`hg update`](#hg-update) | Update hg from GitHub with git pull |

### Shell commands

| Command | Description |
| --- | --- |
| [`hg completion`](#hg-completion) | Print a shell completion script |

## Account

### `hg login`

Sign in with a password or store an API token.

```sh
hg login [options]
```

Options:

| Option | Description |
| --- | --- |
| `--email <email>` | Account email |
| `--token` | Prompt for an API token |

```sh
hg login --email staff@example.com
hg login --token
```

### `hg logout`

Sign out and remove the stored token.

```sh
hg logout
```

```sh
hg logout
```

### `hg whoami`

Show the signed-in account.

```sh
hg whoami [options]
```

Options:

| Option | Description |
| --- | --- |
| `--json` | Print the account as JSON |

```sh
hg whoami
```

## Toolkit

### `hg version`

Show the toolkit version.

```sh
hg version [options]
```

Options:

| Option | Description |
| --- | --- |
| `--short` | Print only the program name and version |
| `--json` | Print release metadata as JSON |

```sh
hg version
hg version --short
hg version --json
```

### `hg doctor`

Check local authoring prerequisites and environment.

```sh
hg doctor [options]
```

Options:

| Option | Description |
| --- | --- |
| `--json` | Print the report as JSON |

```sh
hg doctor
```

### `hg update`

Update hg from GitHub with git pull and refresh the editable install.

```sh
hg update [options]
```

Options:

| Option | Description |
| --- | --- |
| `--check` | Fetch and report whether updates are available without pulling or installing |
| `--remote <remote>` | Git remote to pull from. Defaults to origin |
| `--branch <branch>` | Branch to pull. Defaults to the checkout's current branch |
| `--force` | Pull even when the toolkit checkout has uncommitted changes |
| `--skip-install` | Skip the pip install -e refresh after git pull |
| `--json` | Print the update result as JSON |

```sh
hg update
hg update --check
```

## Shell

### `hg completion`

Print the shell completion script for bash, zsh, or fish.

```sh
hg completion <shell>
```

| Argument | Description |
| --- | --- |
| `<shell>` | bash, zsh, or fish |

```sh
eval "$(hg completion bash)"
```

## `hg contest`

Scaffold, check, and deploy a contest.

```sh
hg contest scaffold --id spring-2026 --type open --dest ../spring-2026
```

### `hg contest add-challenge`

Link a challenge that is already on the platform.

```sh
hg contest add-challenge <slug> <slug> [options]
```

| Argument | Description |
| --- | --- |
| `<slug>` | Contest slug |
| `<slug>` | Platform challenge slug |

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Local challenge tree. Points then default to metadata.value |
| `--points <points>` | Contest points. Required when --path is omitted |
| `--sort-order <order>` | Position in the contest. Defaults to 0 |

```sh
hg contest add-challenge acme-2026 web-xss-01 --points 250
```

### `hg contest challenges`

List discovered challenges, order, and points.

```sh
hg contest challenges [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Contest directory. Defaults to the current directory |
| `--json` | Print challenges as JSON |

```sh
hg contest challenges --path ../spring-2026
```

### `hg contest convert`

Turn a repository of challenges into a contest.

```sh
hg contest convert [<source>] [options]
```

| Argument | Description |
| --- | --- |
| `[<source>]` | directory, git URL, or archive. Starts a conversion |

Options:

| Option | Description |
| --- | --- |
| `--id <id>` | workspace name. On --resume, the workspace created by the start command. On start, defaults to --contest or the source directory name |
| `--resume` | continue the workspace named by --id. Omit the source |
| `--contest <contest>` | contest id. Defaults to the slug of the source directory name |
| `--author <name>` | author recorded for converted challenges |
| `--decision <decision>` | JSON file of finding decisions for --resume |
| `--auto` | apply safe challenge defaults and stop on the rest |
| `--release` | remove .hg/convert for this contest after verify |
| `--dest <dir>` | contest tree to create or extend |
| `--title <title>` | Contest title when the contest is new. Defaults to the contest id |
| `--type <type>` | open, mini-open, public-competition, private-competition, or hiring-test |
| `--starts-at <time>` | Start time, RFC 3339. Defaults to tomorrow 00:00 local |
| `--ends-at <time>` | End time, RFC 3339. Defaults to 7 days after the start |
| `--description <text>` | Contest description when the contest is new |
| `--participation <mode>` | individual or team, when the contest type allows it |
| `--beside` | write the contest beside the source directory instead of --dest |
| `--state <state>` | directory that contains the run, instead of the default state root |
| `--force` | overwrite existing destination files |
| `--ref <ref>` | git branch, tag, or commit to check out when source is a git URL |
| `--subdir <subdir>` | subdirectory inside a git clone to convert |
| `--no-ci` | skip the GitHub Actions build workflow |

```sh
hg contest convert ./challenges \
--contest picoctf-2024 \
--author "Ada" \
--dest ../picoctf-2024 \
--starts-at 2026-04-01T00:00:00Z \
--ends-at 2026-04-03T00:00:00Z
hg contest convert --resume --id picoctf-2024 --decision decision.json --dest ../picoctf-2024
```

### `hg contest create`

Create a draft contest on the platform.

```sh
hg contest create [options]
```

Required options:

| Option | Description |
| --- | --- |
| `--slug <slug>` | Contest slug |
| `--title <title>` | Contest title |
| `--starts-at <time>` | Start time, RFC 3339 (2026-04-01T00:00:00Z) |
| `--ends-at <time>` | End time, RFC 3339 |
| `--type <type>` | open, mini-open, public-competition, private-competition, or hiring-test |

Options:

| Option | Description |
| --- | --- |
| `--description <text>` | Contest description |
| `--rules <text>` | Contest rules |
| `--participation <mode>` | individual or team. Defaults to the type's default |

```sh
hg contest create \
--type private-competition \
--slug acme-2026 \
--title "Acme 2026" \
--starts-at 2026-04-01T00:00:00Z \
--ends-at 2026-04-03T00:00:00Z
```

### `hg contest deploy`

Push the contest, its challenges, and their handouts.

```sh
hg contest deploy [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Contest directory. Defaults to the current directory |

```sh
hg contest deploy --path ../spring-2026
```

### `hg contest digest`

Print the canonical contest manifest digest.

```sh
hg contest digest [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Contest directory. Defaults to the current directory |

```sh
hg contest digest --path ../spring-2026
```

### `hg contest lint`

Check contest.yaml and every challenge in it.

```sh
hg contest lint [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Contest directory. Defaults to the current directory |
| `--strict` | Also run strict lint on every challenge |

```sh
hg contest lint --path ../spring-2026
```

### `hg contest publish`

Publish a contest so players can see it.

```sh
hg contest publish <slug>
```

| Argument | Description |
| --- | --- |
| `<slug>` | Contest slug |

```sh
hg contest publish spring-2026
```

### `hg contest scaffold`

Write a contest tree from a type.

```sh
hg contest scaffold [options]
```

Required options:

| Option | Description |
| --- | --- |
| `--id <id>` | Contest id, stored as metadata.id |
| `--type <type>` | open, mini-open, public-competition, private-competition, or hiring-test |
| `--starts-at <time>` | Start time, RFC 3339, when the contest is new |
| `--ends-at <time>` | End time, RFC 3339, when the contest is new |
| `--dest <dir>` | Directory to create |

Options:

| Option | Description |
| --- | --- |
| `--title <title>` | Contest title when the contest is new. Defaults to the contest id |
| `--description <text>` | Contest description when the contest is new |
| `--rules <text>` | Contest rules |
| `--participation <mode>` | individual or team. Defaults to the type's default |
| `--no-ci` | Skip the GitHub Actions build workflow |

```sh
hg contest scaffold \
--id spring-2026 \
--title "Spring 2026" \
--type open \
--starts-at 2026-04-01T00:00:00Z \
--ends-at 2026-04-03T00:00:00Z \
--dest ../spring-2026
```

## `hg bases`

List, describe, search, pull, or remove the base images this toolkit knows.

```sh
hg bases pull
```

### `hg bases clean`

Remove every base image pulled onto this machine.

```sh
hg bases clean
```

```sh
hg bases clean
```

### `hg bases describe`

Print one base, or every base, as JSON.

```sh
hg bases describe [<name>]
```

| Argument | Description |
| --- | --- |
| `[<name>]` | Base to describe. Defaults to every base |

```sh
hg bases describe web-nginx
```

### `hg bases list`

List the base images this toolkit knows.

```sh
hg bases list [options]
```

Options:

| Option | Description |
| --- | --- |
| `--json` | Print bases as JSON |

```sh
hg bases list
```

### `hg bases pull`

Pull base images from Docker Hub and retag them locally.

```sh
hg bases pull [<name>...]
```

| Argument | Description |
| --- | --- |
| `[<name>...]` | Base to pull. Repeat to pull several. Defaults to every base |

```sh
hg bases pull web-nginx
```

### `hg bases remove`

Remove base images pulled onto this machine.

```sh
hg bases remove <name>...
```

| Argument | Description |
| --- | --- |
| `<name>...` | Base to remove. Repeat to remove several |

```sh
hg bases remove web-nginx
```

### `hg bases search`

Rank bases by a query against the name and the description.

```sh
hg bases search <query>
```

| Argument | Description |
| --- | --- |
| `<query>` | Words or a name to match |

```sh
hg bases search nginx
```

## `hg builders`

List, pull, or remove the builder images this toolkit knows.

```sh
hg builders pull
```

### `hg builders clean`

Remove every builder image pulled onto this machine.

```sh
hg builders clean
```

```sh
hg builders clean
```

### `hg builders list`

List the builder images this toolkit knows.

```sh
hg builders list [options]
```

Options:

| Option | Description |
| --- | --- |
| `--json` | Print builders as JSON |

```sh
hg builders list
```

### `hg builders pull`

Pull builder images from Docker Hub and retag them locally.

```sh
hg builders pull [<name>...]
```

| Argument | Description |
| --- | --- |
| `[<name>...]` | Builder to pull. Repeat to pull several. Defaults to every builder |

```sh
hg builders pull cpp
```

### `hg builders remove`

Remove builder images pulled onto this machine.

```sh
hg builders remove <name>...
```

| Argument | Description |
| --- | --- |
| `<name>...` | Builder to remove. Repeat to remove several |

```sh
hg builders remove cpp
```

## `hg images`

List or push challenge images to the author's public registry.

```sh
hg images push --namespace xathrya
```

### `hg images list`

List each built image, its local tag, and the published reference.

```sh
hg images list [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--json` | Print images as JSON |

```sh
hg images list
```

### `hg images push`

Push built images and record their registry digests.

```sh
hg images push [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--namespace <namespace>` | Docker Hub user or org. Defaults to HG_REGISTRY |

```sh
hg images push --namespace xathrya
```

## `hg challenge`

Scaffold, check, run, and publish a challenge.

```sh
hg challenge scaffold --base web-nginx --id web-xss-01 --dest ../web-xss-01
```

### `hg challenge build`

Build the challenge images with docker buildx and load them.

```sh
hg challenge build [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |

```sh
hg challenge build --path ../web-xss-01
```

### `hg challenge clean`

Stop the challenge and remove its local image.

```sh
hg challenge clean [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |

```sh
hg challenge clean --path ../web-xss-01
```

### `hg challenge convert`

Turn a directory, git URL, or archive into a challenge tree.

```sh
hg challenge convert [<source>] [options]
```

| Argument | Description |
| --- | --- |
| `[<source>]` | directory, git URL, or archive. Starts a conversion |

Required options:

| Option | Description |
| --- | --- |
| `--id <id>` | run name. On --resume, the workspace created by the start command |

Options:

| Option | Description |
| --- | --- |
| `--resume` | continue the workspace named by --id. Omit the source |
| `--state <state>` | directory that contains the run, instead of the default state root |
| `--author <name>` | author recorded in metadata.author |
| `--contest <contest>` | contest slug associated with the converted challenge |
| `--beside` | write the challenge beside the source directory instead of --dest |
| `--force` | overwrite an existing destination challenge directory |
| `--ref <ref>` | git branch, tag, or commit to check out when source is a git URL |
| `--subdir <subdir>` | subdirectory inside a git clone to convert |
| `--decision <decision>` | JSON file of finding decisions for --resume |
| `--auto` | apply safe finding defaults and stop on the rest |
| `--release` | remove .hg/convert for this challenge after verify |
| `--dest <dir>` | existing contest directory to copy the challenge into |

```sh
hg challenge convert ./some-challenge --id web-login --author "Ada" --contest picoctf-2024 --auto
hg challenge convert --resume --id web-login --decision decision.json --dest ../picoctf-2024
```

### `hg challenge digest`

Print the canonical manifest digest.

```sh
hg challenge digest [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |

```sh
hg challenge digest --path ../web-xss-01
```

### `hg challenge env`

Show the CHALLENGE_* environment the solver receives for a running graph.

```sh
hg challenge env [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--json` | Print the environment as JSON |

```sh
hg challenge env --path ../web-xss-01 --json
```

### `hg challenge exec`

Run a command or open a shell in a running challenge container.

```sh
hg challenge exec [<member>] [--] [options]
```

| Argument | Description |
| --- | --- |
| `[<member>]` | Container or member name. Defaults to the only container |
| `[--]` | Command to run after --. Defaults to an interactive sh shell |

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--no-tty` | Do not allocate a TTY; useful for non-interactive commands |

```sh
hg challenge exec --path ../web-xss-01 web -- sh
```

### `hg challenge fmt`

Normalize challenge.yaml formatting without changing its meaning.

```sh
hg challenge fmt [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--check` | Only check whether challenge.yaml is formatted, without writing |

```sh
hg challenge fmt --path ../web-xss-01
```

### `hg challenge lint`

Check a local challenge tree.

```sh
hg challenge lint [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--strict` | Also require base digests, a real writeup and solver, and git checks |
| `--fix` | Repair script hygiene warnings: executable bit, CRLF endings, and missing shebang |
| `--json` | Print errors and warnings as JSON |

```sh
hg challenge lint --path ../web-xss-01
```

### `hg challenge logs`

Show logs from local challenge containers.

```sh
hg challenge logs [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--container <container>` | Container or member name. Defaults to all challenge containers |
| `--tail <tail>` | Number of lines from the end of logs to show |
| `-f, --follow` | Follow log output |

```sh
hg challenge logs --path ../web-xss-01 --tail 100
```

### `hg challenge material`

Upload the player handout.

```sh
hg challenge material [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--file <file>` | File to upload. Defaults to spec.files from dist/ |

```sh
hg challenge material --path ../web-xss-01
```

### `hg challenge push`

Create or update the challenge on the platform.

```sh
hg challenge push [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--image <ref>` | Registry reference the orchestrator can pull |
| `--difficulty <level>` | Platform difficulty from 1 to 10. Defaults to metadata.difficulty (easy is 3, medium is 6, hard is 9) |
| `--publish` | Set the status to published. Defaults to leaving the current status, or draft on create |
| `--file <file>` | Handout to upload instead of spec.files from dist/ |

```sh
hg challenge push --path ../web-xss-01 --publish
```

### `hg challenge run`

Start the challenge and inject a random flag into each dynamic slot.

```sh
hg challenge run [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--timeout <seconds>` | Seconds to wait until the player entry is healthy. Defaults to 60 |
| `--flag <id=content>` | Override one dynamic flag's content as <id>=<content>; repeatable |

```sh
hg challenge run --path ../web-xss-01
```

### `hg challenge scaffold`

Write a new challenge tree. The default has no instance.

```sh
hg challenge scaffold [options]
```

Required options:

| Option | Description |
| --- | --- |
| `--id <id>` | Challenge id, stored as metadata.id |
| `--dest <dir>` | Directory to create |

Options:

| Option | Description |
| --- | --- |
| `--base <name>` | Base with a template, such as web-nginx or range/debian. Defaults to none |
| `--category <category>` | Platform category. Required when --base is none |
| `--title <title>` | Challenge title. Defaults to the id |
| `--author <name>` | Author name. Defaults to author |
| `--no-ci` | Skip the GitHub Actions build workflow |

```sh
hg challenge scaffold --base web-nginx --id web-xss-01 --dest ../web-xss-01
```

### `hg challenge solve`

Run the solver against a running or static challenge.

```sh
hg challenge solve [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--script <path>` | Solver to run, relative to the challenge root. Defaults to spec.scripts.test |
| `--host <host>` | Override CHALLENGE_HOST. Defaults to the host recorded by run |
| `--port <port>` | Override CHALLENGE_PORT. Defaults to the published host port |
| `--timeout <seconds>` | Seconds to wait for the solver script. Defaults to 120. Use 0 to disable |

```sh
hg challenge solve --path ../web-xss-01
```

### `hg challenge status`

Show whether the challenge containers are running.

```sh
hg challenge status [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--json` | Print status as JSON |

```sh
hg challenge status --path ../web-xss-01
```

### `hg challenge stop`

Stop the challenge started by run and keep the images.

```sh
hg challenge stop [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |

```sh
hg challenge stop --path ../web-xss-01
```

### `hg challenge verify`

Run strict lint, build, run, and confirm the solver prints the flag.

```sh
hg challenge verify [options]
```

Options:

| Option | Description |
| --- | --- |
| `--path <dir>` | Challenge directory. Defaults to the current directory |
| `--timeout <seconds>` | Seconds to wait for health before running the solver. Defaults to 60 |
| `--solver-timeout <solver-timeout>` | Seconds to wait for the solver script. Defaults to 120. Use 0 to disable |
| `--keep` | Skip cleanup; keep local containers/images after verify (useful for debugging) |
| `--flag <id=content>` | Override one dynamic flag's content as <id>=<content>; repeatable |
| `--repeat <N>` | Run the full verification N times with fresh instances. Defaults to 1 |

```sh
hg challenge verify --path ../web-xss-01 --keep
```

## `hg docs`

Read the bundled docs, export a static HTML site, or serve a local preview.

```sh
hg docs list
hg docs export --output ./docs-site
hg docs export --single-file --output toolkit-docs.html
hg docs serve --port 8080
```

### `hg docs export`

Export Markdown docs to a static HTML site or one self-contained HTML file.

```sh
hg docs export [options]
```

Options:

| Option | Description |
| --- | --- |
| `-o, --output <dir>` | Output directory, or .html file with --single-file (default: site, or hg-docs.html) |
| `--single-file` | Bundle every page into one self-contained HTML file |
| `--source <dir>` | Documentation directory override (must contain index.md) |
| `--title <title>` | Site title shown in header and page titles. Default: HunterGround Toolkit |
| `--github-base <github-base>` | Base URL for links to files outside docs/. Default: toolkit GitHub main tree |
| `--strict` | Exit with an error if any internal link or anchor is broken |
| `--json` | Print the export result as JSON |

```sh
hg docs export --output ./docs-site
hg docs export --single-file --output toolkit-docs.html
hg docs export --output ./public --strict --json
```

### `hg docs list`

List the available documentation pages.

```sh
hg docs list [options]
```

Options:

| Option | Description |
| --- | --- |
| `--source <dir>` | Documentation directory override (must contain index.md) |
| `--json` | Print the page list as JSON |

```sh
hg docs list
hg docs list --json
```

### `hg docs serve`

Serve the documentation locally, rebuilding from Markdown on each request.

```sh
hg docs serve [options]
```

Options:

| Option | Description |
| --- | --- |
| `--host <host>` | Bind address. Default: 127.0.0.1 |
| `--port <port>` | Bind port (0 picks a free port). Default: 8000 |
| `--source <dir>` | Documentation directory override (must contain index.md) |
| `--title <title>` | Site title shown in header and page titles. Default: HunterGround Toolkit |
| `--github-base <github-base>` | Base URL for links to files outside docs/. Default: toolkit GitHub main tree |
| `--open` | Open the preview URL in the default browser |

```sh
hg docs serve
hg docs serve --port 8080 --open
```

### `hg docs show`

Print a documentation page as Markdown.

```sh
hg docs show [<page>] [options]
```

| Argument | Description |
| --- | --- |
| `[<page>]` | Page slug such as index, manifest, or examples/challenge (default: index) |

Options:

| Option | Description |
| --- | --- |
| `--source <dir>` | Documentation directory override (must contain index.md) |
| `--out <file>` | Write the Markdown to a file instead of stdout |

```sh
hg docs show manifest
hg docs show examples/challenge
hg docs show cli --out ./cli.md
```
