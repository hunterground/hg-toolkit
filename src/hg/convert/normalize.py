"""Apply an accepted plan. This is the only writer of the challenge tree."""

from pathlib            import Path
from hg.catalog         import challenge_image_name, find_base
from hg.errors          import ToolError, fail
from hg.flags           import DEFAULT_PREFIX, PREFIXES, rewrite_text
from hg.scaffold        import SOLVE_SH, base_digest
from hg.convert.policy  import read_candidates
from hg.convert.rewrite import member_entry, rewrite_dockerfile
from hg.convert.state   import read_json
import hashlib
import re
import shutil
import yaml


## Helper Functions ------------------------------------------------------------
def _format_field(flag: dict) -> dict:
    fmt = flag.get("format") if isinstance(flag, dict) else None
    if isinstance(fmt, str) and fmt in PREFIXES and fmt != DEFAULT_PREFIX:
        return {"format": fmt}
    return {}


def _context(snapshot: Path, accepted: dict) -> Path:
    candidate = next(item for item in read_candidates(snapshot, accepted | {"candidates": [accepted["candidate"]]}) if item["id"] == accepted["candidate"])
    return snapshot if candidate["path"] == "." else snapshot / candidate["path"]


def _solver_text(source: Path, port: int) -> str:
    text = source.read_text(encoding="utf-8")
    for host in ("127.0.0.1", "localhost", "0.0.0.0"):
        text = text.replace(host, "$CHALLENGE_HOST")

    if port:
        text = re.sub(rf"(?<!\d){port}(?!\d)", "$CHALLENGE_PORT", text)
    if not text.endswith("\n"):
        text += "\n"
    return text


def _write_manifest(tree: Path, accepted: dict, base, member: str, digest: str) -> None:
    port = base.ports[0]
    image = challenge_image_name(accepted["category"], accepted["slug"], member, multiple=False)
    health: dict = {"type": base.health_type}
    if base.health_port:
        health["port"] = base.health_port
    if base.health_path:
        health["path"] = base.health_path

    service = {
        "name":  member,
        "build": {
            "context":    f"services/{member}",
            "dockerfile": "Dockerfile",
            "fromDigest": digest,
        },
        "image": {"name": image},
        "ports": [
            {
                "name":      port.name,
                "container": port.container,
                "protocol":  port.protocol,
                "publish":   port.publish,
            }
        ],
        "health": health,
        "resources": {"memoryMb": base.memory_mb, "cpuMhz": base.cpu_mhz},
    }
    members = [service]
    for sidecar in accepted.get("sidecars") or []:
        image_name, _, digest = str(sidecar.get("image") or "").partition("@")
        digest = sidecar.get("digest") or digest
        members.append(
            {
                "name":         sidecar["name"],
                "image":        {"name": image_name, "digest": digest},
                "ports":        [{"name": "tcp", "container": 1, "protocol": "tcp", "publish": False}],
                "health":       {"type": "tcp", "port": 1},
                "resources":    {"memoryMb": 128, "cpuMhz": 100},
            }
        )

    manifest = {
        "apiVersion":   "hg.challenge/v1",
        "kind":         "Challenge",
        "metadata": {
            "id":           accepted["slug"],
            "title":        accepted["title"],
            "category":     accepted["category"],
            "description":  accepted["description"],
            "difficulty":   "easy",
            "author":       accepted["author"],
            "value":        100,
            "state":        "hidden",
            "version":      "1",
            "source":       accepted["origin"],
        },
        "spec": {
            "runtime":      "container",
            "spawn":        "image",
            "platform":     list(base.platforms),
            "flags": [
                {
                    "id":       "flag",
                    "type":     "dynamic",
                    "path":     accepted["flag_path"],
                    "owner":    base.flag_owner,
                    "mode":     base.flag_mode,
                    "service":  member,
                    **_format_field(accepted.get("flag") or {}),
                }
            ],
            "scripts": {"test": "private/solve.sh"},
            "services": members,
            "networks": [
                {"name": "default", "internal": True, "members": [item["name"] for item in members]}
            ],
            "player": {"entry": f"{member}.{port.name}", "connection": base.connection},
        },
    }
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


def _private(tree: Path, accepted: dict, port: int, context: Path | None) -> None:
    private = tree / "private"
    private.mkdir()
    if accepted["solver"] == "upstream" and context is not None:
        solve = _solver_text(context / accepted["solver_source"], port)
    else:
        solve = SOLVE_SH

    solver_path = private / "solve.sh"
    solver_path.write_text(solve, encoding="utf-8")
    solver_path.chmod(0o755)
    description = accepted["description"] or f"Converted from {accepted['origin']}."
    (private / "writeup.md").write_text(f"# {accepted['title']}\n\n{description}\n", encoding="utf-8")
    (tree / ".gitignore").write_text("dist/\n.hg/\n", encoding="utf-8")


def _member_install(accepted: dict, member: dict) -> list | None:
    """Decision install wins. A graph decision is keyed by service name."""
    chosen = accepted.get("install")
    if isinstance(chosen, dict):
        group = chosen.get(member["name"])
        return group if isinstance(group, list) else None
    if isinstance(chosen, list) and chosen:
        return chosen
    group = member.get("install")
    return group if isinstance(group, list) else None


def _copy_init(tree: Path, context: Path, member: dict) -> list[dict]:
    recorded = []
    for item in member.get("init") or []:
        source = context / item["source"]
        if not source.is_file():
            continue

        target = tree / "services" / member["name"] / "init" / Path(item["source"]).name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        recorded.append({
            "source": target.relative_to(tree).as_posix(),
            "path":   item["path"],
        })
    return recorded


def _member_body(name: str, base, digest: str, *, category: str, slug: str, multiple: bool, publish: bool, env: list, depends: list, init: list) -> dict:
    port = base.ports[0]
    health: dict = {"type": base.health_type, "port": port.container}
    if base.health_path:
        health["path"] = base.health_path

    body = {
        "name":  name,
        "build": {
            "context":    f"services/{name}",
            "dockerfile": "Dockerfile",
            "fromDigest": digest,
        },
        "image": {"name": challenge_image_name(category, slug, name, multiple=multiple)},
        "ports": [{
            "name":      port.name,
            "container": port.container,
            "protocol":  port.protocol,
            "publish":   publish,
        }],
        "health":    health,
        "resources": {"memoryMb": base.memory_mb, "cpuMhz": base.cpu_mhz},
    }
    if env:
        body["env"] = env
    if depends:
        body["dependsOn"] = depends
    if init:
        body["init"] = init
    return body


def _sidecar_body(member: dict, init: list, *, publish: bool) -> dict:
    image = str(member.get("image") or "")
    if "@" in image:
        image_name, _, digest = image.partition("@")
    else:
        image_name, digest = image, member.get("digest", "")

    ports  = member.get("ports") or [{"name": "tcp", "container": 3306, "protocol": "tcp", "publish": False}]
    chosen = dict(ports[0])
    chosen["publish"] = publish
    container = chosen["container"]
    body = {
        "name":      member["name"],
        "image":     {"name": image_name, "digest": digest},
        "ports":     [chosen],
        "health":    {"type": "tcp", "port": container},
        "resources": {"memoryMb": 128, "cpuMhz": 100},
    }
    if member.get("env"):
        body["env"] = member["env"]
    if init:
        body["init"] = init
    return body


def _normalize_static(directory: Path, accepted: dict) -> dict:
    snapshot = directory / "snapshot"
    tree = directory / "tree"
    if tree.exists():
        shutil.rmtree(tree)

    tree.mkdir(parents=True)
    handouts = accepted.get("handouts") or []
    chosen = next((item for item in handouts if item.lower().endswith(".md")), handouts[0] if handouts else "")
    name   = Path(chosen).name if chosen else "handout.txt"
    digest = ""
    if chosen and (snapshot / chosen).is_file():
        target = tree / name
        shutil.copy2(snapshot / chosen, target)
        flag = accepted.get("flag", {})
        content = flag.get("content") or ""
        if isinstance(content, str) and content:
            text = target.read_text(encoding="utf-8")
            rewritten = rewrite_text(text, content)
            if rewritten != text:
                target.write_text(rewritten, encoding="utf-8")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
    else:
        flag = accepted.get("flag", {})
    manifest = {
        "apiVersion": "hg.challenge/v1",
        "kind":       "Challenge",
        "metadata": {
            "id":           accepted["slug"],
            "title":        accepted["title"],
            "category":     accepted["category"],
            "description":  accepted["description"] or f"Converted from {accepted['origin']}.",
            "difficulty":   "easy",
            "author":       accepted["author"],
            "value":        100,
            "state":        "hidden",
            "version":      "1",
            "source":       accepted["origin"],
        },
        "spec": {
            "runtime": "static",
            "flags": [{
                "id":      "flag",
                "type":    flag.get("type") or "static",
                "content": flag.get("content") or "",
            }],
            "scripts": {"test": "private/solve.sh"},
            "files":   [{"name": name, "source": "staging", "sha256": digest}],
        },
    }
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    _private(tree, accepted, 0, snapshot if accepted.get("solver_source") else None)
    return {"status": "ok", "base": "", "copied": [name] if chosen else [], "dropped": [], "path": str(tree), "slug": accepted["slug"]}


def _normalize_graph(directory: Path, accepted: dict, snapshot: Path, *, digest_for=None) -> dict:
    context = _context(snapshot, accepted)
    tree = directory / "tree"
    if tree.exists():
        shutil.rmtree(tree)

    builds   = [item for item in accepted.get("members") or [] if item.get("role") == "build"]
    sidecars = [item for item in accepted.get("members") or [] if item.get("role") == "sidecar"]
    if not builds and not sidecars:
        fail("graph has no services")

    multiple = len(builds) > 1
    player   = accepted.get("player") or (builds[0]["name"] if builds else sidecars[0]["name"])
    sidecar_names = [item["name"] for item in sidecars]
    bodies = []
    copied: list[str] = []
    for member in builds:
        base = find_base(member["base"])
        member_root = context if member.get("context") in {None, "", "."} else context / member["context"]
        dockerfile_path = member_root / "Dockerfile"
        if not dockerfile_path.is_file():
            fail(f"{member['name']} has no Dockerfile")
        install = _member_install(accepted, member)
        text, copies, _flag, _dropped = rewrite_dockerfile(
            dockerfile_path.read_text(encoding="utf-8"),
            base,
            member_root,
            install = install,
            entry   = member_entry(accepted.get("entry"), member["name"]),
        )
        service = tree / "services" / member["name"]
        service.mkdir(parents=True)
        (service / "Dockerfile").write_text(text, encoding="utf-8")
        for source_rel, dest_rel in copies:
            if Path(dest_rel).name == "Dockerfile":
                continue

            source = member_root / source_rel
            target = service / dest_rel
            if not source.is_file():
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            copied.append(dest_rel)

        try:
            digest = (digest_for or base_digest)(base.image)
        except ToolError as exc:
            fail(str(exc))

        depends = member.get("depends_on") or sidecar_names
        init = _copy_init(tree, context, member)
        bodies.append(_member_body(
            member["name"],
            base,
            digest,
            category = accepted["category"],
            slug     = accepted["slug"],
            multiple = multiple,
            publish  = member["name"] == player,
            env      = member.get("env") or [],
            depends  = depends,
            init     = init,
        ))

    for member in sidecars:
        init = _copy_init(tree, context, member)
        bodies.append(_sidecar_body(member, init, publish=member["name"] == player))

    player_body = next(item for item in bodies if item["name"] == player)
    port        = player_body["ports"][0]
    connection  = "{url}" if port["name"] == "http" else "nc {host} {port}"
    flag = accepted.get("flag", {})
    manifest = {
        "apiVersion": "hg.challenge/v1",
        "kind":       "Challenge",
        "metadata": {
            "id":           accepted["slug"],
            "title":        accepted["title"],
            "category":     accepted["category"],
            "description":  accepted["description"] or f"Converted from {accepted['origin']}.",
            "difficulty":   "easy",
            "author":       accepted["author"],
            "value":        100,
            "state":        "hidden",
            "version":      "1",
            "source":       accepted["origin"],
        },
        "spec": {
            "runtime":  "container",
            "spawn":    "image",
            "platform": ["linux/amd64", "linux/arm64"],
            "flags": [{
                "id":      "flag",
                "type":    "dynamic",
                "path":    flag.get("path") or accepted.get("flag_path") or "/app/flag.txt",
                "owner":   "ctf:ctf",
                "mode":    "0400",
                "service": flag.get("service") or player,
                **_format_field(flag),
            }],
            "scripts":  {"test": "private/solve.sh"},
            "services": bodies,
            "networks": [{"name": "default", "internal": True, "members": [item["name"] for item in bodies]}],
            "player":   {"entry": f"{player}.{port['name']}", "connection": connection},
        },
    }
    tree.mkdir(parents=True, exist_ok=True)
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    _private(tree, accepted, port["container"], context if accepted.get("solver_source") else None)
    return {"status": "ok", "base": accepted.get("base") or "", "copied": copied, "dropped": [], "path": str(tree), "slug": accepted["slug"]}


def normalize(directory: Path, *, digest_for=None) -> dict:
    accepted_path = directory / "accepted.json"
    if not accepted_path.is_file():
        fail("accepted.json is missing; run hg challenge convert")

    accepted = read_json(accepted_path)
    snapshot = directory / "snapshot"
    if accepted.get("kind") == "static":
        return _normalize_static(directory, accepted)
    if accepted.get("kind") == "graph":
        return _normalize_graph(directory, accepted, snapshot, digest_for=digest_for)

    context  = _context(snapshot, accepted)
    base     = find_base(accepted["base"])
    dockerfile_path = context / "Dockerfile"
    if not dockerfile_path.is_file():
        fail("candidate has no Dockerfile")

    packages = accepted["packages"] if "packages" in accepted else None
    install  = accepted.get("install") if isinstance(accepted.get("install"), list) else None
    dockerfile, copies, flag_path, dropped = rewrite_dockerfile(
        dockerfile_path.read_text(encoding="utf-8"),
        base,
        context,
        packages,
        install,
        member_entry(accepted.get("entry")),
    )
    if flag_path:
        accepted["flag_path"] = flag_path

    try:
        digest = (digest_for or base_digest)(base.image)
    except ToolError as exc:
        fail(str(exc))

    tree = directory / "tree"
    if tree.exists():
        shutil.rmtree(tree)

    member  = base.member
    service = tree / "services" / member
    service.mkdir(parents=True)
    (service / "Dockerfile").write_text(dockerfile, encoding="utf-8")
    copied: list[str] = []
    for source_rel, dest_rel in copies:
        if Path(dest_rel).name == "Dockerfile":
            continue

        source = context / source_rel
        target = service / dest_rel
        if not source.is_file():
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied.append(dest_rel)

    port    = base.ports[0].container if base.ports else 0
    private = tree / "private"
    private.mkdir()
    if accepted["solver"] == "upstream":
        solve = _solver_text(context / accepted["solver_source"], port)
    else:
        solve = SOLVE_SH

    solver_path = private / "solve.sh"
    solver_path.write_text(solve, encoding="utf-8")
    solver_path.chmod(0o755)
    description = accepted["description"] or f"Converted from {accepted['origin']}."
    (private / "writeup.md").write_text(f"# {accepted['title']}\n\n{description}\n", encoding="utf-8")
    (tree / ".gitignore").write_text("dist/\n.hg/\n", encoding="utf-8")

    _write_manifest(tree, accepted, base, member, digest)
    return {
        "status":   "ok",
        "base":     base.name,
        "copied":   copied,
        "dropped":  dropped,
        "path":     str(tree),
        "slug":     accepted["slug"],
    }
