"""
Bases and builders the local toolkit knows about.

Match the public base-images an author should know.
A base with `template` set can be scaffolded in this cut.
A builder is a compile-stage image, pulled and retagged like a base.
"""

from collections.abc    import Iterable
from dataclasses        import dataclass
from hg.errors          import ToolError
import re

# match the HunterGround strict slug rules for slug, with 3..64 characters.
ID_RE     = re.compile(r"^(?=.{3,64}$)[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
ID_HINT   = "^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$ and be 3..64 characters"
# Compose service names stay short (`db`, `web`); they are not platform slugs.
MEMBER_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
PLATFORMS = ("linux/amd64", "linux/arm64")

# Docker Hub org that publishes these images.
HUB_NAMESPACE = "hunterground"

# Backend categories. misc and range are local-only.
CATEGORIES = frozenset(
    {"web", "reversing", "pwn", "forensic", "crypto", "osint", "mobile", "blockchain"}
)

# Source group directories that mean a platform category. misc does not.
CATEGORY_FOLDERS = {
    "web":          "web",
    "crypto":       "crypto",
    "pwn":          "pwn",
    "osint":        "osint",
    "mobile":       "mobile",
    "blockchain":   "blockchain",
    "foren":        "forensic",
    "forensic":     "forensic",
    "forensics":    "forensic",
    "rev":          "reversing",
    "re":           "reversing",
    "reversing":    "reversing",
}


def category_from_folder(name: str) -> str:
    """The platform category for a source group directory, or an empty string."""
    return CATEGORY_FOLDERS.get(name.strip().lower(), "")


## Definitions -----------------------------------------------------------------
@dataclass(frozen=True)
class Port:
    name:           str
    container:      int
    protocol:       str  = "tcp"
    publish:        bool = True


@dataclass(frozen=True)
class Base:
    name:                 str
    image:                str
    description:          str
    template:             str       | None = None
    reason:               str       | None = None
    category:             str              = "misc"
    runtime:              str              = "container"
    member:               str              = "web"
    ports:          tuple[Port, ...]       = ()
    health_type:          str              = "tcp"
    health_port:          int       | None = None
    health_path:          str       | None = None
    connection:           str              = "{url}"
    flag_path:            str              = "/app/flag.txt"
    flag_owner:           str              = "ctf:ctf"
    flag_mode:            str              = "0400"
    memory_mb:            int              = 128
    cpu_mhz:              int              = 200
    platforms:      tuple[str, ...]        = PLATFORMS
    build_args:     tuple[tuple[str, str], ...] = ()
    extra_inspect:  tuple[str, ...]        = ()
    placement:            str       | None = None
    versions:       tuple[str, ...]        = ()

    @property
    def entry_port(self) -> str:
        if self.ports:
            return self.ports[0].name
        return "tcp"


@dataclass(frozen=True)
class Builder:
    """A compile-stage image published on the hub and retagged locally."""

    name:             str
    image:            str
    platforms:  tuple[str, ...] = PLATFORMS
    note:             str       = ""


## Constants -------------------------------------------------------------------
# Column widths shared by the header and every row, so the two stay aligned.
# ``NOTE`` is the last column and is not padded: it is the only free-form one.
BASE_WIDTHS  = (24, 10, 28)
BASE_HEADER  = ("BASE", "STATUS", "LISTEN", "NOTE")


## Helper Functions ------------------------------------------------------------
def _arg_name(image_name: str) -> str:
    prefix, leaf = image_name.split("/", 1)
    bits         = [prefix, *leaf.split("-")]
    return "_".join(bit.upper() for bit in bits) + "_IMAGE"


def _base(
    name:                     str,
    *,
    description:              str,
    template:                 str   | None = None,
    reason:                   str   | None = None,
    category:                 str          = "misc",
    runtime:                  str          = "container",
    member:                   str          = "web",
    ports:              tuple[Port, ...]   = (),
    health_type:              str          = "tcp",
    health_port:              int   | None = None,
    health_path:              str   | None = None,
    connection:               str          = "{url}",
    flag_path:                str          = "/app/flag.txt",
    flag_owner:               str          = "ctf:ctf",
    flag_mode:                str          = "0400",
    memory_mb:                int          = 128,
    cpu_mhz:                  int          = 200,
    platforms:          tuple[str, ...]    = PLATFORMS,
    extra_inspect:      tuple[str, ...]    = (),
    extra_build_args:   tuple[tuple[str, str], ...] = (),
    placement:                str   | None = None,
    versions:           tuple[str, ...]    = (),
) -> Base:
    """Create the entry for base image."""
    image = f"{name}:latest"
    build_args = ((_arg_name(name), image),) + extra_build_args
    return Base(
        name            = name,
        image           = image,
        description     = description,
        template        = template,
        reason          = reason,
        category        = category,
        runtime         = runtime,
        member          = member,
        ports           = ports,
        health_type     = health_type,
        health_port     = health_port if health_port is not None else (ports[0].container if ports else None),
        health_path     = health_path,
        connection      = connection,
        flag_path       = flag_path,
        flag_owner      = flag_owner,
        flag_mode       = flag_mode,
        memory_mb       = memory_mb,
        cpu_mhz         = cpu_mhz,
        platforms       = platforms,
        build_args      = build_args,
        extra_inspect   = extra_inspect,
        placement       = placement,
        versions        = versions,
    )


def _http(name: str, port: int, **kwargs) -> Base:
    return _base(
        name,
        category    = "web",
        ports       = (Port("http", port),),
        health_type = "http",
        health_path = "/",
        connection  = "{url}",
        **kwargs,
    )


def _tcp(name: str, **kwargs) -> Base:
    return _base(
        name,
        member      = "app",
        ports       = (Port("tcp", 5000),),
        connection  = "nc {host} {port}",
        **kwargs,
    )


# Releases a PHP base may be pinned to. :latest stays the image hg bases pull fetches.
PHP_VERSIONS = ("8.4", "8.3", "8.2", "8.1", "7.4", "7.2", "7.1", "7.0", "5.6")


BASES: tuple[Base, ...] = (
    _http("base/web-nginx",         80,
        description = "Static files served by nginx from /app/html. Use it for HTML and JS with no backend (e.g. PHP).",
        template    = "web-nginx",
        flag_owner  = "nginx:nginx",
    ),
    _http("base/web-php-nginx",     80,
        description = "PHP-FPM behind nginx. App files go in /app/html. Use it to run PHP web apps/services with nginx.",
        template    = "web-php-nginx",
        versions    = PHP_VERSIONS,
    ),
    _http("base/web-php-apache",    80,
        description = "PHP on Apache. App files go in /app/html. Use it to run PHP web apps/services with Apache HTTPD.",
        template    = "web-php-apache",
        versions    = PHP_VERSIONS,
    ),
    _http("base/web-flask",       5000,
        description = "A Flask app loaded as /app/app.py on port 5000. Use it to run Flask web apps/services.",
        template    = "web-flask",
    ),
    _http("base/web-fastapi",     8000,
        description = "A FastAPI app loaded as /app/app.py on port 8000. Use it to run FastAPI web apps/services.",
        template    = "web-fastapi",
    ),
    _http("base/web-express",     8000,
        description = "An Express app on port 8000. Use it to run ExpressJS web apps/services.",
        template    = "web-express",
    ),
    _http("base/web-sinatra",     4567,
        description = "A Sinatra app loaded as /app/app.rb on port 4567.",
        template    = "web-sinatra",
    ),
    _http("base/web-django",      8000,
        description = "A Django app on port 8000.",
        template    = "web-django",
        memory_mb   = 384,
        cpu_mhz     = 500,
    ),
    _http("base/web-uwsgi",       8080,
        description = "A Python WSGI app served by uWSGI on port 8080.",
        template    = "web-uwsgi",
        memory_mb   = 256,
        cpu_mhz     = 400,
    ),
    _http("base/web-openresty",     80,
        description = "OpenResty, nginx with Lua, on port 80. App files go in /app/html. Use it to run OpenResty web apps/services.",
        template    = "web-openresty",
        memory_mb   = 256,
        cpu_mhz     = 400,
    ),
    _http("base/web-rails",       3000,
        description = "A Rails app on port 3000.",
        template    = "web-rails",
        memory_mb   = 512,
        cpu_mhz     = 500,
    ),
    _http("base/web-tomcat",      8080,
        description = "A Java servlet container on port 8080. Use it to run Java web apps/services with Tomcat.",
        template    = "web-tomcat",
        memory_mb   = 768,
        cpu_mhz     = 1000,
    ),
    _http("base/web-spring",      8080,
        description = "A Spring Boot jar loaded as /app/app.jar on port 8080. Use it to run Spring Boot web apps/services.",
        template    = "web-spring",
        memory_mb   = 768,
        cpu_mhz     = 1000,
    ),
    _http("base/web-native",      8080,
        description = "One native binary or script copied to /app on port 8080. Use it for a Go or Rust HTTP server.",
        template    = "web-native",
    ),
    _tcp("base/pwn-socat",
        description = "One ELF at /app/pwn, wrapped by socat on port 5000. Use it to run a native ELF binary as a TCP service.",
        template    = "pwn-socat",
        category    = "pwn",
    ),
    _tcp("base/pwn-xinetd",
        description = "One ELF wrapped by xinetd on port 5000. Use it to run a native ELF binary as a TCP service.",
        template    = "pwn-xinetd",
        category    = "pwn",
    ),
    _tcp("base/pwn-qemu",
        description = "User-mode qemu on port 5000. Use it to run a executable of different architecture on QEMU emulation.",
        template    = "pwn-qemu",
        category    = "pwn",
        memory_mb   = 256,
        cpu_mhz     = 400,
    ),
    _tcp("base/pwn-qemu-system",
        description = "A full qemu guest on port 5000. Use it to run a executable of different architecture on QEMU emulation.",
        template    = "pwn-qemu-system",
        category    = "pwn",
        memory_mb   = 512,
        cpu_mhz     = 1000,
    ),
    _tcp("base/python-socat",
        description = "A Python TCP service loaded as /app/chall.py and wrapped by socat on port 5000. Use it to run Python scripts.",
        template    = "python-socat",
    ),
    _tcp("base/python-gmpy2",
        description = "Python with gmpy2 for crypto, wrapped by socat on port 5000.",
        template    = "python-gmpy2",
        category    = "crypto",
        memory_mb   = 512,
        cpu_mhz     = 500,
    ),
    _tcp("base/python-numpy",
        description = "Python with numpy, wrapped by socat on port 5000.",
        template    = "python-numpy",
        memory_mb   = 512,
        cpu_mhz     = 500,
    ),
    _tcp("base/nodejs-socat",
        description = "A Node.js TCP service loaded as /app/chall.js and wrapped by socat on port 5000. Use it to run Node.js scripts.",
        template    = "nodejs-socat",
    ),
    # Language runtime bases. 8080 is only a default for `hg challenge scaffold`;
    # the versioned tag is chosen in the challenge Dockerfile via the build arg
    # (for example base/java pinned with `JAVA_VERSION=8`).
    _http("base/java",   8080,
        description = "A Java runtime on port 8080. The Dockerfile pins the version with JAVA_VERSION. Use it to run Java app as service.",
        template    = "java",
        memory_mb   = 512,
        cpu_mhz     = 500,
    ),
    _http("base/python", 8080,
        description = "A Python runtime on port 8080. Runtime only without service handler (e.g. socat)",
        template    = "python",
    ),
    _http("base/nodejs", 8080,
        description = "A Node.js runtime on port 8080. Runtime only without service handler (e.g. socat)",
        template    = "nodejs",
    ),
    _http("base/ruby",   8080,
        description = "A Ruby runtime on port 8080. Runtime only without service handler (e.g. socat)",
        template    = "ruby",
    ),
    _http("base/php",    8080,
        description = "A PHP runtime on port 8080. Runtime only without service handler (e.g. socat)",
        template    = "php",
        versions    = PHP_VERSIONS,
    ),
    _base("base/eth",
        description = "An Ethereum chain. HTTP is on port 8080 and RPC is on port 8545. The flag is /flag.",
        template    = "eth",
        category    = "blockchain",
        member      = "chain",
        ports       = (Port("http", 8080), Port("rpc", 8545)),
        health_port = 8545,
        flag_path   = "/flag",
        memory_mb   = 1024,
        cpu_mhz     = 1000,
    ),
    _base("base/cairo",
        description = "A Cairo and Starknet chain. HTTP is on port 8080 and RPC is on port 5050. The flag is /flag.",
        template    = "cairo",
        category    = "blockchain",
        member      = "chain",
        ports       = (Port("http", 8080), Port("rpc", 5050)),
        health_port = 5050,
        flag_path   = "/flag",
        memory_mb   = 1024,
        cpu_mhz     = 1000,
    ),
    _base("base/solana",
        description = "A Solana chain on linux/amd64. HTTP is on port 8080 and RPC is on port 8899. The flag is /flag.",
        template    = "solana",
        category    = "blockchain",
        member      = "chain",
        ports       = (Port("http", 8080), Port("rpc", 8899)),
        health_port = 8899,
        flag_path   = "/flag",
        memory_mb   = 1024,
        cpu_mhz     = 1000,
        platforms   = ("linux/amd64",),
    ),
    _base("bot/xss-puppet",
        description = "A companion browser bot for an XSS challenge. It is not a scaffold template. The report port is unpublished.",
        category    = "web",
        reason      = "companion service, not a primary challenge base",
        ports       = (Port("report", 3000, publish=False),),
        memory_mb   = 2048,
        cpu_mhz     = 500,
    ),
    _base("range/root",
        description = "A scenario host template. It is not a scaffold template. Scaffold range/debian instead.",
        category    = "range",
        runtime     = "scenario",
        member      = "box",
        reason      = "host template in this cut is range/debian",
        health_type = "ready-file",
        health_path = "/run/hg/ready",
        connection  = "",
        flag_path   = "/flag",
        flag_owner  = "root:root",
        memory_mb   = 256,
        cpu_mhz     = 500,
        placement   = "kata",
    ),
    _base("range/debian",
        description      = "A Debian scenario host with SSH on port 22. The player connects with ssh. The flag is /flag.",
        template         = "range-debian",
        category         = "range",
        runtime          = "scenario",
        member           = "box",
        ports            = (Port("ssh", 22),),
        health_type      = "ready-file",
        health_path      = "/run/hg/ready",
        connection       = "ssh -p {port} player@{host}",
        flag_path        = "/flag",
        flag_owner       = "root:root",
        memory_mb        = 256,
        cpu_mhz          = 500,
        extra_inspect    = ("range/pack/sshd:latest",),
        extra_build_args = (("RANGE_PACK_SSHD_IMAGE", "range/pack/sshd:latest"),),
        placement        = "kata",
    ),
)

BY_NAME   = {base.name:  base for base in BASES}
BY_IMAGE  = {base.image: base for base in BASES}
ALLOWLIST = frozenset(BY_IMAGE)


def _builder(
    name:                 str,
    *,
    note:                 str       = "",
    platforms:      tuple[str, ...] = PLATFORMS,
) -> Builder:
    return Builder(
        name        = name,
        image       = f"{name}:latest",
        platforms   = platforms,
        note        = note,
    )


BUILDERS: tuple[Builder, ...] = (
    _builder("builder/common",      note = "shared compile helpers"),
    _builder("builder/cpp",         note = "gcc, clang, cmake"),
    _builder("builder/cpp-cross",   note = "GNU cross gcc and sysroots"),
    _builder("builder/rust",        note = "rustc and cargo"),
    _builder("builder/go",          note = "Go with cgo"),
    _builder("builder/java",        note = "Temurin JDK, Maven, Gradle"),
    _builder("builder/zig",         note = "zig and zig cc"),
    _builder("builder/foundry",     note = "forge"),
    _builder("builder/scarb",       note = "scarb and starknet-devnet"),
    _builder("builder/kafel",       note = "kafel to BPF"),
    _builder("builder/anchor",      note = "Anchor and Agave", platforms = ("linux/amd64",)),
)

BY_BUILDER_NAME  = {builder.name:  builder for builder in BUILDERS}
BY_BUILDER_IMAGE = {builder.image: builder for builder in BUILDERS}


def _short_names(items: Iterable[Base | Builder]) -> list[str]:
    """
    The leaf names a user may type, dropping any that are ambiguous.

    ``find_base`` accepts the short form (`debian` for `range/debian`) only
    when it resolves to one base, so a name that would be rejected is not
    offered. 
    ``find_builder`` uses the same rule (`cpp` for `builder/cpp`).
    """
    leaves = [item.name.split("/", 1)[-1] for item in items]
    return sorted(name for name in set(leaves) if leaves.count(name) == 1)


def _listen(base: Base) -> str:
    if base.ports:
        return " ".join(
            f"{port.container}/{port.protocol}" + ("" if port.publish else " unpublished")
            for port in base.ports
        )
    if base.health_type == "ready-file":
        return "ready-file"
    return "-"


def _record(base: Base) -> dict:
    return {
        "name":         base.name,
        "category":     base.category,
        "runtime":      base.runtime,
        "status":       "scaffold" if base.template else "later",
        "listen":       _listen(base),
        "connection":   base.connection,
        "description":  base.description,
    }


_TOKEN = re.compile(r"[a-z0-9]+")
# A whole-query hit on the name outranks the same hit on the description.
# A token hit follows the same order. Edit distance adds at most 8.
_NAME_QUERY = 100
_DESC_QUERY = 40
_NAME_TOKEN = 30
_DESC_TOKEN = 10
_DISTANCE   = 8


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)

    previous = list(range(len(right) + 1))
    for index, char in enumerate(left, 1):
        current = [index]
        for column, other in enumerate(right, 1):
            insert = current[column - 1] + 1
            delete = previous[column] + 1
            swap   = previous[column - 1] + (char != other)
            current.append(min(insert, delete, swap))
        previous = current
    return previous[-1]


def _score(query: str, base: Base) -> int:
    """
    Substring match plus the best edit distance.

    The query is compared with the full name and the leaf. Each query token
    is compared with each description token. ``d`` adds ``max(0, 8 - d)``.
    """
    folded       = query.strip().lower()
    name         = base.name.lower()
    leaf         = name.split("/", 1)[-1]
    description  = base.description.lower()
    query_tokens = _tokens(folded)
    name_tokens  = set(_tokens(name))
    description_tokens = set(_tokens(description))

    score = 0
    if folded in name or folded in leaf:
        score += _NAME_QUERY
    if folded in description:
        score += _DESC_QUERY
    for token in query_tokens:
        if token in name_tokens:
            score += _NAME_TOKEN
        if token in description_tokens:
            score += _DESC_TOKEN

    best: int | None = None
    for target in (name, leaf):
        distance = _levenshtein(folded, target)
        best = distance if best is None else min(best, distance)
    for token in query_tokens:
        for word in description_tokens:
            distance = _levenshtein(token, word)
            best = distance if best is None else min(best, distance)

    if best is not None:
        score += max(0, _DISTANCE - best)
    return score


## Main Functions --------------------------------------------------------------
def hub_ref(image: str) -> str:
    """
    Docker Hub reference for a base tag.

    `base/web-nginx:latest` becomes `hunterground/base-web-nginx:latest`.
    The registry path is flattened: every `/` becomes `-`.
    """
    name, sep, tag = image.partition(":")
    leaf = name.replace("/", "-")
    return f"{HUB_NAMESPACE}/{leaf}{sep}{tag}" if sep else f"{HUB_NAMESPACE}/{leaf}"


def challenge_image_name(
    category:       str,
    challenge_id:   str,
    member:         str,
    *,
    multiple:       bool,
) -> str:
    """
    Generate a registry image name without a tag.

    One image is `challenges/<category>/<id>`. 
    Several images suffix the member: `challenges/<category>/<id>-<member>`.
    """
    slug = f"{challenge_id}-{member}" if multiple else challenge_id
    return f"challenges/{category}/{slug}"


def base_for_image(image: str) -> Base | None:
    """
    Resolve a FROM image to a catalog base.

    `base/ruby:latest` matches directly. A version tag such as
    `base/ruby:2.7` matches the same base; the challenge manifest's
    `fromDigest` selects the built image.
    """
    found = BY_IMAGE.get(image)
    if found is not None:
        return found

    name, sep, tag = image.rpartition(":")
    if not sep or "/" in tag or not tag or "@" in image:
        return None

    return BY_IMAGE.get(f"{name}:latest")


def find_base(name: str) -> Base:
    key = name.strip()
    if key in BY_NAME:
        return BY_NAME[key]

    matches = [base for base in BASES if base.name.split("/", 1)[-1] == key]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        known = ", ".join(base.name for base in BASES)
        raise ToolError(f"unknown base {name!r}. Known bases: {known}")

    names = ", ".join(base.name for base in matches)
    raise ToolError(f"base {name!r} is ambiguous: {names}")


def require_template(name: str) -> Base:
    base = find_base(name)
    if base.template is None:
        raise ToolError(f"{base.name} has no template in this cut: {base.reason}")
    return base


def base_names() -> list[str]:
    """Every base name, in the short form `hg bases pull` accepts."""
    return _short_names(BASES)


def templates() -> list[str]:
    """
    Short names of bases that have a scaffold template.

    Only a base with a template can scaffold an image tree, and `scaffold`
    refuses the rest before writing. ``none`` is not a base; ``scaffold_bases``
    adds it for the scaffold flag.
    """
    return _short_names(base for base in BASES if base.template)


def scaffold_bases() -> list[str]:
    """The names ``hg challenge scaffold --base`` accepts, including ``none``."""
    return sorted((*templates(), "none"))


def base_records(name: str | None = None) -> dict:
    """
    One catalog record, or every record.

    ``name`` is the short or full form ``find_base`` accepts. The result is
    ``{"bases": [...]}`` so a caller can print one JSON object.
    """
    bases = BASES if name is None else (find_base(name),)
    return {"bases": [_record(base) for base in bases]}


def search_bases(query: str) -> dict:
    """
    Rank bases by a query against the name and the description.

    An empty query is an error. A query that scores nothing returns
    ``{"bases": []}``. Each hit is a catalog record plus ``score``.
    """
    text = query.strip()
    if not text:
        raise ToolError("search query is empty")

    ranked: list[tuple[int, str, dict]] = []
    for base in BASES:
        score = _score(text, base)
        if score <= 0:
            continue
        ranked.append((score, base.name, _record(base) | {"score": score}))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return {"bases": [record for _, _, record in ranked]}


def base_rows() -> list[tuple[str, str, str, str]]:
    """
    The catalog as rows for a caller that wants to style the columns.

    Returns `(name, status, listen, note)`. `status` is `scaffold` when a
    template exists and `later` otherwise. `note` is the description.
    The caller decides the color; `format_bases` is the plain-text rendering
    of the same rows.
    """
    rows: list[tuple[str, str, str, str]] = []
    for base in BASES:
        record = _record(base)
        rows.append((record["name"], record["status"], record["listen"], record["description"]))
    return rows


def base_header() -> tuple[str, str, str, str]:
    """The column labels for `base_rows`, padded to `BASE_WIDTHS`."""
    return (
        f"{BASE_HEADER[0]:<{BASE_WIDTHS[0]}}",
        f"{BASE_HEADER[1]:<{BASE_WIDTHS[1]}}",
        f"{BASE_HEADER[2]:<{BASE_WIDTHS[2]}}",
        BASE_HEADER[3],
    )


def builder_for_image(image: str) -> Builder | None:
    """
    Resolve a FROM image to a catalog builder.

    `builder/cpp:latest` matches directly. Another tag on the same name
    matches that builder too.
    """
    found = BY_BUILDER_IMAGE.get(image)
    if found is not None:
        return found

    name, sep, tag = image.rpartition(":")
    if not sep or "/" in tag or not tag or "@" in image:
        return None

    return BY_BUILDER_IMAGE.get(f"{name}:latest")


def find_builder(name: str) -> Builder:
    key = name.strip()
    if key in BY_BUILDER_NAME:
        return BY_BUILDER_NAME[key]

    matches = [builder for builder in BUILDERS if builder.name.split("/", 1)[-1] == key]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        known = ", ".join(builder.name for builder in BUILDERS)
        raise ToolError(f"unknown builder {name!r}. Known builders: {known}")

    names = ", ".join(builder.name for builder in matches)
    raise ToolError(f"builder {name!r} is ambiguous: {names}")


def builder_names() -> list[str]:
    """Every builder name, in the short form `hg builders pull` accepts."""
    return _short_names(BUILDERS)


def builder_rows() -> list[tuple[str, str, str]]:
    """
    The builder catalog as rows for a caller that wants to style the columns.

    Returns `(name, platforms, note)`.
    """
    return [
        (builder.name, ", ".join(builder.platforms), builder.note)
        for builder in BUILDERS
    ]


def format_bases() -> str:
    header = base_header()
    lines = [f"{header[0]} {header[1]} {header[2]} {header[3]}"]
    for name, status, listen, note in base_rows():
        lines.append(
            f"{name:<{BASE_WIDTHS[0]}} {status:<{BASE_WIDTHS[1]}} "
            f"{listen:<{BASE_WIDTHS[2]}} {note}"
        )
    return "\n".join(lines)
