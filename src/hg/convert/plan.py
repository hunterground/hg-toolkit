"""Heuristic conversion plan. It proposes a base and a slug; it does not write the tree."""

from pathlib                import Path
from typing                 import NamedTuple
from hg.catalog             import BY_NAME, CATEGORIES, Base, category_from_folder
from hg.convert.builder     import resolve_toolchain
from hg.convert.finding     import annotate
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
    placeholder_in,
    rewrite_dockerfile,
)
from hg.convert.runtime     import resolve_php_version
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
WRITEUP_NAMES = {
    "solution.md",
    "writeup.md",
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


class BaseHit(NamedTuple):
    base:     Base
    evidence: tuple[tuple[str, str], ...]


## Helper Functions ------------------------------------------------------------
def _read(path: Path) -> str:
    if not path.is_file() or path.stat().st_size > TEXT_LIMIT:
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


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


def _named(context: Path, names: set[str]) -> Path | None:
    for path in context.rglob("*"):
        if path.is_file() and path.name.lower() in names:
            return path
    return None


def _solver(context: Path) -> Path | None:
    return _named(context, SOLVER_NAMES)


def _writeup(context: Path) -> Path | None:
    return _named(context, WRITEUP_NAMES)


def _rel(context: Path, path: Path | None) -> str:
    return path.relative_to(context).as_posix() if path else ""


def _compose(context: Path) -> dict | None:
    for name in ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml"):
        path = context / name
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
    return None


def _category(ingest: dict, proposed: str) -> str:
    """A catalog category wins. Otherwise use the source group directory."""
    if proposed in CATEGORIES:
        return proposed
    origin = ingest.get("origin") or ""
    if not isinstance(origin, str) or not origin:
        return ""
    return category_from_folder(Path(origin).parent.name)


def _apply_php_version(findings: list[dict], context: Path, upstream: str, base: Base | None, service: str = "") -> tuple[str, bool]:
    """Record the PHP tag decision. The bool is true when version is still open."""
    if base is None:
        return "", False

    decided = resolve_php_version(context, upstream, base, service=service)
    for item in decided["findings"]:
        extra = {key: value for key, value in item.items() if key not in {"code", "message"}}
        findings.append(_finding(item["code"], item["message"], **extra))
    return decided["version"], decided["open"]


def _finding(code: str, message: str, **extra) -> dict:
    item = {"code": code, "message": message}
    item.update(extra)
    return annotate(item)


def _prepare(findings: list) -> None:
    for item in findings:
        if isinstance(item, dict):
            annotate(item)


def _base_choices(hits: list[BaseHit]) -> dict:
    """Legal base names, the description of each one, and the file that matched it."""
    return {
        "choices":       [hit.base.name for hit in hits],
        "descriptions":  {hit.base.name: hit.base.description for hit in hits},
        "evidence":      {
            hit.base.name: [{"kind": kind, "file": path} for kind, path in hit.evidence]
            for hit in hits
        },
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
    """Slug, solver, writeup, and platform findings shared by every kind."""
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
        "solver":   _rel(context, _solver(context)),
        "writeup":  _rel(context, _writeup(context)),
    }


def _write(directory: Path, plan: dict, findings: list[dict]) -> dict:
    _prepare(findings)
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
    choices = surveyed.get("handout_choices") or []
    if choices:
        findings.append(_finding(
            "handout",
            "several directories could be the player handout",
            choices=choices,
        ))
    category = _category(ingest, "")
    if not category:
        findings.append(_finding(
            "category",
            "category could not be inferred for this static challenge",
            choices=sorted(CATEGORIES),
        ))
    plan = {
        "author":       ingest.get("author", ""),
        "base":         "",
        "build_dir":    surveyed.get("build_dir",      ""),
        "build_inputs": surveyed.get("build_inputs",   []),
        "build_scripts": surveyed.get("build_scripts", []),
        "category":     category,
        "contest":      identity["contest"],
        "description":  _description(snapshot, ingest),
        "findings":     findings,
        "flag":         {"path": "", "type": "static", "service": "", "content": content},
        "flag_path":    "",
        "handout_sets": surveyed.get("handout_sets", {}),
        "handouts":     surveyed.get("handouts",     []),
        "id":           ingest["id"],
        "kind":         "static",
        "origin":       ingest.get("origin", ""),
        "platform":     identity["platform"],
        "slug":         identity["slug"],
        "solver":       identity["solver"],
        "title":        _title(ingest["id"]),
        "writeup":      identity["writeup"],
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
        hits           = select_bases(member_context, dockerfile) if dockerfile else []
        bases          = [hit.base for hit in hits]
        bases, builder_name, waiting = _toolchain(findings, member_context, dockerfile, bases)
        if not bases and not waiting:
            findings.append(_finding(
                "no-base",
                f"no catalog base matches {service['upstream'] or service['name']}",
                evidence=_image_evidence(service.get("upstream") or ""),
            ))
        elif len(bases) > 1:
            findings.append(_finding("multiple-bases", "more than one catalog base matches", service=service["name"], **_base_choices(hits)))

        base = bases[0] if bases else None
        if base is not None and chosen_base is None:
            chosen_base = base
        member_version, version_open = _apply_php_version(
            findings, member_context, service["upstream"], base, service["name"],
        )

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
            "builder":      builder_name,
            "version":      member_version,
            "version_open": version_open,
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
        "category":     _category(ingest, chosen_base.category if chosen_base else ""),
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
        "writeup":      identity["writeup"],
    }
    return _write(directory, plan, findings)


_SCAN = {".py", ".js", ".rb", ".php", ".json", ".txt", ".toml", ".yml", ".yaml", ".md"}
_DEPENDENCY = {
    "Cargo.toml",
    "Gemfile",
    "composer.json",
    "go.mod",
    "package-lock.json",
    "package.json",
    "pom.xml",
    "requirements.txt",
}


def _toolchain(findings: list[dict], context: Path, dockerfile: str, bases: list[Base]) -> tuple[list[Base], str, bool]:
    """Add the compile finding. The bool is true when the base is still open."""
    report = resolve_toolchain(context, dockerfile, [base.name for base in bases])
    if not report["needs"]:
        return bases, "", False

    if len(report["builders"]) > 1:
        findings.append(_finding(
            "multiple-builders",
            "several languages need a compile",
            choices=report["builders"],
            evidence=report["evidence"],
            base_for=report.get("base_for") or {},
        ))
    elif len(report["bases"]) > 1:
        findings.append(_finding(
            "builder-base",
            "the compiled program could be served by more than one base",
            choices=report["bases"],
            builder=report["builder"],
            evidence=report["evidence"],
        ))
    else:
        findings.append(_finding(
            "needs-builder",
            f"{report['builder']} compiles the executable for {report['base']}",
            builder=report["builder"],
            base=report["base"],
            evidence=report["evidence"],
        ))

    chosen = list(bases)
    if report["base"] and all(item.name != report["base"] for item in chosen):
        chosen.append(BY_NAME[report["base"]])
    waiting = len(report["builders"]) > 1 or len(report["bases"]) > 1
    return chosen, report["builder"], waiting


def _image_evidence(upstream: str) -> list[dict]:
    if not upstream:
        return []
    return [{"kind": "image", "file": "Dockerfile", "signal": upstream}]


def _signal_kind(path: Path) -> str:
    if path.name in _DEPENDENCY:
        return "dependency"
    if path.suffix.lower() == ".md":
        return "prose"
    return "source"


def _mentions(context: Path, needle: str) -> list[tuple[str, str]]:
    """Files whose text contains needle. Dependency names outrank prose and source."""
    needle = needle.lower()
    found: list[tuple[str, str]] = []
    seen:  set[tuple[str, str]]  = set()
    for path in context.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in _SCAN or path.stat().st_size > TEXT_LIMIT:
            continue
        if needle not in _read(path).lower():
            continue
        item = (_signal_kind(path), path.relative_to(context).as_posix())
        if item in seen:
            continue
        seen.add(item)
        found.append(item)
    return found


def _rel_files(context: Path, paths: list[Path], kind: str) -> list[tuple[str, str]]:
    return [(kind, path.relative_to(context).as_posix()) for path in paths if path.is_file()]


## Main Function ---------------------------------------------------------------
def select_bases(context: Path, dockerfile: str) -> list[BaseHit]:
    upstream = _last_from(dockerfile).lower()
    matched: list[tuple[str, list[tuple[str, str]]]] = []

    def add(name: str, evidence: list[tuple[str, str]]) -> None:
        if name not in BY_NAME or any(existing == name for existing, _evidence in matched):
            return
        matched.append((name, evidence))

    flask = _mentions(context, "flask")
    if flask:
        add("base/web-flask", flask)
    fastapi = _mentions(context, "fastapi")
    if fastapi:
        add("base/web-fastapi", fastapi)

    package_text = _read(context / "package.json").lower()
    if "express" in package_text:
        add("base/web-express", [("dependency", "package.json")])

    sinatra = _mentions(context, "sinatra")
    if (context / "app.rb").is_file() and ("source", "app.rb") not in sinatra:
        sinatra.append(("source", "app.rb"))
    gemfile = context / "Gemfile"
    if gemfile.is_file() and "sinatra" in _read(gemfile).lower() and ("dependency", "Gemfile") not in sinatra:
        sinatra.append(("dependency", "Gemfile"))
    if sinatra:
        add("base/web-sinatra", sinatra)

    php_files = [path for path in context.rglob("*.php") if path.is_file()]
    nginx_files = [
        path for path in context.rglob("*")
        if path.is_file() and path.name.endswith(".conf") and "nginx" in path.name
    ]
    php_evidence = _rel_files(context, php_files, "source")
    if php_files and ("php-fpm" in upstream or "nginx" in upstream or nginx_files):
        evidence = list(php_evidence) + _rel_files(context, nginx_files, "source")
        if upstream:
            evidence.append(("image", "Dockerfile"))
        add("base/web-php-nginx", evidence)
    elif php_files or upstream.startswith("php:"):
        evidence = list(php_evidence)
        if upstream.startswith("php:"):
            evidence.append(("image", "Dockerfile"))
        add("base/web-php-apache", evidence or [("image", "Dockerfile")])

    spring = _mentions(context, "spring-boot")
    pom = context / "pom.xml"
    if pom.is_file() and "spring" in _read(pom).lower() and ("dependency", "pom.xml") not in spring:
        spring.append(("dependency", "pom.xml"))
    if spring:
        add("base/web-spring", spring)

    elf = [
        path for path in context.rglob("*")
        if path.is_file() and path.stat().st_size > 4 and path.read_bytes()[:4] == b"\x7fELF"
    ]
    if elf:
        add("base/pwn-socat", _rel_files(context, elf, "binary"))

    names = [name for name, _evidence in matched]
    python_files = [path for path in context.rglob("*.py") if path.is_file()]
    http_framework = any(name in names for name in ("base/web-flask", "base/web-fastapi"))
    socket_hits = _mentions(context, "socket")
    if python_files and not http_framework and (socket_hits or upstream.startswith("python:")) and not flask:
        if socket_hits and not fastapi:
            add("base/python-socat", _rel_files(context, python_files, "source"))
        elif not matched and upstream.startswith("python:"):
            add("base/python", [("image", "Dockerfile")])

    node_files = [path for path in context.rglob("*.js") if path.is_file()]
    if node_files and "base/web-express" not in {name for name, _evidence in matched}:
        node_evidence: list[tuple[str, str]] = []
        for path in context.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in _SCAN or path.stat().st_size > TEXT_LIMIT:
                continue
            raw = _read(path)
            if "net.createServer" in raw or "net.createserver" in raw.lower().replace(" ", ""):
                node_evidence.append((_signal_kind(path), path.relative_to(context).as_posix()))
        if node_evidence:
            add("base/nodejs-socat", node_evidence)

    html = [path for path in context.rglob("*.html") if path.is_file()]
    if html and not php_files and not matched:
        add("base/web-nginx", _rel_files(context, html, "source"))

    if not matched and upstream.startswith("node"):
        add("base/nodejs", [("image", "Dockerfile")])
    if not matched and any(token in upstream for token in ("openjdk", "eclipse-temurin", "java")):
        add("base/java", [("image", "Dockerfile")])

    return [BaseHit(BY_NAME[name], tuple(evidence)) for name, evidence in matched]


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
        _prepare(findings)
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
    hits            = select_bases(context, dockerfile) if dockerfile else []
    bases           = [hit.base for hit in hits]
    bases, builder_name, waiting = _toolchain(findings, context, dockerfile, bases)
    if not bases and not waiting:
        findings.append(_finding(
            "no-base",
            f"no catalog base matches {upstream or candidate['id']}",
            evidence=_image_evidence(upstream),
        ))
    elif len(bases) > 1:
        findings.append(
            _finding(
                "multiple-bases",
                "more than one catalog base matches",
                **_base_choices(hits),
            )
        )

    chosen = bases[0] if bases else None
    version, _open = _apply_php_version(findings, context, upstream, chosen)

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
        rewritten, copies, found_flag, dropped = rewrite_dockerfile(
            dockerfile, chosen, context, install=install, version=version,
        )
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
        "builder":      builder_name,
        "bases":        [base.name for base in bases],
        "candidate":    candidate["id"],
        "candidates":   [item["id"] for item in candidates],
        "category":     _category(ingest, chosen.category if chosen else ""),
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
        "solver":       _rel(context, _solver(context)),
        "title":        _title(ingest["id"]),
        "writeup":      _rel(context, _writeup(context)),
        "upstream":     upstream,
        "version":      version,
    }
    _prepare(findings)
    write_json(directory / "plan.json", plan)
    if findings:
        review(findings, id=ingest["id"], slug=slug, plan=str(directory / "plan.json"))
    return plan
