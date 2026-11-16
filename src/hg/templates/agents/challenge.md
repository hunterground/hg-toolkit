# Conversion

This directory is one challenge. It was written by `hg challenge convert` or `hg contest convert`. Continue the conversion from the generated state. DO not restart the initial conversion or load a convert skill to repeat decisions already made by the program. Follow the recorded decisions and continue from the generated scaffold.

The program writes the first `challenge.yaml` and Dockerfiles. Do not edit those files to skip a finding. Do not edit the parent `contest.yaml`, contest README, inventory, or contest draft.

You own only this challenge directory. If this challenge belongs to a contest, the contest coordinator owns contest-level decisions and validation. Do not edit sibling challenge directories or parent contest files.


## Source

The original challenge is `.hg/convert/snapshot` in this directory. Read it from there and leave it unchanged.

`.hg/run.json` is a local run. Releasing the snapshot does not remove it.

Do not release this challenge's snapshot independently when it belongs to a contest. The contest coordinator owns aggregate release. For a standalone conversion, release only when the user explicitly authorizes it and the applicable completion checks have passed.

The release command removes `.hg/convert` only:

```sh
hg challenge convert --release --id <slug> --dest <contest>
```

## Format

`hg challenge lint` is the checker. Unknown keys fail. A container or scenario layout comes from `hg bases describe`. Do not copy a field, a port, a flag path, or an image pin from a sample contest.

Generated challenges stay `metadata.state: hidden`. Dynamic flags are injected by `hg`. Do not bake a flag value into source, images, or the report. Solvers and writeups stay in `private/`.

Keep the original source immutable. A missing author, date, points, flag, digest, or architecture stays unresolved. A source fact the schema cannot represent, such as dynamic scoring, a VM, or an external service, stays unresolved.

## Exit 2

The scaffold command prints one JSON object. Exit 2 writes no `challenge.yaml` for this challenge. The snapshot and `decision.draft.json` are in `.hg/convert`. The JSON field `decision` is the draft path. 

Answer findings only in this directory's draft. A blank `""` or `null` is not an answer. Resume reads it when `--decision` is omitted. `--decision` uses that file instead. This does not copy the source again. 

```sh
hg challenge convert --resume --id <slug> --dest <contest>
```

Pass `--contest` on the challenge command when the first run did not store it.

Each finding has `disposition`. `choose` and `map` are the findings to answer. Set the finding's `key`. A `choose` value must be one of `choices`. A `map` value must fit the schema. `stop` has no accepting key: report it and leave this challenge out. `note` is already accepted. Do not answer it.

A challenge decision may set `author`, `base`, `builder`, `candidate`, `category`, `description`, `entry`, `flag`, `handout`, `install`, `packages`, `platform`, `player`, `sidecars`, `slug`, `solver`, `title`, and `version`. Keys left out stay as proposed. Never set `user`, `entrypoint`, or `from`. `version` is `latest` or a release such as `7.2`. `latest` keeps the catalog default tag. A resume that changes `base`, `packages`, `install`, `entry`, `builder`, or `version` replaces `services/`. Finish those decisions before porting.

On `multiple-bases`, set `base` to one of `choices`. `evidence` is keyed by base name. `kind` is `dependency`, `prose`, `source`, `image`, or `binary`. On `no-base`, run `hg bases search`. On `category`, set `category` to one of `choices`. A static challenge takes its category from the parent directory when that name is `web`, `crypto`, `pwn`, `osint`, `mobile`, `blockchain`, `foren`, `forensic`, `forensics`, `rev`, `re`, or `reversing`. `misc` still needs a decision. On `handout`, set `handout` to one of `choices`. `entry` names the file the base loads. `install` kinds are `pip`, `npm`, `composer`, and `apt`. `flag` is `{path, type, service}`: `dynamic` for a container, `static` or `regex` for a handout. `player` is required when more than one service publishes a port. `sidecars` is `name@sha256:<64 hex>`. `platform-unknown` sets `platform` to `unchecked`.

A compiled challenge has a builder and a runtime base. The builder produces the executable. The base serves it. `go.mod` or `*.go` uses `builder/go`. `Cargo.toml` uses `builder/rust`. `pom.xml`, `build.gradle`, or `*.java` uses `builder/java`. `*.c`, `*.cpp`, or `CMakeLists.txt` uses `builder/cpp`. `build.zig` uses `builder/zig`. `foundry.toml` uses `builder/foundry`. `Scarb.toml` uses `builder/scarb`. `Anchor.toml` uses `builder/anchor`. A foreign architecture named in the Dockerfile uses `builder/cpp-cross`. HTTP source uses `base/web-native`. Java with Spring uses `base/web-spring`, and other Java uses `base/java`. A raw TCP program uses `base/pwn-socat`. `builder/cpp-cross` uses `base/pwn-qemu`. The chain builders use `base/eth`, `base/cairo`, and `base/solana`. An ELF or a jar already in the tree needs no builder. `needs-builder` is a note. `multiple-builders` sets `builder` to one of `choices`. `builder-base` sets `base` to one of `choices`. The written Dockerfile is `FROM <builder> AS build`, then `FROM` the catalog base, then `COPY --from=build` of the executable.

`alpine-packages` means the last stage used `apk`. `suggestions` maps a known Alpine name to a Debian name: `build-base` to `build-essential`, `openssl-dev` to `libssl-dev`, and `py3-*` to `python3-*`. Choose one Debian name, or an omission, for each name in `alpine`, and omit every name in `provided`. An unmapped name stays a question. When `opaque` is true, the finding is `stop`.

`runtime-version` sets `version` to one of `choices`. `runtime-default` and `runtime-locked` are notes. A locked PHP release is written as that catalog tag, for example `base/web-php-apache:7.2`, even when the tag is not published yet. A missing tag is `base-unpublished` on the convert result and leaves `build.fromDigest` unset. Strict lint, build, and verify still wait for the image.

Exit 1 from an invalid command or an illegal decision value can be resumed once with a legal value. A `stop` finding ends this challenge. Do not retry it with a weaker decision. A flag left in application source and a flag whose exact bytes are not `flag{}`, `hg{}`, or `ctf{}` are `stop`.

## After the tree exists

Read `spec.runtime` and follow that kind. Finish every `choose` and `map` finding and the last resume before either path.

From this directory the first command is:

```sh
hg challenge lint
```

### Static

`spec.runtime` is `static`. Players download `spec.files` and submit a `static` or `regex` flag. There is no container and no instance. Do not port a Dockerfile. Do not call `hg challenge run` or `hg challenge solve`.

A tree whose `spec.files` use `source: staging` finishes at lint. The handout is already in the tree.

When `private/build.sh` contains `build.sh is a stub`, replace that script. `hg challenge build` must write every `spec.files` name under `dist/`. The only inputs are the files under `private/upstream/`. Do not invent player files. Then run:

```sh
hg challenge lint
hg challenge build
```

This path ends when lint passes, or when lint and build pass if the handout script was replaced. This is implementation porting completion, not necessary full challenge verification. Leave `hg challenge verify` until the solver and writeup section says to run it.

### Instance

`spec.runtime` is `container` or `scenario`. Players spawn an instance and read a dynamic flag that `hg` injects. `container` is one image or a small set. `scenario` is a multi-daemon image.

The written `services/<name>/Dockerfile` and the files copied beside it are the template for the chosen base. Port the service tree from `.hg/convert/snapshot` into that template. Edit the destination Dockerfile and the other files in the service build context so the image lints, builds, and passes the health check. Keep the last stage on the catalog base already pinned in the manifest. Do not set `USER` or `ENTRYPOINT` in the final stage. Do not bake a flag. Do not copy `private/`. Do not hand-edit `build.fromDigest` or `challenge.yaml` to get past a finding.

Then run:

```sh
hg challenge build
hg challenge run
```

A resume that leaves `base`, `packages`, `install`, `entry`, `builder`, and `version` unchanged keeps that port. `--force` replaces `services/`.

When `hg challenge run` reports `health check timed out`, fix that service tree. Set `install` and `entry` and resume only when those decisions are wrong, and do that before relying on a port.

This path ends at `hg challenge build` and `hg challenge run`. Leave `hg challenge verify` until the solver and writeup section says to run it.

### Solver and writeup

Do not create or replace `private/solve.sh` or `private/writeup.md` unless the instruction explicitly asks for a solver, a writeup, or both. Leave an absent file and a stub as they are. A solver and a writeup copied from the source stay as they are. A missing or stub file is not a reason to write one, and it is not a reason to run `hg challenge verify`.

When the instruction asks, follow the `hg-solve` skill for each named file and leave the other file untouched. The only edit allowed in `challenge.yaml` is setting `spec.scripts.test` to `private/solve.sh` when that key is absent and the instruction asked for a solver.

`hg challenge verify` runs only after both files are real. For a static challenge it is strict lint, the handout script when `scripts.build` is set, and the solver. It does not start a container. For an instance it is strict lint, the image build, run, and the solver, then it removes the instance. A static check is `hg challenge verify`. An instance check is `hg challenge run`, then `hg challenge solve`, then `hg challenge verify`.

If solver and writeup work was not requested, report that full verification was not performed rather than creating either file to satisfy the verification gate.

Instance `build`, `run`, and `verify` for different ids may run together. Two tests of the same id stay serial, because container and network names come from that id.

## Completion report

When the challenge belongs to a contest, report the result to the contest coordinator. Include:

- Challenge ID and directory.
- Conversion outcome: accepted, stopped, or blocked.
- Whether all challenge-level findings were resolved.
- Whether implementation porting is complete.
- Which checks passed: lint, build, run, and verify, as applicable.
- Whether solver and writeup work was requested and completed.
- Any unresolved source facts, unsupported features, or blockers.

Do not report a challenge as fully verified unless `hg challenge verify` passed. Do not release the snapshot; the contest coordinator owns aggregate release.