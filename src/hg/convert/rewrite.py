"""Rewrite a Dockerfile so its last stage is an allowlisted base."""

from pathlib            import Path
from hg.catalog         import Base
from hg.errors          import fail
from hg.flags           import ACCEPTED_RE, CANDIDATE_RE, accepted, prefix_name
import json
import re


## Constants -------------------------------------------------------------------
FLAG_RE          = ACCEPTED_RE
FLAG_NAMES       = {"flag", "flag.txt", "flag.json"}
_SOURCE_SUFFIXES = {".py", ".js", ".rb", ".php", ".go", ".java", ".c", ".html", ".sh"}
_TEXT_LIMIT      = 200_000
_SKIP_PARTS      = {".git", ".hg", ".hg-harness", "node_modules"}
RUNTIME_PACKAGES = {
    "nginx",
    "nodejs",
    "npm",
    "php",
    "php-cli",
    "php-fpm",
    "python",
    "python3",
}
OWNS_PROCESS = {
    "base/nodejs-socat",
    "base/pwn-qemu",
    "base/pwn-qemu-system",
    "base/pwn-socat",
    "base/pwn-xinetd",
    "base/python-socat",
    "base/web-express",
    "base/web-fastapi",
    "base/web-flask",
    "base/web-native",
    "base/web-nginx",
    "base/web-php-apache",
    "base/web-php-nginx",
    "base/web-sinatra",
    "base/web-spring",
}
DROP_LAST     = {"CMD", "ENTRYPOINT", "EXPOSE", "HEALTHCHECK", "USER"}
DOCROOT_BASES = {"base/web-nginx", "base/web-php-apache", "base/web-php-nginx"}


## Helper Functions ------------------------------------------------------------
def _version_arg(image: str) -> str | None:
    _name, separator, tag = image.rpartition(":")
    if not separator:
        return None

    family = _name.split("/")[-1]
    match  = re.match(r"(\d+(?:\.\d+)?)", tag)
    if not match:
        return None

    version = match.group(1)
    names = {
        "php":      "PHP_VERSION",
        "python":   "PYTHON_VERSION",
        "node":     "NODE_VERSION",
        "golang":   None,
        "ruby":     "RUBY_VERSION",
        "openjdk":  "JAVA_VERSION",
        "eclipse-temurin": "JAVA_VERSION",
    }
    arg = names.get(family)
    if arg is None:
        return None
    return f"ARG {arg}={version}"


def _runtime_only(rest: str) -> bool:
    if "apt-get" not in rest or "install" not in rest:
        return False

    packages = re.findall(r"[A-Za-z0-9][A-Za-z0-9.+-]*", rest)
    noise = {
        "apt",
        "apt-get",
        "install",
        "update",
        "y",
        "yy",
        "qq",
        "no-install-recommends",
        "DEBIAN_FRONTEND",
        "noninteractive",
        "set",
        "eux",
        "rm",
        "rf",
        "var",
        "lib",
        "apt",
        "lists",
    }
    chosen = [item for item in packages if item not in noise and not item.startswith("/")]
    return bool(chosen) and all(item in RUNTIME_PACKAGES for item in chosen)


def _segments(rest: str) -> list[str]:
    parts:  list[str] = []
    buffer: list[str] = []
    quote = ""
    index = 0
    while index < len(rest):
        char = rest[index]
        if quote:
            buffer.append(char)
            if char == quote:
                quote = ""
            index += 1
            continue

        if char in {"'", '"'}:
            quote = char
            buffer.append(char)
            index += 1
            continue

        if rest.startswith("&&", index) or char == ";":
            parts.append("".join(buffer).strip())
            buffer = []
            index += 2 if rest.startswith("&&", index) else 1
            continue

        buffer.append(char)
        index += 1

    tail = "".join(buffer).strip()
    if tail:
        parts.append(tail)
    return [part for part in parts if part]


def _unquote(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in {"'", '"'}:
        return token[1:-1]
    return token


def _shell_quote(value: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_./:+@=-]+", value):
        return value
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _shell_tokens(segment: str) -> list[str] | None:
    """Split one shell segment. None means an expansion or redirect is present."""
    tokens: list[str] = []
    buffer: list[str] = []
    quote = ""
    index = 0
    while index < len(segment):
        char = segment[index]
        if quote:
            buffer.append(char)
            if char == quote:
                quote = ""
            index += 1
            continue

        if char in {"'", '"'}:
            quote = char
            buffer.append(char)
            index += 1
            continue

        if char == "#":
            break
        if char in {"$", "`", "|", ">", "<", "(", ")", "&", ";", "!", "\\"}:
            return None
        if char.isspace():
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            index += 1
            continue

        buffer.append(char)
        index += 1

    if quote:
        return None
    if buffer:
        tokens.append("".join(buffer))
    return tokens


def _last_stage(text: str) -> list[str]:
    lines = logical_lines(text)
    from_indexes = [index for index, line in enumerate(lines) if instruction(line)[0] == "FROM"]
    if not from_indexes:
        fail("Dockerfile has no FROM")
    return lines[from_indexes[-1] + 1 :]


def _flag_destination(text: str, context: Path, base: Base) -> str | None:
    """Path a source COPY used for a flag file. The file itself is not shipped."""
    found: str | None = None
    root = context.resolve()
    for line in _last_stage(text):
        name, rest = instruction(line)
        if name not in {"COPY", "ADD"} or any(token.startswith("--from") for token in rest.split()):
            continue

        parsed = parse_copy(rest)
        if parsed is None:
            continue

        sources, dest = parsed
        for source in sources:
            local = (context / source).resolve()
            try:
                local.relative_to(root)
            except ValueError:
                fail(f"COPY {source} escapes the build context")
            if local.is_file() and is_flag_file(local):
                found = dest if dest.startswith("/") else destination_for(base, Path(source).name)
            elif local.is_dir():
                for path in local.rglob("*"):
                    if path.is_file() and is_flag_file(path):
                        relative = path.relative_to(local).as_posix()
                        found = f"{dest.rstrip('/')}/{relative}" if dest.startswith("/") else destination_for(base, path.name)
    return found


def _source_files(context: Path):
    if not context.is_dir():
        return

    for path in context.rglob("*"):
        if not path.is_file() or path.name.lower() in FLAG_NAMES:
            continue
        if path.suffix.lower() not in _SOURCE_SUFFIXES:
            continue
        if path.stat().st_size > _TEXT_LIMIT:
            continue
        yield path


def _source_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def flag_in_source(context: Path) -> list[str]:
    """Paths under context whose text contains a flag-shaped literal."""
    hits: list[str] = []
    for path in _source_files(context):
        if CANDIDATE_RE.search(_source_text(path)):
            hits.append(path.relative_to(context).as_posix())
    return hits


def literal_in_source(context: Path, literal: str) -> bool:
    """True when application source contains this exact flag literal."""
    if not literal:
        return False
    return any(literal in _source_text(path) for path in _source_files(context))


def prefix_in_source(context: Path, prefix: str) -> bool:
    """True when source contains this wrapper prefix immediately before ``{``."""
    if prefix not in {"hg", "ctf"}:
        return False
    pattern = re.compile(re.escape(prefix) + r"\{", re.IGNORECASE)
    return any(pattern.search(_source_text(path)) for path in _source_files(context))


def flag_literal(path: Path) -> str:
    """First flag-shaped literal in a flag file, or an empty string."""
    if not path.is_file() or path.stat().st_size > 512:
        return ""
    match = CANDIDATE_RE.search(path.read_text(encoding="utf-8", errors="ignore"))
    return match.group(0) if match else ""


def placeholder_in(context: Path) -> str:
    """Placeholder literal from the first flag file under context."""
    if not context.is_dir():
        return ""

    for path in sorted(context.rglob("*")):
        if not path.is_file() or not is_flag_file(path):
            continue

        relative = path.relative_to(context)
        if any(part in _SKIP_PARTS or part.startswith(".") for part in relative.parts):
            continue

        literal = flag_literal(path)
        if literal:
            return literal
    return ""


def dynamic_format(context: Path, placeholder: str) -> str | None:
    """
    ``hg`` or ``ctf`` when source recovery depends on that prefix.

    A placeholder prefix alone stays the default. None means ``flag``.
    """
    if not placeholder or not accepted(placeholder):
        return None

    prefix = prefix_name(placeholder)
    if prefix in {"hg", "ctf"} and prefix_in_source(context, prefix):
        return prefix
    return None


def foreign_flag_locked(context: Path, placeholder: str) -> bool:
    """True when a non-accepted literal is also the bytes source recovers."""
    return bool(placeholder) and not accepted(placeholder) and literal_in_source(context, placeholder)


def _entry(context: Path, base: Base) -> Path | None:
    """Python file the Flask or FastAPI base loads as app:app."""
    if base.name not in _APP_BASES:
        return None

    found: list[Path] = []
    for path in context.rglob("*"):
        relative = path.relative_to(context)
        if path.is_file() and path.name in _ENTRY_NAMES and not set(relative.parts) & _SKIP_PARTS:
            found.append(path)
    found.sort(key=lambda path: (len(path.relative_to(context).parts), _ENTRY_NAMES.index(path.name)))
    for path in found:
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        if "flask" in text or "fastapi" in text:
            return path
    return found[0] if found else None


def _image_path(base: Base, relative: str) -> str:
    if base.name in DOCROOT_BASES:
        return f"/app/html/{relative}"
    return f"/app/{relative}"


def _fill(context: Path, base: Base) -> list[tuple[str, str]]:
    """Source path and the path inside the service build context."""
    entry = _entry(context, base)
    pairs: list[tuple[str, str]] = []
    if entry is not None:
        pairs.append((entry.relative_to(context).as_posix(), "app.py"))

    for path in sorted(context.rglob("*")):
        if not path.is_file():
            continue

        relative = path.relative_to(context).as_posix()
        if any(part in _SKIP_PARTS for part in Path(relative).parts):
            continue
        if path.name in _SKIP_NAMES or path.name.lower() in _SOLVER_NAMES | _WRITEUP_NAMES or is_flag_file(path):
            continue
        if entry is not None and path.resolve() == entry.resolve():
            continue
        pairs.append((relative, relative))
    if base.name == "base/pwn-socat":
        elves = [pair for pair in pairs if _elf(context / pair[0])]
        if len(elves) == 1:
            source = elves[0][0]
            pairs = [(source, "pwn") if pair[0] == source else pair for pair in pairs]
    return pairs


def _elf(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 4:
        return False
    return path.read_bytes()[:4] == b"\x7fELF"


def member_entry(entry: object, name: str = "") -> dict | None:
    """The entry object for one built member, or the single-member object."""
    if not isinstance(entry, dict) or not entry:
        return None
    if "to" in entry or "file" in entry:
        return entry
    nested = entry.get(name)
    return nested if isinstance(nested, dict) else None


def _dest_for(base: Base, destination: str) -> str:
    """Build-context path whose catalog location is destination."""
    if base.name in DOCROOT_BASES and destination.startswith("/app/html/"):
        return destination[len("/app/html/"):]
    if destination.startswith("/app/"):
        return destination[len("/app/"):]
    return Path(destination).name


def apply_entry(copies: list[tuple[str, str]], base: Base, entry: dict | None) -> list[tuple[str, str]]:
    """Rename the file the decision named onto the path that base loads."""
    if not entry or not (entry.get("file") or entry.get("to")):
        return copies
    wanted = entry.get("file") or ""
    dest = _dest_for(base, entry["to"]) if entry.get("to") else ""
    updated: list[tuple[str, str]] = []
    matched = False
    for source, current in copies:
        if wanted and (source == wanted or Path(source).name == wanted):
            updated.append((source, dest or current))
            matched = True
        else:
            updated.append((source, current))
    if wanted and not matched and dest:
        updated.insert(0, (wanted, dest))
    return updated


def install_commands(install: list[dict] | None) -> list[str]:
    """Root RUN lines for dependency files the decision kept."""
    lines = []
    for item in install or []:
        kind = item.get("kind")
        name = item.get("file") or ""
        if kind == "pip" and name:
            lines.append(f"RUN pip install --no-cache-dir -r /app/{name}")
        elif kind == "npm" and name == "package-lock.json":
            lines.append("RUN npm ci")
        elif kind == "npm":
            lines.append("RUN npm install")
        elif kind == "composer" and name:
            lines.append("RUN composer install --no-dev --no-interaction")
        elif kind == "apt":
            packages = item.get("packages") or []
            if packages:
                lines.append(f"RUN {_apt_install(packages)}")
    return lines


## Helper - Alpine Conversion -----------------------------------------------------
_APK_WORD      = re.compile(r"(?<![A-Za-z0-9_.])apk(?![A-Za-z0-9_-])")
_ENV_ASSIGN    = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_ALPINE_NAME   = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._-]*$")
PACKAGE_RE     = re.compile(r"^[a-z0-9][a-z0-9+.-]*$")

ALPINE_MESSAGE = (
    "the last stage uses Alpine packages; set packages to the Debian names the base does not already provide"
)

def _apk_segment(segment: str) -> tuple[str, list[str]] | None:
    """
    Classify one shell segment.
    None means the segment does not mention apk. Otherwise the kind is
    add, maintain, or opaque.
    """
    if _APK_WORD.search(segment) is None:
        return None

    tokens = segment.split()
    index  = 0
    while index < len(tokens) and _ENV_ASSIGN.match(tokens[index]):
        index += 1
    if index >= len(tokens) or tokens[index] != "apk":
        return "opaque", []

    index += 1
    verb   = ""
    packages: list[str] = []
    while index < len(tokens):
        token = _unquote(tokens[index])
        if not verb and token in {"add", "del", "update", "upgrade"}:
            verb = token
            index += 1
            continue

        if token == "--virtual":
            index += 2
            continue
        if token.startswith("--virtual=") or token.startswith("-"):
            index += 1
            continue
        if not verb:
            return "opaque", []

        name = re.split(r"[=<>~]", token, maxsplit=1)[0]
        if not name or _ALPINE_NAME.fullmatch(name) is None or any(char in token for char in "$`()"):
            return "opaque", []
        if verb == "add":
            packages.append(name)
        index += 1

    if not verb or index > len(tokens):
        return "opaque", []
    if verb == "add":
        return "add", packages
    return "maintain", []


def _mentions_apk(rest: str) -> bool:
    return any(_apk_segment(segment) is not None for segment in _segments(rest))


def _apt_install(packages: list[str]) -> str:
    names = " ".join(packages)
    return (
        "apt-get update && apt-get install -y --no-install-recommends "
        f"{names} && rm -rf /var/lib/apt/lists/*"
    )


def _rewrite_apk_run(rest: str, install: list[str] | None) -> tuple[str | None, bool]:
    kept: list[str] = []
    saw = False
    for segment in _segments(rest):
        kind = _apk_segment(segment)
        if kind is None:
            kept.append(segment)
            continue
        if kind[0] == "opaque":
            fail("apk command cannot be rewritten")
        saw = True

    if not saw:
        return rest, False

    body = " && ".join(kept)
    if install:
        command = _apt_install(install)
        body = f"{command} && {body}" if body else command
    return (body or None), True


## Helper - Account Conversion --------------------------------------------------
_ACCOUNT_NAME    = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_ACCOUNT_NUM     = re.compile(r"^[0-9]+$")
_ACCOUNT_PATH    = re.compile(r"^/[A-Za-z0-9_./+-]+$")
_LEADING_ACCOUNT = re.compile(
    r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?:busybox\s+)?"
    r"(?:\S*/)?(adduser|addgroup|deluser|delgroup)(?![A-Za-z0-9_-])"
)
_ACCOUNT_COMMANDS = {"adduser", "addgroup", "deluser", "delgroup"}
# Long options and whether each one takes a value. Short options follow.
_ACCOUNT_LONG = {
    "adduser": {
        "comment": True,
        "disabled-login": False,
        "disabled-password": False,
        "gecos": True,
        "gid": True,
        "group": False,
        "home": True,
        "ingroup": True,
        "no-create-home": False,
        "quiet": False,
        "shell": True,
        "system": False,
        "uid": True,
    },
    "addgroup": {
        "gid": True,
        "quiet": False,
        "system": False,
    },
    "deluser": {
        "quiet": False,
        "remove-home": False,
    },
    "delgroup": {
        "only-if-empty": False,
        "quiet": False,
    },
}
_ACCOUNT_SHORT = {
    "adduser": {
        "D": False,
        "G": True,
        "H": False,
        "S": False,
        "g": True,
        "h": True,
        "k": True,
        "q": False,
        "s": True,
        "u": True,
    },
    "addgroup": {
        "S": False,
        "g": True,
        "q": False,
    },
    "deluser": {"q": False},
    "delgroup": {"q": False},
}
_USER_KEYS = {
    "gecos",
    "gid",
    "group",
    "home",
    "locked",
    "no_home",
    "nologin",
    "shell",
    "skel",
    "system",
    "uid",
}

def _account_fail(command: str, segment: str) -> None:
    fail(f"{command} command cannot be rewritten: {segment}")


def _put(spec: dict, key: str, value: object, command: str, segment: str) -> None:
    if key in spec and spec[key] != value:
        _account_fail(command, segment)
    spec[key] = value


def _apply_account_flag(command: str, flag: str, value: str | None, spec: dict, segment: str) -> None:
    """Map one Alpine or Debian account flag onto useradd/groupadd fields."""
    if value is not None:
        value = _unquote(value)
    if flag in {"D", "disabled-password"}:
        _put(spec, "locked", True, command, segment)
        return
    if flag in {"q", "quiet", "only-if-empty"}:
        return
    if flag in {"S", "system"}:
        _put(spec, "system", True, command, segment)
        return
    if flag in {"H", "no-create-home"}:
        _put(spec, "no_home", True, command, segment)
        return
    if flag == "disabled-login":
        _put(spec, "nologin", True, command, segment)
        return
    if flag == "group":
        _put(spec, "create_group", True, command, segment)
        return
    if flag == "remove-home":
        _put(spec, "remove_home", True, command, segment)
        return
    if value is None:
        _account_fail(command, segment)

    if flag in {"u", "uid"}:
        if _ACCOUNT_NUM.fullmatch(value) is None:
            _account_fail(command, segment)
        _put(spec, "uid", value, command, segment)
        return
    if flag == "gid" or (flag == "g" and command == "addgroup"):
        if _ACCOUNT_NUM.fullmatch(value) is None:
            _account_fail(command, segment)
        _put(spec, "gid", value, command, segment)
        return
    if flag in {"G", "ingroup"}:
        if _ACCOUNT_NAME.fullmatch(value) is None:
            _account_fail(command, segment)
        _put(spec, "group", value, command, segment)
        return
    if flag == "g" or flag in {"gecos", "comment"}:
        if any(char in value for char in "$`\\\n"):
            _account_fail(command, segment)
        _put(spec, "gecos", value, command, segment)
        return
    if flag in {"h", "home", "s", "shell", "k"}:
        if _ACCOUNT_PATH.fullmatch(value) is None:
            _account_fail(command, segment)
        key = {"h": "home", "home": "home", "s": "shell", "shell": "shell", "k": "skel"}[flag]
        _put(spec, key, value, command, segment)
        return
    _account_fail(command, segment)


def _parse_account(command: str, tokens: list[str], segment: str) -> tuple[dict, list[str]]:
    spec:        dict      = {}
    positionals: list[str] = []
    longs  = _ACCOUNT_LONG[command]
    shorts = _ACCOUNT_SHORT[command]
    index  = 0
    while index < len(tokens):
        token = _unquote(tokens[index])
        if token == "--":
            positionals.extend(_unquote(item) for item in tokens[index + 1 :])
            break

        if token.startswith("--"):
            body = token[2:]
            if "=" in body:
                flag, raw = body.split("=", 1)
                attached = True
            else:
                flag, raw, attached = body, None, False

            if flag not in longs:
                _account_fail(command, segment)

            if longs[flag]:
                if not attached:
                    index += 1
                    if index >= len(tokens):
                        _account_fail(command, segment)
                    raw = _unquote(tokens[index])
                _apply_account_flag(command, flag, raw, spec, segment)
            elif attached:
                _account_fail(command, segment)
            else:
                _apply_account_flag(command, flag, None, spec, segment)
            index += 1
            continue

        if token.startswith("-") and token != "-":
            body  = token[1:]
            cursor = 0
            while cursor < len(body):
                flag = body[cursor]
                cursor += 1
                if flag not in shorts:
                    _account_fail(command, segment)
                if not shorts[flag]:
                    _apply_account_flag(command, flag, None, spec, segment)
                    continue

                raw = body[cursor:]
                if raw:
                    cursor = len(body)
                else:
                    index += 1
                    if index >= len(tokens):
                        _account_fail(command, segment)
                    raw = _unquote(tokens[index])
                _apply_account_flag(command, flag, raw, spec, segment)
            index += 1
            continue

        positionals.append(token)
        index += 1

    names = []
    for name in positionals:
        if _ACCOUNT_NAME.fullmatch(name) is None:
            _account_fail(command, segment)
        names.append(name)
    return spec, names


def _render_group(spec: dict, name: str, command: str, segment: str) -> str:
    if set(spec) - {"system", "gid"}:
        _account_fail(command, segment)

    parts = ["groupadd"]
    if spec.get("system"):
        parts.append("-r")
    if "gid" in spec:
        parts.extend(["-g", spec["gid"]])

    parts.append(_shell_quote(name))
    return " ".join(parts)


def _render_user(spec: dict, name: str, command: str, segment: str) -> str:
    if set(spec) - _USER_KEYS:
        _account_fail(command, segment)
    if "gid" in spec and "group" in spec:
        _account_fail(command, segment)
    if spec.get("nologin") and spec.get("shell"):
        _account_fail(command, segment)
    if "skel" in spec and spec.get("no_home"):
        _account_fail(command, segment)

    system  = bool(spec.get("system"))
    no_home = bool(spec.get("no_home")) or (system and "home" not in spec)
    home    = spec.get("home")
    parts   = ["useradd"]
    if system:
        parts.append("-r")

    parts.append("-M" if no_home else "-m")
    if "uid" in spec:
        parts.extend(["-u", spec["uid"]])
    if "gid" in spec:
        parts.extend(["-g", spec["gid"]])
    elif "group" in spec:
        parts.extend(["-g", _shell_quote(spec["group"])])
    if home:
        parts.extend(["-d", _shell_quote(home)])

    shell = "/usr/sbin/nologin" if spec.get("nologin") else spec.get("shell")
    if shell:
        parts.extend(["-s", _shell_quote(shell)])
    if "gecos" in spec:
        parts.extend(["-c", _shell_quote(spec["gecos"])])
    if "skel" in spec:
        parts.extend(["-k", _shell_quote(spec["skel"])])
    parts.append(_shell_quote(name))
    return " ".join(parts)


def _render_account(command: str, spec: dict, names: list[str], segment: str) -> str:
    if len(names) == 2:
        if spec:
            _account_fail(command, segment)
        user, group = names
        if command in {"deluser", "delgroup"}:
            return f"gpasswd -d {_shell_quote(user)} {_shell_quote(group)}"
        return f"usermod -aG {_shell_quote(group)} {_shell_quote(user)}"
    if len(names) != 1:
        _account_fail(command, segment)

    if command == "deluser":
        if set(spec) - {"remove_home"}:
            _account_fail(command, segment)
        parts = ["userdel"]
        if spec.get("remove_home"):
            parts.append("-r")
        parts.append(_shell_quote(names[0]))
        return " ".join(parts)
    if command == "delgroup":
        if spec:
            _account_fail(command, segment)
        return f"groupdel {_shell_quote(names[0])}"
    if spec.get("create_group"):
        if set(spec) - {"create_group", "system", "gid"}:
            _account_fail(command, segment)
        group_spec = {key: spec[key] for key in ("system", "gid") if key in spec}
        return _render_group(group_spec, names[0], command, segment)
    if command == "addgroup":
        return _render_group(spec, names[0], command, segment)
    return _render_user(spec, names[0], command, segment)


def _rewrite_account(segment: str) -> str | None:
    """
    Rewrite adduser/addgroup/deluser/delgroup to the utilities on the base.
    None means this segment is not one of those commands.
    """
    stripped = segment.strip()
    leading  = _LEADING_ACCOUNT.match(stripped)
    tokens   = _shell_tokens(segment)
    if tokens is None:
        if leading:
            _account_fail(leading.group(1), segment)
        return None

    index = 0
    while index < len(tokens) and _ENV_ASSIGN.match(tokens[index]):
        index += 1
    if index >= len(tokens):
        return None

    command = Path(_unquote(tokens[index])).name
    index  += 1
    if command == "busybox" and index < len(tokens):
        nxt = Path(_unquote(tokens[index])).name
        if nxt in _ACCOUNT_COMMANDS:
            command = nxt
            index  += 1
    if command not in _ACCOUNT_COMMANDS:
        return None

    spec, names = _parse_account(command, tokens[index:], segment)
    return _render_account(command, spec, names, segment)


def _rewrite_exec(rest: str) -> str:
    try:
        argv = json.loads(rest)
    except json.JSONDecodeError:
        if _LEADING_ACCOUNT.search(rest):
            fail(f"account command cannot be rewritten: {rest}")
        return rest
    if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv) or not argv:
        return rest

    command = Path(argv[0]).name
    if command not in _ACCOUNT_COMMANDS and not (
        command == "busybox" and len(argv) > 1 and Path(argv[1]).name in _ACCOUNT_COMMANDS
    ):
        return rest
    return _rewrite_account(" ".join(_shell_quote(item) for item in argv)) or rest


def _rewrite_utilities(rest: str) -> str:
    """Rewrite account commands in one RUN. Other commands stay as written."""
    if rest.startswith("["):
        return _rewrite_exec(rest)

    changed = False
    rewritten: list[str] = []
    for segment in _segments(rest):
        account = _rewrite_account(segment)
        if account is None:
            rewritten.append(segment)
            continue
        changed = True
        rewritten.append(account)
    if not changed:
        return rest
    return " && ".join(rewritten)


## Main Functions --------------------------------------------------------------
def inspect_apk(text: str) -> dict:
    """Alpine packages installed by the last stage."""
    lines = logical_lines(text)
    from_indexes = [index for index, line in enumerate(lines) if instruction(line)[0] == "FROM"]
    extra:      list[str] = []
    provided:   list[str] = []
    runs:       list[str] = []
    seen:       set[str]  = set()
    opaque = False
    if not from_indexes:
        return {"extra": extra, "provided": provided, "runs": runs, "opaque": opaque}

    for line in lines[from_indexes[-1] + 1 :]:
        name, rest = instruction(line)
        if name != "RUN":
            continue

        mentioned = False
        for segment in _segments(rest):
            kind = _apk_segment(segment)
            if kind is None:
                continue

            mentioned = True
            if kind[0] != "add":
                if kind[0] == "opaque":
                    opaque = True
                continue

            for package in kind[1]:
                if package in seen:
                    continue
                seen.add(package)
                if package in RUNTIME_PACKAGES:
                    provided.append(package)
                else:
                    extra.append(package)
        if mentioned:
            runs.append(rest)

    return {"extra": extra, "provided": provided, "runs": runs, "opaque": opaque}


def alpine_finding(report: dict, base: str) -> dict:
    """The review finding a model reads when choosing Debian package names."""
    return {
        "code":     "alpine-packages",
        "message":  ALPINE_MESSAGE,
        "alpine":   list(report.get("extra") or []),
        "provided": list(report.get("provided") or []),
        "runs":     list(report.get("runs") or []),
        "base":     base,
        "opaque":   bool(report.get("opaque")),
    }


def debian_packages(value: object) -> list[str]:
    """Accept a decision list of Debian package names."""
    if not isinstance(value, list) or any(
        not isinstance(item, str) or PACKAGE_RE.fullmatch(item) is None for item in value
    ):
        fail("packages must be a list of Debian package names")
    return list(value)


def logical_lines(text: str) -> list[str]:
    lines: list[str] = []
    buffer = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if not buffer and (not stripped or stripped.startswith("#")):
            continue

        piece  = stripped[:-1].rstrip() if stripped.endswith("\\") else stripped
        buffer = f"{buffer} {piece}".strip() if buffer else piece
        if stripped.endswith("\\"):
            continue
        if buffer:
            lines.append(buffer)
        buffer = ""
    if buffer:
        lines.append(buffer)
    return lines


def instruction(line: str) -> tuple[str, str]:
    match = re.match(r"^([A-Za-z]+)\s*(.*)$", line)
    if not match:
        return "", line
    return match.group(1).upper(), match.group(2).strip()


def parse_copy(rest: str) -> tuple[list[str], str] | None:
    tokens = rest.split()
    parts: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.startswith("--"):
            index += 1 if "=" in token else 2
            continue

        parts.append(token)
        index += 1

    if len(parts) < 2:
        return None
    return parts[:-1], parts[-1]


def is_flag_file(path: Path) -> bool:
    if path.name.lower() in FLAG_NAMES:
        return True

    if not path.is_file() or path.stat().st_size > 512:
        return False

    text = path.read_text(encoding="utf-8", errors="ignore").strip()
    return bool(text) and FLAG_RE.fullmatch(text) is not None


def destination_for(base: Base, source_name: str) -> str:
    if base.name in ("base/web-flask", "base/web-fastapi") and source_name == "app.py":
        return "/app/app.py"
    if base.name == "base/web-sinatra" and source_name in ("app.rb", "server.rb"):
        return "/app/app.rb"
    if base.name == "base/python-socat":
        return "/app/chall.py"
    if base.name == "base/nodejs-socat" and source_name.endswith(".js"):
        return "/app/chall.js"
    if base.name == "base/pwn-socat":
        return "/app/pwn"
    if base.name == "base/web-spring" and source_name.endswith(".jar"):
        return "/app/app.jar"
    if base.name == "base/web-native":
        return f"/app/{source_name}"
    if base.name in DOCROOT_BASES:
        return f"/app/html/{source_name}"
    return f"/app/{source_name}"


_WRITEUP_NAMES = {
    "solution.md",
    "writeup.md",
}
_SOLVER_NAMES = {
    "exploit.py",
    "exploit.sh",
    "poc.py",
    "poc.sh",
    "solve.py",
    "solve.sh",
    "solver.py",
    "solver.sh",
}
_SKIP_NAMES = {
    ".dockerignore",
    "Dockerfile",
    "compose.yaml",
    "compose.yml",
    "docker-compose.yaml",
    "docker-compose.yml",
}
_ENTRY_NAMES = ("app.py", "chall.py", "server.py", "main.py")
_APP_BASES   = {"base/web-flask", "base/web-fastapi"}


## Helper Functions ------------------------------------------------------------
def _build_copy(artifact: str, dest: str) -> str:
    if dest.endswith("/out"):
        return f"COPY --from=build {artifact} {dest}"
    mode = "0644" if dest.endswith(".jar") else "0755"
    return f"COPY --from=build --chown=ctf:ctf --chmod={mode} {artifact} {dest}"



def _append_copies(lines: list[str], base: Base, copies: list[tuple[str, str]]) -> None:
    seen: set[str] = set()
    for _source, dest in copies:
        if dest in seen:
            continue
        seen.add(dest)
        image = _image_path(base, dest)
        if any(char.isspace() for char in dest):
            lines.append(f"COPY [{json.dumps(dest)}, {json.dumps(image)}]")
        else:
            lines.append(f"COPY {dest} {image}")


## Main Functions --------------------------------------------------------------
def rewrite_dockerfile(
    text:       str,
    base:       Base,
    context:    Path,
    packages:   list[str]   | None = None,
    install:    list[dict]  | None = None,
    entry:      dict        | None = None,
    build:      dict        | None = None,
    version:    str         | None = None,
) -> tuple[str, list[tuple[str, str]], str | None, list[str]]:
    """
    Return a scaffold Dockerfile, files to place, the flag path, and dropped names.

    The last stage of the source Dockerfile is not kept. The catalog base owns
    the process. packages, when non-empty, is one apt install ahead of the copies.
    """
    stage = _last_stage(text)
    dropped: list[str] = []
    for line in stage:
        name, _rest = instruction(line)
        if name in {"USER", "ENTRYPOINT", "CMD", "RUN", "EXPOSE", "HEALTHCHECK"}:
            dropped.append(name)

    copies    = apply_entry(_fill(context, base), base, entry)
    flag_path = _flag_destination(text, context, base)
    arg_name, arg_image = base.build_args[0]
    if version and version != "latest":
        arg_image = f"{base.name}:{version}"
    lines = [f"ARG {arg_name}={arg_image}"]
    if build and build.get("builder") and build.get("build_run"):
        lines.extend([
            f"FROM {build['builder']}:latest AS build",
            "COPY . /work",
            "WORKDIR /work",
            f"RUN {build['build_run']}",
        ])
    lines.append(f"FROM ${{{arg_name}}}")
    if build and build.get("builder") and build.get("artifact") and build.get("artifact_dest"):
        lines.append(_build_copy(build["artifact"], build["artifact_dest"]))
        if packages:
            lines.append(f"RUN {_apt_install(packages)}")
        return "\n".join(lines) + "\n", copies, flag_path, dropped
    if packages:
        lines.append(f"RUN {_apt_install(packages)}")
    needed = {item.get("file") for item in install or [] if item.get("file")}
    early = [pair for pair in copies if Path(pair[1]).name in needed or pair[1] in needed]
    later = [pair for pair in copies if pair not in early]
    _append_copies(lines, base, early)
    lines.extend(install_commands(install))
    _append_copies(lines, base, later)
    return "\n".join(lines) + "\n", copies, flag_path, dropped

