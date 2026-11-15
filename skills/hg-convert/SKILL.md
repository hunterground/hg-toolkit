---
name: hg-convert
description: Convert one challenge with hg challenge convert. Answer exit 2 when the destination has no AGENTS.md yet. When AGENTS.md is in the destination, stop and let that file continue.
---

# Convert one challenge

Infer the source, id, author, contest, and destination from what the user supplied. Ask for any of those that are missing. Do not invent an author or a destination.

Install once from the hg-toolkit repository:

```sh
pip install -e .
```

`--dest` must already be a contest directory with `contest.yaml`. Create that contest with `hg contest scaffold` or `hg contest convert` before this command.

```sh
hg challenge convert <source> --id <slug> --contest <contest> --author "<name>" --auto --dest <path>
```

`<source>` is a local directory, a git URL, or a tar or zip archive. `.` is the current directory. A source starts the conversion. The command prints one JSON object. When `--dest` is set, the snapshot is `<dest>/<id>/.hg/convert/snapshot`. Five resumes is the bound. The same finding code on the next resume ends the run. Report the last JSON.

## Exit 2

Exit 2 writes `decision.draft.json` under `.hg/convert` when `--dest` is set, and in the state workspace otherwise. The JSON field `decision` is its path. `challenge.yaml` is not written until the findings are answered. Each finding has `disposition`:

- `choose` or `map`: set that finding's `key` in the draft. A `choose` value must be one of `choices`. A `map` value must fit the schema. Use `suggestions` for Alpine names and leave every unmapped name as a question. Do not invent a base, a package, or a digest.
- `stop`: no key can close it. Stop and report the finding.
- `note`: already accepted. Do not answer it.

A blank `""` or `null` is not an answer. `"packages": []` means install nothing. Keys left out stay as proposed. Never set `user`, `entrypoint`, or `from`. When every open finding is `choose` or `map`, write the draft and resume once:

```sh
hg challenge convert --resume --id <slug> --dest <contest>
```

Pass `--contest` when the first run did not store it. Resume does not copy the source again.

`multiple-bases` evidence is keyed by base name. `kind` is `dependency`, `prose`, `source`, `image`, or `binary`. `no-base` means run `hg bases search` and set `base` to a catalog name. `platform-unknown` sets `platform` to `unchecked`. `alpine-packages` with `opaque: true` is `stop`. `flag-in-source`, `flag-format`, `host-mount`, `unsupported-runtime`, `no-candidate`, and `missing-flag` are `stop`.

`runtime-version` sets `version` to `latest` or the upstream release in `choices`. `latest` is the catalog default. `runtime-default` and `runtime-locked` are notes. A locked release is written as `base/<name>:<version>` even when that tag is not published yet. The convert result then lists it under `base-unpublished` and omits `build.fromDigest`. Strict lint, build, and verify still wait for the image.

A compiled challenge has a builder and a runtime base. The builder produces the executable. The base serves it. `go.mod` or `*.go` uses `builder/go`. `Cargo.toml` uses `builder/rust`. `pom.xml`, `build.gradle`, or `*.java` uses `builder/java`. `*.c`, `*.cpp`, or `CMakeLists.txt` uses `builder/cpp`. `build.zig` uses `builder/zig`. `foundry.toml` uses `builder/foundry`. `Scarb.toml` uses `builder/scarb`. `Anchor.toml` uses `builder/anchor`. A foreign architecture named in the Dockerfile uses `builder/cpp-cross`.

HTTP source uses `base/web-native`. Java with Spring uses `base/web-spring`, and other Java uses `base/java`. A raw TCP program uses `base/pwn-socat`. `builder/cpp-cross` uses `base/pwn-qemu`. The chain builders use `base/eth`, `base/cairo`, and `base/solana`. An ELF or a jar already in the tree needs no builder. `needs-builder` is a note. `multiple-builders` sets `builder` to one of `choices`. `builder-base` sets `base` to one of `choices`. The written Dockerfile is `FROM <builder> AS build`, then `FROM` the catalog base, then `COPY --from=build` of the executable.

## Exit 1

Resume once when the JSON says the command or a decision value is invalid. Write a legal value and resume. Stop when the finding is `stop`. Do not retry with a weaker decision.

## After the command

When the destination has `AGENTS.md`, stop. That file is the rest of the conversion. The written tree is the template that contract ports into. The original snapshot stays at `<dest>/<id>/.hg/convert/snapshot` until `hg challenge convert --release`.

Without `--dest`, the workspace `tree/` is the challenge and `snapshot/` is its sibling. Continue from `AGENTS.md` in `tree/` when that file is present.
