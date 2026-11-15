"""
Apply an accepted plan. This writes the initial challenge tree.

A later port may edit the destination service tree. Resume keeps that port
when the template inputs are unchanged.
"""

from pathlib                import Path
from hg.catalog             import challenge_image_name, find_base
from hg.errors              import ToolError, fail
from hg.flags               import DEFAULT_PREFIX, PREFIXES, rewrite_text
from hg.scaffold            import SOLVE_SH, base_digest
from hg.convert.agents      import write_agents
from hg.convert.inventory   import inspect
from hg.convert.policy      import read_candidates
from hg.convert.rewrite     import member_entry, rewrite_dockerfile
from hg.convert.runtime     import catalog_tag
from hg.convert.state       import read_json, write_json
import hashlib
import json
import re
import shutil
import yaml


_FILE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_TEMPLATE  = "template.json"


## Helper Functions ------------------------------------------------------------
def _format_field(flag: dict) -> dict:
    fmt = flag.get("format") if isinstance(flag, dict) else None
    if isinstance(fmt, str) and fmt in PREFIXES and fmt != DEFAULT_PREFIX:
        return {"format": fmt}
    return {}


def _stage(record: dict) -> dict:
    return {
        "builder":       record.get("builder",      ""),
        "build_run":     record.get("build_run",    ""),
        "artifact":      record.get("artifact",     ""),
        "artifact_dest": record.get("artifact_dest",""),
    }


def template_hash(accepted: dict) -> str:
    """Hash the inputs that rewrite the Dockerfile."""
    members = []
    for member in accepted.get("members") or []:
        if not isinstance(member, dict):
            continue

        members.append({
            "name":    member.get("name", ""),
            "base":    member.get("base", ""),
            "version": str(member.get("version", "")),
            "install": member.get("install", []),
            **_stage(member),
        })
    payload = {
        "base":     accepted.get("base", ""),
        "version":  str(accepted.get("version", "")),
        "packages": accepted["packages"] if "packages" in accepted else None,
        "install":  accepted.get("install", []),
        "entry":    accepted.get("entry",   {}),
        "members":  members,
        **_stage(accepted),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _record_template(directory: Path, accepted: dict, body: dict) -> dict:
    """Write template.json and say whether this write matches the previous one."""
    marker   = directory / _TEMPLATE
    previous = ""
    if marker.is_file():
        recorded = read_json(marker)
        if isinstance(recorded.get("hash"), str):
            previous = recorded["hash"]
    current = template_hash(accepted)
    write_json(marker, {"hash": current})
    body["preserve"] = bool(previous) and previous == current
    return body


def _fresh_tree(directory: Path) -> Path:
    """Replace the written tree and keep an AGENTS.md the agent has edited."""
    tree    = directory / "tree"
    current = tree / "AGENTS.md"
    kept    = current.read_text(encoding="utf-8") if current.is_file() else None
    if tree.exists():
        shutil.rmtree(tree)

    tree.mkdir(parents=True)
    if kept is not None:
        (tree / "AGENTS.md").write_text(kept, encoding="utf-8")
    else:
        write_agents(tree, kind="challenge")
    return tree


def _context(snapshot: Path, accepted: dict) -> Path:
    candidate = next(item for item in read_candidates(snapshot, accepted | {"candidates": [accepted["candidate"]]}) if item["id"] == accepted["candidate"])
    context = snapshot if candidate["path"] == "." else snapshot / candidate["path"]
    if (context / "Dockerfile").is_file():
        return context

    surveyed = inspect(context)
    relative = surveyed.get("context", ".")
    if surveyed.get("kind") == "container" and relative not in {"", "."}:
        nested = context / relative
        if (nested / "Dockerfile").is_file():
            return nested
    return context


def _solver_text(source: Path, port: int) -> str:
    text = source.read_text(encoding="utf-8")
    for host in ("127.0.0.1", "localhost", "0.0.0.0"):
        text = text.replace(host, "$CHALLENGE_HOST")

    if port:
        text = re.sub(rf"(?<!\d){port}(?!\d)", "$CHALLENGE_PORT", text)
    if not text.endswith("\n"):
        text += "\n"
    return text


def _lookup_digest(digest_for, tag: str) -> str | None:
    """The hub digest. A missing version tag is omitted; a missing :latest still fails."""
    try:
        return (digest_for or base_digest)(tag)
    except ToolError as exc:
        if tag.endswith(":latest"):
            fail(str(exc))
        return None


def _build_block(context: str, digest: str | None) -> dict:
    block = {"context": context, "dockerfile": "Dockerfile"}
    if digest:
        block["fromDigest"] = digest
    return block


def _write_manifest(tree: Path, accepted: dict, base, member: str, digest: str | None) -> None:
    port  = base.ports[0]
    image = challenge_image_name(accepted["category"], accepted["slug"], member, multiple=False)
    health: dict = {"type": base.health_type}
    if base.health_port:
        health["port"] = base.health_port
    if base.health_path:
        health["path"] = base.health_path

    service = {
        "name":  member,
        "build": _build_block(f"services/{member}", digest),
        "image": {"name": image},
        "ports": [
            {
                "name":      item.name,
                "container": item.container,
                "protocol":  item.protocol,
                "publish":   item.publish,
            }
            for item in base.ports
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
            "scripts": _scripts(accepted),
            "services": members,
            "networks": [
                {"name": "default", "internal": True, "members": [item["name"] for item in members]}
            ],
            "player": {"entry": f"{member}.{port.name}", "connection": base.connection},
        },
    }
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


def _readme_name(path: str) -> bool:
    return Path(path).name.lower() in {"readme", "readme.md"}


def _generated(accepted: dict) -> bool:
    """True when a build directory produces player files other than the README."""
    if not accepted.get("build_dir"):
        return False
    return any(not _readme_name(item) for item in accepted.get("handouts") or [])


def _player_names(paths: list[str]) -> list[tuple[str, str]]:
    named: list[tuple[str, str]] = []
    seen: set[str] = set()
    for relative in paths:
        name = Path(relative).name
        if name in seen:
            fail(f"handout name {name} is duplicated")
        if _FILE_NAME.fullmatch(name) is None:
            fail(f"handout name {name!r} is not a file name")
        seen.add(name)
        named.append((relative, name))
    return named


def _scripts(accepted: dict) -> dict:
    scripts = {}
    if accepted.get("solver") in {"stub", "upstream"}:
        scripts["test"] = "private/solve.sh"
    if _generated(accepted):
        scripts["build"] = "private/build.sh"
    return scripts


def _private(tree: Path, accepted: dict, port: int, context: Path | None) -> None:
    private = tree / "private"
    private.mkdir()
    solver = accepted.get("solver")
    if solver == "upstream":
        if context is None:
            fail("solver upstream was requested but no solver file was found")

        source = context / accepted["solver_source"]
        if not source.is_file():
            fail(f"solver file is missing: {accepted['solver_source']}")
        text = _solver_text(source, port)

    elif solver == "stub":
        text = SOLVE_SH
    else:
        text = ""

    if text:
        solver_path = private / "solve.sh"
        solver_path.write_text(text, encoding="utf-8")
        solver_path.chmod(0o755)

    writeup = accepted.get("writeup") or ""
    if writeup:
        if context is None:
            fail(f"writeup file is missing: {writeup}")

        source = context / writeup
        if not source.is_file():
            fail(f"writeup file is missing: {writeup}")

        (private / "writeup.md").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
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


def _member_body(
    name:       str, 
    base, 
    digest:     str | None, 
    *, 
    category:   str, 
    slug:       str, 
    multiple:   bool, 
    publish:    bool, 
    env:        list | None, 
    depends:    list | None, 
    init:       list | None,
) -> dict:
    port = base.ports[0]
    health: dict = {"type": base.health_type, "port": port.container}
    if base.health_path:
        health["path"] = base.health_path

    body = {
        "name":  name,
        "build": _build_block(f"services/{name}", digest),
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


def _copy_upstream(tree: Path, snapshot: Path, paths: list[str]) -> None:
    for relative in paths:
        source = snapshot / relative
        if not source.is_file():
            continue
        target = tree / "private" / "upstream" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _write_build_stub(tree: Path, accepted: dict, handouts: list[str]) -> None:
    lines = [
        "#!/bin/sh",
        "# Convert stub. Replace this script.",
        "# Inputs:",
    ]
    inputs = accepted.get("build_inputs") or []
    if inputs:
        lines.extend(f"#   private/upstream/{item}" for item in inputs)
    else:
        lines.append("#   private/upstream/")
    lines.append("# Expected outputs:")
    lines.extend(f"#   dist/{name}" for _relative, name in _player_names(handouts))
    lines.extend([
        "echo \"build.sh is a stub\" >&2",
        "exit 1",
        "",
    ])
    path = tree / "private" / "build.sh"
    path.write_text("\n".join(lines), encoding="utf-8")
    path.chmod(0o755)


def _stage_handout(tree: Path, snapshot: Path, relative: str, name: str, flag: dict) -> dict:
    source = snapshot / relative
    target = tree / name
    shutil.copy2(source, target)
    if _readme_name(name):
        content = flag.get("content") or ""
        if isinstance(content, str) and content:
            text = target.read_text(encoding="utf-8")
            rewritten = rewrite_text(text, content)
            if rewritten != text:
                target.write_text(rewritten, encoding="utf-8")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return {"name": name, "source": "staging", "sha256": digest}


def _normalize_static(directory: Path, accepted: dict) -> dict:
    snapshot = directory / "snapshot"
    tree = _fresh_tree(directory)
    handouts = [item for item in (accepted.get("handouts") or []) if isinstance(item, str)]
    generated = _generated(accepted)
    flag = accepted.get("flag", {})
    if generated:
        player = [item for item in handouts if not _readme_name(item)]
        files = [{"name": name, "source": "build"} for _relative, name in _player_names(player)]
        copied = [item["name"] for item in files]
    else:
        files = []
        copied = []
        for relative, name in _player_names(handouts):
            if not (snapshot / relative).is_file():
                continue
            files.append(_stage_handout(tree, snapshot, relative, name, flag))
            copied.append(name)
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
            "scripts": _scripts(accepted),
            "files":   files,
        },
    }
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    _private(tree, accepted, 0, snapshot)
    if accepted.get("build_dir"):
        _copy_upstream(tree, snapshot, accepted.get("build_inputs") or [])
        if generated:
            _copy_upstream(tree, snapshot, [item for item in handouts if not _readme_name(item)])
            _write_build_stub(tree, accepted, [item for item in handouts if not _readme_name(item)])
    return _record_template(directory, accepted, {
        "status": "ok", "base": "", "copied": copied, "dropped": [], "path": str(tree), "slug": accepted["slug"],
    })


def _normalize_graph(directory: Path, accepted: dict, snapshot: Path, *, digest_for=None) -> dict:
    context = _context(snapshot, accepted)
    tree = _fresh_tree(directory)

    builds   = [item for item in accepted.get("members") or [] if item.get("role") == "build"]
    sidecars = [item for item in accepted.get("members") or [] if item.get("role") == "sidecar"]
    if not builds and not sidecars:
        fail("graph has no services")

    multiple = len(builds) > 1
    player   = accepted.get("player") or (builds[0]["name"] if builds else sidecars[0]["name"])
    sidecar_names = [item["name"] for item in sidecars]
    bodies   = []
    copied:      list[str] = []
    unpublished: list[str] = []
    for member in builds:
        base = find_base(member["base"])
        member_root = context if member.get("context") in {None, "", "."} else context / member["context"]
        dockerfile_path = member_root / "Dockerfile"
        if not dockerfile_path.is_file():
            fail(f"{member['name']} has no Dockerfile")
        install  = _member_install(accepted, member)
        packages = accepted["packages"] if "packages" in accepted else None
        version  = str(member.get("version", ""))
        text, copies, _flag, _dropped = rewrite_dockerfile(
            dockerfile_path.read_text(encoding="utf-8"),
            base,
            member_root,
            packages,
            install = install,
            entry   = member_entry(accepted.get("entry"), member["name"]),
            build   = _build_spec(member),
            version = version,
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

        tag = catalog_tag(base, version)
        digest = _lookup_digest(digest_for, tag)
        if digest is None:
            unpublished.append(tag)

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
            "scripts":  _scripts(accepted),
            "services": bodies,
            "networks": [{"name": "default", "internal": True, "members": [item["name"] for item in bodies]}],
            "player":   {"entry": f"{player}.{port['name']}", "connection": connection},
        },
    }
    tree.mkdir(parents=True, exist_ok=True)
    (tree / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    _private(tree, accepted, port["container"], context)
    body = {"status": "ok", "base": accepted.get("base", ""), "copied": copied, "dropped": [], "path": str(tree), "slug": accepted["slug"]}
    if unpublished:
        body["base-unpublished"] = unpublished
    return _record_template(directory, accepted, body)


def _build_spec(record: dict) -> dict | None:
    if not record.get("builder") or not record.get("build_run"):
        return None
    return {
        "builder":       record["builder"],
        "build_run":     record["build_run"],
        "artifact":      record.get("artifact") or "",
        "artifact_dest": record.get("artifact_dest") or "",
    }


## Main Functions --------------------------------------------------------------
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
    version  = str(accepted.get("version", ""))
    dockerfile, copies, flag_path, dropped = rewrite_dockerfile(
        dockerfile_path.read_text(encoding="utf-8"),
        base,
        context,
        packages,
        install,
        member_entry(accepted.get("entry")),
        _build_spec(accepted),
        version,
    )
    if flag_path:
        accepted["flag_path"] = flag_path

    tag = catalog_tag(base, version)
    digest = _lookup_digest(digest_for, tag)

    tree = _fresh_tree(directory)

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

    port = base.ports[0].container if base.ports else 0
    _private(tree, accepted, port, context)
    _write_manifest(tree, accepted, base, member, digest)

    body = {
        "status":   "ok",
        "base":     base.name,
        "copied":   copied,
        "dropped":  dropped,
        "path":     str(tree),
        "slug":     accepted["slug"],
    }
    if digest is None:
        body["base-unpublished"] = [tag]
    return _record_template(directory, accepted, body)
