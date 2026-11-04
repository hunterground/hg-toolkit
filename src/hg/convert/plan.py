"""Heuristic conversion plan. It proposes a base and a slug; it does not write the tree."""

from pathlib                import Path
from hg.catalog             import BY_NAME, Base
from hg.errors              import review
from hg.convert.inventory   import build_contexts, detect_install, inspect
from hg.convert.rewrite     import (
    alpine_finding,
    dynamic_format,
    flag_in_source,
    foreign_flag_locked,
    inspect_apk,
    literal_in_source,
    logical_lines,
    php_major,
    placeholder_in,
    rewrite_dockerfile,
)
from hg.flags               import accepted, canonical
from hg.convert.slugs       import default_platform_lookup, load_library, next_free, propose_slug
from hg.convert.state       import read_json, write_json
import re
import yaml


TEXT_LIMIT = 200_000
SOLVER_NAMES = {
    "exploit.py",
    "exploit.sh",
    "poc.py",
    "poc.sh",
    "solve.py",
    "solve.sh",
    "solver.py",
    "solver.sh",
}
DEPENDENCY_FILES = {
    "Gemfile",
    "composer.json",
    "go.mod",
    "package-lock.json",
    "package.json",
    "pom.xml",
    "requirements.txt",
}


## Helper Functions ------------------------------------------------------------
def _read(path: Path) -> str:
    if not path.is_file() or path.stat().st_size > TEXT_LIMIT:
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _tree_text(root: Path) -> str:
    parts: list[str] = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".py", ".js", ".rb", ".php", ".json", ".txt", ".toml", ".yml", ".yaml", ".md"}:
            parts.append(_read(path))
    return "\n".join(parts)


def _last_from(dockerfile: str) -> str:
    images = []
    for line in logical_lines(dockerfile):
        if line.upper().startswith("FROM "):
            tokens = line.split()
            image = ""
            for token in tokens[1:]:
                if token.upper() == "AS" or token.startswith("--"):
                    break
                image = token
            if image:
                images.append(image)
    return images[-1] if images else ""


def _solver(context: Path) -> Path | None:
    for path in context.rglob("*"):
        if path.is_file() and path.name.lower() in SOLVER_NAMES:
            return path
    return None


def _compose(context: Path) -> dict | None:
    for name in ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml"):
        path = context / name
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
    return None


def _finding(code: str, message: str, **extra) -> dict:
    item = {"code": code, "message": message}
    item.update(extra)
    return item


def _base_choices(bases: list[Base]) -> dict:
    """Legal base names, plus the description of each one."""
    return {
        "choices":       [base.name for base in bases],
        "descriptions":  {base.name: base.description for base in bases},
    }


def _instruction_names(dockerfile: str) -> list[str]:
    names = []
    seen_from = False
    for line in logical_lines(dockerfile):
        name = line.split(None, 1)[0].upper() if line else ""
        if name == "FROM":
            names = []
            seen_from = True
            continue
        if seen_from:
            names.append(name)
    return names


def _host_mount(service: dict) -> bool:
    for volume in service.get("volumes") or []:
        if isinstance(volume, str) and volume.startswith(("/", "./", "../")):
            return True
    return False


def _title(run_id: str) -> str:
    return re.sub(r"[-_]+", " ", run_id).strip().capitalize() or run_id


def _description(context: Path, ingest: dict) -> str:
    readme = _read(context / "README.md")
    for line in readme.splitlines():
        text = line.strip().lstrip("#").strip()
        if text:
            return text
    return f"Converted from {ingest.get('origin') or ingest['id']}."


def _identity(
    ingest:     dict,
    context:    Path,
    findings:   list[dict],
    *,
    platform_lookup,
    env:        dict | None,
) -> dict:
    """Slug, solver, and platform findings shared by every kind."""
    solver = _solver(context)
    if solver is None:
        findings.append(_finding("missing-solver", "no solver was found; accept one with solver set to stub"))

    contest = ingest.get("contest") or None
    slug, truncated = propose_slug(ingest["id"], contest)
    if truncated:
        findings.append(_finding("slug-truncated", f"proposed slug was cut to {slug}", slug=slug))

    library  = load_library(env)
    platform = platform_lookup(slug)
    if slug in library and library[slug].get("run_id") != ingest["id"]:
        findings.append(_finding("slug-taken", f"{slug} is already in the slug library", choices=[next_free(slug, set(library))]))
    elif platform == "taken":
        findings.append(_finding("slug-taken", f"{slug} is already on the platform", choices=[next_free(slug, set(library))]))
    elif platform == "unknown":
        findings.append(_finding("platform-unknown", f"the platform was not checked for {slug}", slug=slug))
    return {
        "contest":  contest or "",
        "platform": platform,
        "slug":     slug,
        "solver":   str(solver.relative_to(context)) if solver else "",
    }


def _write(directory: Path, plan: dict, findings: list[dict]) -> dict:
    write_json(directory / "plan.json", plan)
    if findings:
        review(findings, id=plan["id"], slug=plan.get("slug") or plan["id"], plan=str(directory / "plan.json"))
    return plan


def _flag_format(message: str) -> dict:
    return _finding("flag-format", message)


def _with_dynamic_format(flag: dict, root: Path, findings: list[dict]) -> dict:
    chosen = dict(flag)
    placeholder = chosen.pop("placeholder", "") or ""
    if not isinstance(placeholder, str):
        placeholder = ""
    if not placeholder:
        placeholder = placeholder_in(root)
    if foreign_flag_locked(root, placeholder):
        findings.append(_flag_format("the flag literal is part of recovery and is not an accepted wrapper"))
    prefix = dynamic_format(root, placeholder)
    if prefix:
        chosen["format"] = prefix
    return chosen


def _static_plan(directory, ingest, snapshot, surveyed, findings, platform_lookup, env) -> dict:
    flag    = surveyed.get("flag", {})
    content = flag.get("content", "")
    source_flags = flag_in_source(snapshot)
    if source_flags:
        findings.append(_finding("flag-in-source", "a flag literal is inside application source", files=source_flags))
    if not content:
        findings.append(_finding("missing-flag", "no flag literal was found in the handout"))
    elif literal_in_source(snapshot, content) and not accepted(content):
        findings.append(_flag_format("the flag literal is part of recovery and is not an accepted wrapper"))
    else:
        converted = canonical(content)
        if converted and not literal_in_source(snapshot, content):
            content = converted

    identity = _identity(ingest, snapshot, findings, platform_lookup=platform_lookup, env=env)
    plan = {
        "author":       ingest.get("author", ""),
        "base":         "",
        "category":     "web",
        "contest":      identity["contest"],
        "description":  _description(snapshot, ingest),
        "findings":     findings,
        "flag":         {"path": "", "type": "static", "service": "", "content": content},
        "flag_path":    "",
        "handouts":     surveyed.get("handouts", []),
        "id":           ingest["id"],
        "kind":         "static",
        "origin":       ingest.get("origin", ""),
        "platform":     identity["platform"],
        "slug":         identity["slug"],
        "solver":       identity["solver"],
        "title":        _title(ingest["id"]),
    }
    return _write(directory, plan, findings)


def _graph_plan(directory, ingest, snapshot, context, candidate, candidates, surveyed, findings, platform_lookup, env) -> dict:
    members  = []
    installs = {}
    sidecars = []
    chosen_base = None
    for service in surveyed["services"]:
        if service["host_mount"]:
            findings.append(_finding("host-mount", f"service {service['name']} asks for extra privileges or a host mount", service=service["name"]))

        if service["role"] == "sidecar":
            image = service["image"]
            if service["digest"]:
                image = f"{image}@{service['digest']}"

            record = {"name": service["name"], "image": image, "digest": service["digest"], "init": service["init"], "env": service["env"], "ports": service["ports"], "depends_on": service["depends_on"]}
            sidecars.append({"name": service["name"], "image": image, "digest": service["digest"]})
            if "@sha256:" not in image and not service["digest"].startswith("sha256:"):
                findings.append(_finding("unpinned-sidecar", f"sidecar {service['name']} has no digest", service=service["name"], image=service["image"]))

            members.append({"role": "sidecar", **record})
            continue

        member_context = context / service["context"] if service["context"] not in {"", "."} else context
        dockerfile     = _read(member_context / "Dockerfile")
        bases          = select_bases(member_context, dockerfile) if dockerfile else []
        if not bases:
            findings.append(_finding("no-base", f"no catalog base matches {service['upstream'] or service['name']}"))
        elif len(bases) > 1:
            findings.append(_finding("multiple-bases", "more than one catalog base matches", service=service["name"], **_base_choices(bases)))

        base = bases[0] if bases else None
        if base is not None and php_major(service["upstream"]) is not None and php_major(service["upstream"]) < 8:
            findings.append(_finding("unsupported-runtime", f"{service['upstream']} cannot run on {base.name}", upstream=service["upstream"], base=base.name))
        if base is not None and chosen_base is None:
            chosen_base = base

        install = detect_install(member_context)
        installs[service["name"]] = install
        if dockerfile:
            apk = inspect_apk(dockerfile)
            if apk["extra"] or apk["opaque"]:
                findings.append(alpine_finding(apk, base.name if base else ""))

        source_flags = flag_in_source(member_context)
        if source_flags:
            findings.append(_finding("flag-in-source", "a flag literal is inside application source", files=source_flags))

        members.append({
            "role":         "build",
            "name":         service["name"],
            "base":         base.name if base else "",
            "context":      service["context"],
            "upstream":     service["upstream"],
            "install":      install,
            "env":          service["env"],
            "ports":        service["ports"],
            "depends_on":   service["depends_on"],
            "init":         service["init"],
        })

    published = surveyed.get("published") or []
    if len(published) > 1:
        findings.append(_finding("player", "several services publish a port", choices=published))

    identity = _identity(ingest, context, findings, platform_lookup=platform_lookup, env=env)
    flag = surveyed.get("flag") or {"path": "/app/flag.txt", "type": "dynamic", "service": (chosen_base.member if chosen_base else "web")}
    service_root = context
    for service in surveyed.get("services") or []:
        if service.get("name") != flag.get("service"):
            continue
        relative = service.get("context") or "."
        service_root = context if relative in {"", "."} else context / relative
        break
    flag = _with_dynamic_format(flag, service_root, findings)
    plan = {
        "author":       ingest.get("author", ""),
        "base":         chosen_base.name if chosen_base else "",
        "candidate":    candidate["id"],
        "candidates":   [item["id"] for item in candidates],
        "category":     chosen_base.category if chosen_base and chosen_base.category in {"web", "reversing", "pwn", "forensic", "crypto", "osint", "mobile", "blockchain"} else "web",
        "contest":      identity["contest"],
        "description":  _description(context, ingest),
        "findings":     findings,
        "flag":         flag,
        "flag_path":    flag.get("path", "/app/flag.txt"),
        "id":           ingest["id"],
        "install":      installs,
        "kind":         "graph",
        "members":      members,
        "origin":       ingest.get("origin", ""),
        "platform":     identity["platform"],
        "player":       published[0] if len(published) == 1 else "",
        "sidecars":     sidecars,
        "slug":         identity["slug"],
        "solver":       identity["solver"],
        "title":        _title(ingest["id"]),
        "upstream":     "",
    }
    return _write(directory, plan, findings)


## Main Function ---------------------------------------------------------------
def select_bases(context: Path, dockerfile: str) -> list[Base]:
    text     = _tree_text(context).lower()
    package  = _read(context / "package.json").lower()
    upstream = _last_from(dockerfile).lower()

    names: list[str] = []
    if "flask" in text or "flask" in _read(context / "requirements.txt").lower():
        names.append("base/web-flask")
    if "fastapi" in text:
        names.append("base/web-fastapi")
    if "express" in package:
        names.append("base/web-express")
    if "sinatra" in text or (context / "app.rb").is_file() or (context / "Gemfile").is_file() and "sinatra" in _read(context / "Gemfile").lower():
        names.append("base/web-sinatra")

    php_files = list(context.rglob("*.php"))
    nginx = any(path.name.endswith(".conf") and "nginx" in path.name for path in context.rglob("*"))
    if php_files and ("php-fpm" in upstream or "nginx" in upstream or nginx):
        names.append("base/web-php-nginx")
    elif php_files or upstream.startswith("php:"):
        names.append("base/web-php-apache")

    if "spring-boot" in text or (context / "pom.xml").is_file() and "spring" in _read(context / "pom.xml").lower():
        names.append("base/web-spring")

    elf = [path for path in context.rglob("*") if path.is_file() and path.stat().st_size > 4 and path.read_bytes()[:4] == b"\x7fELF"]
    if elf:
        names.append("base/pwn-socat")

    python_files   = list(context.rglob("*.py"))
    http_framework = any(name in names for name in ("base/web-flask", "base/web-fastapi"))
    if python_files and not http_framework and ("socket" in text or upstream.startswith("python:")) and "flask" not in text:
        if "socket" in text and "flask" not in text and "fastapi" not in text:
            names.append("base/python-socat")
        elif not names and upstream.startswith("python:"):
            names.append("base/python")

    if "go.mod" in {path.name for path in context.rglob("go.mod")} or list(context.rglob("Cargo.toml")):
        names.append("base/web-native")

    node_files = list(context.rglob("*.js"))
    if node_files and "base/web-express" not in names and ("net.createserver" in text.replace(" ", "") or "net.createServer" in text):
        names.append("base/nodejs-socat")

    html = list(context.rglob("*.html"))
    if html and not php_files and not names:
        names.append("base/web-nginx")

    if not names and upstream.startswith("node"):
        names.append("base/nodejs")
    if not names and any(token in upstream for token in ("openjdk", "eclipse-temurin", "java")):
        names.append("base/java")

    unique: list[str] = []
    for name in names:
        if name not in unique and name in BY_NAME:
            unique.append(name)
    return [BY_NAME[name] for name in unique]


def build_plan(
    directory:          Path,
    *,
    platform_lookup                 = default_platform_lookup,
    env:                dict | None = None,
) -> dict:
    ingest     = read_json(directory / "ingest.json")
    snapshot   = directory / "snapshot"
    candidates = list(ingest.get("candidates", []))

    owned = {item for item in build_contexts(snapshot) if item != "."}
    if owned:
        candidates = [item for item in candidates if item["path"] not in owned]

    findings: list[dict] = []
    if not candidates:
        surveyed = inspect(snapshot)
        if surveyed["kind"] == "static":
            return _static_plan(directory, ingest, snapshot, surveyed, findings, platform_lookup, env)

        findings.append(_finding("no-candidate", "no Dockerfile or compose file was found"))
        plan = {"findings": findings, "id": ingest["id"], "slug": ingest["id"]}
        write_json(directory / "plan.json", plan)
        review(findings, id=ingest["id"], plan=str(directory / "plan.json"))

    candidate = candidates[0]
    if len(candidates) > 1:
        findings.append(
            _finding(
                "multiple-candidates",
                "several challenge directories were found",
                choices=[item["id"] for item in candidates],
            )
        )

    context     = snapshot if candidate["path"] == "." else snapshot / candidate["path"]
    surveyed    = inspect(context)
    if surveyed["kind"] == "graph":
        return _graph_plan(
            directory, ingest, snapshot, context, candidate, candidates, surveyed, findings, platform_lookup, env,
        )
    if surveyed["kind"] == "container" and surveyed["context"] not in {"", "."}:
        context = context / surveyed["context"]
    dockerfile_path = context / "Dockerfile"
    dockerfile      = _read(dockerfile_path) if dockerfile_path.is_file() else ""
    upstream        = _last_from(dockerfile) if dockerfile else ""
    bases           = select_bases(context, dockerfile) if dockerfile else []
    if not bases:
        findings.append(_finding("no-base", f"no catalog base matches {upstream or candidate['id']}"))
    elif len(bases) > 1:
        findings.append(
            _finding(
                "multiple-bases",
                "more than one catalog base matches",
                **_base_choices(bases),
            )
        )

    chosen = bases[0] if bases else None
    if chosen is not None and php_major(upstream) is not None and php_major(upstream) < 8:
        findings.append(
            _finding(
                "unsupported-runtime",
                f"{upstream} cannot run on {chosen.name}",
                upstream = upstream,
                base     = chosen.name,
            )
        )

    if any(name in {"USER", "ENTRYPOINT"} for name in _instruction_names(dockerfile)):
        findings.append(_finding("drops-privilege", "the last stage sets USER or ENTRYPOINT; normalize will drop them"))

    apk = inspect_apk(dockerfile) if dockerfile else {"extra": [], "provided": [], "runs": [], "opaque": False}
    if apk["extra"] or apk["opaque"]:
        findings.append(alpine_finding(apk, chosen.name if chosen else ""))

    source_flags = flag_in_source(context)
    if source_flags:
        findings.append(_finding("flag-in-source", "a flag literal is inside application source", files=source_flags))

    compose = _compose(context)
    sidecars: list[dict] = []
    if compose:
        for name, service in (compose.get("services") or {}).items():
            if not isinstance(service, dict) or service.get("build"):
                continue

            image = str(service.get("image") or "")
            if "@sha256:" not in image:
                findings.append(_finding("unpinned-sidecar", f"sidecar {name} has no digest", service=name, image=image))
            else:
                sidecars.append({"name": name, "image": image})

            if service.get("privileged") or service.get("cap_add") or _host_mount(service):
                findings.append(_finding("host-mount", f"service {name} asks for extra privileges or a host mount", service=name))

    solver = _solver(context)
    if solver is None:
        findings.append(_finding("missing-solver", "no solver was found; accept one with solver set to stub"))

    contest = ingest.get("contest") or None
    slug, truncated = propose_slug(ingest["id"], contest)
    if truncated:
        findings.append(_finding("slug-truncated", f"proposed slug was cut to {slug}", slug=slug))

    library = load_library(env)
    platform = platform_lookup(slug)
    if slug in library and library[slug].get("run_id") != ingest["id"]:
        findings.append(
            _finding(
                "slug-taken",
                f"{slug} is already in the slug library",
                choices=[next_free(slug, set(library))],
            )
        )
    elif platform == "taken":
        findings.append(
            _finding(
                "slug-taken",
                f"{slug} is already on the platform",
                choices=[next_free(slug, set(library))],
            )
        )
    elif platform == "unknown":
        findings.append(
            _finding(
                "platform-unknown",
                f"the platform was not checked for {slug}",
                slug=slug,
            )
        )

    rewritten             = ""
    flag_path             = chosen.flag_path if chosen else "/app/flag.txt"
    copied:     list[str] = []
    dropped:    list[str] = []
    install               = detect_install(context)
    if chosen is not None and dockerfile and not any(item["code"] == "unsupported-runtime" for item in findings):
        rewritten, copies, found_flag, dropped = rewrite_dockerfile(dockerfile, chosen, context, install=install)
        copied = [dest for _source, dest in copies]
        if found_flag:
            flag_path = found_flag
    if isinstance(surveyed.get("flag"), dict) and surveyed["flag"].get("path"):
        flag_path = surveyed["flag"]["path"]
        for name in DEPENDENCY_FILES:
            if (context / name).is_file() and name not in copied and name not in rewritten:
                copied.append(name)

    plan = {
        "apk":          apk,
        "author":       ingest.get("author") or "",
        "base":         chosen.name if chosen else "",
        "bases":        [base.name for base in bases],
        "candidate":    candidate["id"],
        "candidates":   [item["id"] for item in candidates],
        "category":     chosen.category if chosen else "",
        "contest":      contest or "",
        "copied":       copied,
        "description":  _description(context, ingest),
        "dockerfile":   rewritten,
        "dropped":      dropped,
        "findings":     findings,
        "flag":         _with_dynamic_format(
            {"path": flag_path, "type": "dynamic", "service": chosen.member if chosen else "web"},
            context,
            findings,
        ),
        "flag_path":    flag_path,
        "id":           ingest["id"],
        "install":      install,
        "kind":         "container",
        "origin":       ingest.get("origin", ""),
        "platform":     platform,
        "sidecars":     sidecars,
        "slug":         slug,
        "solver":       str(solver.relative_to(context)) if solver else "",
        "title":        _title(ingest["id"]),
        "upstream":     upstream,
    }
    write_json(directory / "plan.json", plan)
    if findings:
        review(findings, id=ingest["id"], slug=slug, plan=str(directory / "plan.json"))
    return plan
