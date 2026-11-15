"""Classify one challenge directory before a base is chosen."""

from pathlib            import Path
from hg.convert.rewrite import CANDIDATE_RE, flag_literal, is_flag_file, logical_lines
from hg.convert.slugs   import slug_part
import re
import yaml


COMPOSE_NAMES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
_SKIP_PARTS   = {".git", ".hg", ".hg-harness", "node_modules"}
_META_NAMES   = {
    "copying",
    "license",
    "license.md",
    "license.txt",
    "makefile",
    "readme",
    "readme.md",
}
_OPTIONAL_BUILD  = {"generator", "src"}
_HANDOUT_NAMES   = {"dist", "handout", "public", "release", "upload"}
_SCRIPT_SUFFIXES = {".py", ".sh"}
_FLAG_HEADING    = re.compile(r"^#{1,6}\s+flag\s*$", re.IGNORECASE)


def _read(path: Path) -> str:
    if not path.is_file() or path.stat().st_size > 200_000:
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _last_from(dockerfile: str) -> str:
    images = []
    for line in logical_lines(dockerfile):
        if not line.upper().startswith("FROM "):
            continue
        image = ""
        for token in line.split()[1:]:
            if token.upper() == "AS" or token.startswith("--"):
                break
            image = token
        if image:
            images.append(image)
    return images[-1] if images else ""


def _compose_file(root: Path) -> Path | None:
    for name in COMPOSE_NAMES:
        path = root / name
        if path.is_file():
            return path
    return None


def _load_compose(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _build_context(service: dict) -> str | None:
    build = service.get("build")
    if isinstance(build, str) and build:
        return build
    if isinstance(build, dict):
        context = build.get("context") or "."
        return str(context)
    return None


def _env(service: dict) -> list[dict]:
    raw = service.get("environment")
    items: list[dict] = []
    if isinstance(raw, dict):
        pairs = raw.items()
    elif isinstance(raw, list):
        pairs = []
        for item in raw:
            if not isinstance(item, str) or "=" not in item:
                continue
            key, value = item.split("=", 1)
            pairs.append((key, value))
    else:
        return items
    for key, value in pairs:
        if not isinstance(key, str) or not key or key in {"FLAGS", "USERS"}:
            continue
        items.append({"name": key, "value": "" if value is None else str(value)})
    return items


def _depends(service: dict) -> list[str]:
    raw = service.get("depends_on") or []
    if isinstance(raw, dict):
        names = list(raw)
    elif isinstance(raw, list):
        names = []
        for item in raw:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name") or item.get("service"), str):
                names.append(item.get("name") or item.get("service"))
    else:
        return []
    chosen = []
    for name in names:
        try:
            chosen.append(slug_part(name))
        except Exception:
            continue
    return chosen


def _ports(service: dict) -> list[dict]:
    ports = []
    for item in service.get("ports") or []:
        text = str(item.get("published") if isinstance(item, dict) else item)
        target = item.get("target") if isinstance(item, dict) else None
        pieces = text.split(":")
        if target is None:
            target = pieces[-1] if pieces else ""
        if not str(target).isdigit():
            continue
        container = int(target)
        name = "http" if container in {80, 443, 8000, 8080, 5000, 3000} else "tcp"
        ports.append({"name": name, "container": container, "protocol": "tcp", "publish": True})
    return ports


def _split_volume(text: str) -> tuple[str, str] | None:
    if "://" in text:
        return None
    pieces = text.split(":")
    if len(pieces) < 2 or not pieces[0] or not pieces[1].startswith("/"):
        return None
    return pieces[0], pieces[1]


def _inside(root: Path, source: str) -> Path | None:
    if source.startswith("/"):
        return None
    path = (root / source).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def _child_dirs(root: Path) -> list[Path]:
    children = []
    for child in sorted(root.iterdir(), key=lambda item: item.name):
        if not child.is_dir() or child.name.startswith(".") or child.name in _SKIP_PARTS:
            continue
        children.append(child)
    return children


def _files_under(root: Path, base: Path) -> list[str]:
    found = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        relative = path.relative_to(root)
        if any(part in _SKIP_PARTS or part.startswith(".") for part in relative.parts):
            continue
        found.append(relative.as_posix())
    return found


def _script_dir(path: Path) -> bool:
    return any(
        item.is_file() and item.suffix.lower() in _SCRIPT_SUFFIXES
        for item in path.rglob("*")
    )


def _build_directory(children: list[Path]) -> Path | None:
    for child in children:
        if child.name.lower() == "build":
            return child

    optional = [
        child for child in children
        if child.name.lower() in _OPTIONAL_BUILD and _script_dir(child)
    ]
    if len(optional) == 1:
        return optional[0]
    return None


def _loose_handouts(root: Path, build: Path | None) -> list[str]:
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        relative = path.relative_to(root)
        if any(part in _SKIP_PARTS or part.startswith(".") for part in relative.parts):
            continue
        if path.parent == root and path.name.lower() in _META_NAMES:
            continue
        if build is not None:
            try:
                path.relative_to(build)
            except ValueError:
                pass
            else:
                continue
        found.append(relative.as_posix())
    return found


def _readme(root: Path) -> Path | None:
    for path in root.iterdir():
        if path.is_file() and path.name.lower() in {"readme", "readme.md"}:
            return path
    return None


def _classify_static(root: Path) -> dict:
    """Build inputs, the player handout, and any handout directory that still needs a choice."""
    children = _child_dirs(root)
    build = _build_directory(children)
    handout_dirs = [
        child for child in children
        if child.name.lower() in _HANDOUT_NAMES and child != build
    ]
    sets = {child.name: _files_under(root, child) for child in handout_dirs}
    if len(handout_dirs) == 1:
        handouts = sets[handout_dirs[0].name]
        choices: list[str] = []
        sets = {}
    elif len(handout_dirs) > 1:
        handouts = []
        choices = [child.name for child in handout_dirs]
    else:
        handouts = _loose_handouts(root, build)
        choices = []
        sets = {}
    if not handouts and not choices:
        readme = _readme(root)
        if readme is not None:
            handouts = [readme.relative_to(root).as_posix()]
    inputs = _files_under(root, build) if build is not None else []
    return {
        "build_dir":      build.name if build is not None else "",
        "build_inputs":   inputs,
        "build_scripts":  [item for item in inputs if Path(item).suffix.lower() in _SCRIPT_SUFFIXES],
        "handouts":       handouts,
        "handout_choices": choices,
        "handout_sets":   sets,
    }


def _flag_section(text: str) -> str | None:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if _FLAG_HEADING.match(line.strip()):
            start = index + 1
            break
    if start is None:
        return None
    body = []
    for line in lines[start:]:
        if re.match(r"^#{1,6}\s+", line):
            break
        body.append(line)
    return "\n".join(body)


def _example_literal(literal: str) -> bool:
    """A format reminder, not the flag the player submits."""
    match = CANDIDATE_RE.fullmatch(literal)
    if match is None:
        return False
    body = match.group(2).lower()
    return body == "flag" or "nama_tempat" in body


def _real_literal(text: str) -> str:
    for match in CANDIDATE_RE.finditer(text):
        literal = match.group(0)
        if not _example_literal(literal):
            return literal
    return ""


def _flag_text(root: Path) -> str:
    readme = _readme(root)
    if readme is not None:
        section = _flag_section(_read(readme))
        if section is not None:
            return _real_literal(section)

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".md", ".txt"}:
            continue
        match = CANDIDATE_RE.search(_read(path))
        if match:
            return match.group(0)
    return ""


def _service_name(raw: str, used: set[str]) -> str:
    try:
        name = slug_part(raw)
    except Exception:
        name = "svc"
    if name not in used:
        used.add(name)
        return name
    for number in range(2, 100):
        chosen = f"{name}-{number}"
        if chosen not in used:
            used.add(chosen)
            return chosen
    used.add(name)
    return name


def _blank() -> dict:
    return {
        "kind":       "none",
        "context":    ".",
        "upstream":   "",
        "flag":       None,
        "services":   [],
        "handouts":   [],
        "published":  [],
    }


def inspect(root: Path) -> dict:
    """Classify root. Paths in the result are relative to root."""
    report = _blank()
    compose_path = _compose_file(root)
    dockerfile = root / "Dockerfile"
    if compose_path is None and not dockerfile.is_file():
        classified = _classify_static(root)
        if classified["handouts"] or classified["handout_choices"] or classified["build_inputs"]:
            report["kind"] = "static"
            report.update(classified)
            report["flag"] = {
                "path":     "",
                "type":     "static",
                "service":  "",
                "content":  _flag_text(root),
            }
        return report

    if compose_path is None:
        report["kind"] = "container"
        report["upstream"] = _last_from(_read(dockerfile))
        return report

    loaded = _load_compose(compose_path)
    services = loaded.get("services") if isinstance(loaded.get("services"), dict) else {}
    used: set[str] = set()
    parsed = []
    for raw_name, service in services.items():
        if not isinstance(service, dict):
            continue

        name    = _service_name(str(raw_name), used)
        context = _build_context(service)
        image   = str(service.get("image") or "")
        digest  = ""
        if "@sha256:" in image:
            image, _, digest = image.partition("@")
            digest = digest if digest.startswith("sha256:") else ""
        init = []
        host = bool(service.get("privileged") or service.get("cap_add"))
        flag = None
        for volume in service.get("volumes") or []:
            if not isinstance(volume, str):
                continue
            split = _split_volume(volume)
            if split is None:
                continue
            source, target = split
            local = _inside(root, source)
            if local is None or not local.exists():
                host = True
                continue
            if local.is_file() and is_flag_file(local):
                flag = {
                    "path":         target,
                    "type":         "dynamic",
                    "service":      name,
                    "content":      "",
                    "placeholder":  flag_literal(local),
                }
                continue
            relative = local.relative_to(root.resolve()).as_posix()
            init.append({"source": relative, "path": target})
        ports = _ports(service)
        parsed.append({
            "name":         name,
            "role":         "build" if context else "sidecar",
            "context":      context or ".",
            "image":        image,
            "digest":       digest,
            "upstream":     "",
            "env":          _env(service),
            "depends_on":   _depends(service),
            "init":         init,
            "ports":        ports,
            "host_mount":   host,
            "flag":         flag,
        })

    builds = [item for item in parsed if item["role"] == "build"]
    sidecars = [item for item in parsed if item["role"] == "sidecar"]
    for item in builds:
        context = root / item["context"]
        docker = context / "Dockerfile"
        item["upstream"] = _last_from(_read(docker)) if docker.is_file() else ""

    published = [item["name"] for item in parsed if item["ports"]]
    flag = next((item["flag"] for item in parsed if item.get("flag")), None)
    report["services"]  = parsed
    report["published"] = published
    report["flag"]      = flag
    extras = any(item["init"] for item in parsed)
    if len(builds) == 1 and not sidecars and not extras:
        report["kind"]     = "container"
        report["context"]  = builds[0]["context"] or "."
        report["upstream"] = builds[0]["upstream"]
        return report
    if builds or sidecars:
        report["kind"] = "graph" if len(parsed) > 1 or sidecars or extras else "container"
        if report["kind"] == "container" and builds:
            report["context"]  = builds[0]["context"]
            report["upstream"] = builds[0]["upstream"]
        return report
    report["kind"]     = "container"
    report["upstream"] = _last_from(_read(dockerfile))
    return report


def build_contexts(root: Path) -> set[str]:
    """Snapshot-relative directories a compose file builds, including root itself."""
    compose_path = _compose_file(root)
    if compose_path is None:
        return set()
    loaded = _load_compose(compose_path)
    services = loaded.get("services") if isinstance(loaded.get("services"), dict) else {}
    found = set()
    for service in services.values():
        if not isinstance(service, dict):
            continue
        context = _build_context(service)
        if not context:
            continue
        path = (root / context).resolve()
        try:
            relative = path.relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        found.add("." if relative == "." else relative)
    return found


def detect_install(context: Path) -> list[dict]:
    """Dependency installs the catalog base can run."""
    found = []
    if (context / "requirements.txt").is_file():
        found.append({"kind": "pip", "file": "requirements.txt"})
    if (context / "package.json").is_file() and not (context / "package-lock.json").is_file():
        found.append({"kind": "npm", "file": "package.json"})
    if (context / "package-lock.json").is_file():
        found.append({"kind": "npm", "file": "package-lock.json"})
    if (context / "composer.json").is_file():
        found.append({"kind": "composer", "file": "composer.json"})
    return found
