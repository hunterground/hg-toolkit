"""Classify one challenge directory before a base is chosen."""

from pathlib            import Path
from hg.convert.rewrite import CANDIDATE_RE, flag_literal, is_flag_file, logical_lines
from hg.convert.slugs   import slug_part
import yaml


COMPOSE_NAMES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
_SKIP_PARTS   = {".git", ".hg", ".hg-harness", "node_modules"}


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


def _handouts(root: Path) -> list[str]:
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part in _SKIP_PARTS or part.startswith(".") for part in relative.parts):
            continue
        found.append(relative.as_posix())
    return found


def _flag_text(root: Path) -> str:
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
        handouts = _handouts(root)
        if handouts:
            report["kind"] = "static"
            report["handouts"] = handouts
            text = _flag_text(root)
            report["flag"] = {
                "path":     "",
                "type":     "static",
                "service":  "",
                "content":  text,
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
