"""Infer a compile image and the runtime base that receives its executable."""

from pathlib    import Path
from hg.catalog import find_builder


_SKIP = {".git", ".hg", "build", "dist", "node_modules", "target", "vendor"}
_TEXT = 200_000
_NATIVE = {"builder/cpp", "builder/cpp-cross", "builder/go", "builder/rust", "builder/zig"}
_OWNED = {
    "base/nodejs",
    "base/nodejs-socat",
    "base/php",
    "base/python",
    "base/python-gmpy2",
    "base/python-numpy",
    "base/python-socat",
    "base/ruby",
    "base/web-django",
    "base/web-express",
    "base/web-fastapi",
    "base/web-flask",
    "base/web-nginx",
    "base/web-openresty",
    "base/web-php-apache",
    "base/web-php-nginx",
    "base/web-rails",
    "base/web-sinatra",
    "base/web-tomcat",
    "base/web-uwsgi",
}
_FOREIGN = ("aarch64", "arm64", "mips", "riscv")
_HTTP    = ("net/http", "listenandserve", "gin.", "echo.", "fiber.", "actix", "axum", "rocket::", "http.server")
_TCP     = ("net.listen(", "socket(", "bind(", "accept(")


## Helper Functions ------------------------------------------------------------
def _walk(context: Path):
    if not context.is_dir():
        return

    for path in context.rglob("*"):
        if not path.is_file():
            continue
        if any(part in _SKIP for part in path.relative_to(context).parts):
            continue
        yield path


def _rel(context: Path, path: Path) -> str:
    return path.relative_to(context).as_posix()


def _named(context: Path, name: str) -> list[Path]:
    return [path for path in _walk(context) if path.name == name]


def _suffixed(context: Path, suffixes: set[str]) -> list[Path]:
    return [path for path in _walk(context) if path.suffix.lower() in suffixes]


def _elf(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 4:
        return False
    return path.read_bytes()[:4] == b"\x7fELF"


def _read(path: Path) -> str:
    if path.stat().st_size > _TEXT:
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _source_text(context: Path) -> str:
    chunks = []
    for path in _walk(context):
        if path.suffix.lower() not in {".go", ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".zig", ".java", ".toml", ".gradle", ".kts", ".xml"}:
            continue
        chunks.append(_read(path).lower())
    return "\n".join(chunks)


def _evidence(context: Path, paths: list[Path], kind: str) -> list[dict]:
    return [{"kind": kind, "file": _rel(context, path)} for path in paths]


def _foreign(dockerfile: str, context: Path) -> bool:
    text = dockerfile.lower()
    if any(token in text for token in _FOREIGN):
        return True
    for path in _walk(context):
        name = path.name.lower()
        if any(token in name for token in _FOREIGN):
            return True
    return False


def _service(text: str) -> str:
    """http, tcp, both, or empty."""
    http = any(token in text for token in _HTTP)
    tcp  = any(token in text for token in _TCP)
    if http and tcp:
        return "both"
    if http:
        return "http"
    if tcp:
        return "tcp"
    return ""


def _native_bases(kind: str, builder: str) -> list[str]:
    if builder == "builder/cpp-cross":
        return ["base/pwn-qemu"]
    if kind == "both":
        return ["base/web-native", "base/pwn-socat"]
    if kind == "tcp":
        return ["base/pwn-socat"]
    if kind == "http":
        return ["base/web-native"]
    if builder in {"builder/cpp", "builder/zig"}:
        return ["base/pwn-socat"]
    return ["base/web-native"]


def _hit(builder: str, bases: list[str], evidence: list[dict]) -> dict:
    return {"builder": builder, "bases": bases, "evidence": evidence}


def _layout(base_name: str) -> tuple[str, str]:
    if base_name == "base/web-native":
        return "/out/web", "/app/web"
    if base_name in {"base/pwn-qemu", "base/pwn-qemu-system", "base/pwn-socat", "base/pwn-xinetd"}:
        return "/out/pwn", "/app/pwn"
    if base_name in {"base/java", "base/web-spring"}:
        return "/out/app.jar", "/app/app.jar"
    if base_name in {"base/cairo", "base/eth", "base/solana"}:
        return "/out", "/app/out"
    return "/out/app", "/app/app"


## Main Functions --------------------------------------------------------------
def detect_toolchains(context: Path, dockerfile: str = "") -> list[dict]:
    """One hit per language family that still needs a compile."""
    text = _source_text(context)
    kind = _service(text)
    hits: list[dict] = []

    anchor = _named(context, "Anchor.toml")
    if anchor:
        hits.append(_hit("builder/anchor", ["base/solana"], _evidence(context, anchor, "dependency")))

    foundry = _named(context, "foundry.toml")
    if foundry:
        hits.append(_hit("builder/foundry", ["base/eth"], _evidence(context, foundry, "dependency")))

    scarb = _named(context, "Scarb.toml")
    if scarb:
        hits.append(_hit("builder/scarb", ["base/cairo"], _evidence(context, scarb, "dependency")))

    go_mods  = _named(context, "go.mod")
    go_files = _suffixed(context, {".go"})
    if (go_mods or go_files) and not any(_elf(path) for path in _walk(context)):
        evidence = _evidence(context, go_mods or go_files[:1], "dependency" if go_mods else "source")
        hits.append(_hit("builder/go", _native_bases(kind, "builder/go"), evidence))

    cargos = _named(context, "Cargo.toml")
    if cargos and not any(_elf(path) for path in _walk(context)):
        hits.append(_hit("builder/rust", _native_bases(kind, "builder/rust"), _evidence(context, cargos, "dependency")))

    zig = _named(context, "build.zig") or _suffixed(context, {".zig"})
    if zig and not any(_elf(path) for path in _walk(context)):
        hits.append(_hit("builder/zig", _native_bases(kind, "builder/zig"), _evidence(context, zig[:1], "source")))

    java_mark = _named(context, "pom.xml") + _named(context, "build.gradle") + _named(context, "build.gradle.kts")
    java_files = _suffixed(context, {".java"})
    jars = _suffixed(context, {".jar"})
    if (java_mark or java_files) and not jars:
        spring = "spring" in text
        bases = ["base/web-spring"] if spring else ["base/java"]
        evidence = _evidence(context, java_mark or java_files[:1], "dependency" if java_mark else "source")
        hits.append(_hit("builder/java", bases, evidence))

    c_files = _suffixed(context, {".c", ".cc", ".cpp", ".cxx"})
    cmake = _named(context, "CMakeLists.txt")
    if (c_files or cmake) and not any(_elf(path) for path in _walk(context)):
        builder = "builder/cpp-cross" if _foreign(dockerfile, context) else "builder/cpp"
        evidence = _evidence(context, cmake or c_files[:1], "source")
        hits.append(_hit(builder, _native_bases(kind, builder), evidence))

    return hits


def stage_for(builder: str, base_name: str) -> dict:
    """The compile command and the path the runtime base copies."""
    name = find_builder(builder).name
    artifact, dest = _layout(base_name)
    if name == "builder/cpp":
        flags = "--static --no-pie " if dest.endswith("/pwn") else ""
        run = f"hg-cc {flags}-o {artifact} ."
    elif name == "builder/cpp-cross":
        run = "hg-cc --target aarch64 --static --no-pie -o /out/pwn ."
        artifact, dest = "/out/pwn", "/app/pwn"
    elif name == "builder/go":
        run = f"hg-go -o {artifact} ."
    elif name == "builder/rust":
        run = f"hg-rust -o {artifact} ."
    elif name == "builder/zig":
        run = f"hg-zig -o {artifact} ."
    elif name == "builder/java":
        run = "hg-java -o /out/app.jar"
        artifact, dest = "/out/app.jar", "/app/app.jar" if base_name != "base/web-spring" else "/app/app.jar"
        if base_name == "base/web-spring":
            dest = "/app/app.jar"
    elif name == "builder/foundry":
        run, artifact, dest = "hg-forge", "/out", "/app/out"
    elif name == "builder/scarb":
        run, artifact, dest = "hg-scarb", "/out", "/app/out"
    elif name == "builder/anchor":
        run, artifact, dest = "hg-anchor", "/out", "/app/out"
    else:
        run = f"hg-build -o {artifact} ."
    return {
        "builder":        name,
        "build_run":      run,
        "artifact":       artifact,
        "artifact_dest":  dest,
    }


def resolve_toolchain(context: Path, dockerfile: str, base_names: list[str]) -> dict:
    """
    The compile decision for this context.

    A framework base already owns the process, so no builder is added.
    """
    empty = {"needs": False, "builder": "", "builders": [], "base": "", "bases": [], "base_for": {}, "evidence": []}
    if any(name in _OWNED for name in base_names):
        return empty

    hits = detect_toolchains(context, dockerfile)
    if not hits:
        return empty

    builders = []
    for hit in hits:
        if hit["builder"] not in builders:
            builders.append(hit["builder"])
    evidence = [item for hit in hits for item in hit["evidence"]]
    if len(builders) > 1:
        shared = ""
        first = hits[0]["bases"]
        if len(first) == 1 and all(hit["bases"] == first for hit in hits):
            shared = first[0]
        base_for = {
            hit["builder"]: hit["bases"][0]
            for hit in hits
            if len(hit["bases"]) == 1
        }
        return {
            "needs":     True,
            "builder":   "",
            "builders":  builders,
            "base":      shared,
            "bases":     [shared] if shared else [],
            "base_for":  base_for,
            "evidence":  evidence,
        }

    bases = hits[0]["bases"]
    return {
        "needs":     True,
        "builder":   builders[0],
        "builders":  builders,
        "base":      bases[0] if len(bases) == 1 else "",
        "bases":     bases,
        "base_for":  {},
        "evidence":  evidence,
    }
