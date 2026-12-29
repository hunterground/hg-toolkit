"""
Static documentation site builder and single-file HTML exporter.

The documentation lives in ``docs/`` in the toolkit checkout and is bundled
inside the ``hg`` package in wheel builds, so ``hg docs`` works from an
editable checkout, an unpacked sdist, or an installed wheel.

Two export modes share the same rendering pipeline:

* ``mode="site"``: a directory of ``.html`` pages mirroring ``docs/`` plus
  ``assets/style.css``, ``assets/site.js``, and a search index. Ready to drop
  onto GitHub Pages, Cloudflare Pages, Netlify, S3, or any static file server.
* ``mode="single"``: one self-contained ``index.html`` with every page inline,
  local CSS/JS, data-URI images from ``docs/``, hash-based page navigation,
  and a ``<noscript>`` fallback that stacks all pages. Can be opened straight
  from disk or hosted anywhere.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses    import dataclass, field
from html.parser    import HTMLParser
from http.server    import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib        import Path
from urllib.parse   import quote, unquote, urlsplit
import base64
import html
import json
import mimetypes
import os
import posixpath
import re
import sys
import webbrowser
import yaml

from hg.docsite.markdown import Heading, render_markdown
from hg.docsite.theme    import SITE_CSS, SITE_JS
from hg.errors           import ToolError


DEFAULT_GITHUB_BASE = "https://github.com/hunterground/hg-toolkit/blob/main"
DEFAULT_RAW_BASE    = "https://raw.githubusercontent.com/hunterground/hg-toolkit/main"
DEFAULT_SITE_TITLE  = "HunterGround Toolkit"
GITHUB_REPO_URL     = "https://github.com/hunterground/hg-toolkit"

_EXTERNAL_SCHEME_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)
_SKIP_DIR_NAMES     = {".git", "__pycache__", ".hg", "node_modules", "site", "dist"}


@dataclass
class DocPage:
    key:         str          # relative posix path without ".md" ("index", "examples/challenge")
    rel_md:      str          # relative posix path with ".md"
    source:      Path
    title:       str
    description: str
    order:       float
    body:        str          # Markdown without YAML frontmatter


@dataclass
class NavGroup:
    title: str
    items: list[DocPage] = field(default_factory=list)


@dataclass
class DocSet:
    root:   Path
    pages:  list[DocPage]
    by_key: dict[str, DocPage]
    nav:    list[NavGroup]
    flat:   list[DocPage]
    assets: dict[str, Path]  # rel posix path -> source path for non-Markdown files


@dataclass
class BuiltSite:
    files:    dict[str, bytes]
    pages:    int
    warnings: list[str]


@dataclass
class ExportReport:
    output:   Path
    mode:     str             # "site" or "single"
    pages:    int
    files:   list[Path]
    warnings: list[str]


## Discovery -------------------------------------------------------------------
def find_docs_dir(source: Path | None = None) -> Path:
    """Locate the toolkit documentation directory (containing ``index.md``)."""
    if source is not None:
        root = source.expanduser().resolve()
        if not root.is_dir():
            raise ToolError(f"documentation source directory does not exist: {root}")
        if not (root / "index.md").is_file():
            raise ToolError(f"documentation source has no index.md: {root}")
        return root

    here = Path(__file__).resolve()
    # 1. Source checkout (normal or editable install): <repo>/docs/index.md.
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "src" / "hg").is_dir():
            candidate = parent / "docs"
            if (candidate / "index.md").is_file():
                return candidate.resolve()
            break
    # 2. Bundled inside the package (wheel or unpacked sdist build).
    bundled = here.parent / "bundled"
    if (bundled / "index.md").is_file():
        return bundled.resolve()
    # 3. Fallback: any ancestor ``docs/`` directory with an index.
    for parent in here.parents:
        candidate = parent / "docs"
        if (candidate / "index.md").is_file():
            return candidate.resolve()
    raise ToolError("could not locate the documentation directory; pass --source <dir>")


def _parse_frontmatter(text: str, source: Path) -> tuple[dict, str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized
    lines = normalized.split("\n")
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        raise ToolError(f"unterminated YAML frontmatter in {source}")
    raw = "\n".join(lines[1:end])
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ToolError(f"invalid YAML frontmatter in {source}: {exc}") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ToolError(f"frontmatter must be a mapping in {source}")
    return data, "\n".join(lines[end + 1:])


def _first_h1(markdown_body: str) -> str | None:
    in_fence = False
    fence_char = ""
    for line in markdown_body.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            stripped_ticks = stripped.lstrip("`~")
            if stripped_ticks == "":
                if not in_fence:
                    in_fence = True
                    fence_char = "`" if stripped.startswith("`") else "~"
                elif stripped[0] == fence_char:
                    in_fence = False
            elif not in_fence and len(stripped) - len(stripped_ticks) >= 3:
                in_fence = True
                fence_char = stripped[0]
            continue
        if in_fence:
            continue
        m = re.match(r"^#\s+(.+?)\s*#*\s*$", line)
        if m:
            text = re.sub(r"`([^`]+)`", r"\1", m.group(1))
            text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
            return text.strip()
    return None


def _dir_title(rel_dir: str) -> str:
    leaf = posixpath.basename(rel_dir)
    words = re.sub(r"[-_]+", " ", leaf).strip()
    return words[:1].upper() + words[1:] if words else rel_dir


def load_docs(docs_dir: Path) -> DocSet:
    """Read every Markdown page and non-Markdown asset under ``docs_dir``."""
    root = docs_dir.expanduser().resolve()
    if not (root / "index.md").is_file():
        raise ToolError(f"no index.md in documentation directory {root}")

    pages: list[DocPage] = []
    assets: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith(".") and d not in _SKIP_DIR_NAMES
        )
        for name in sorted(filenames):
            if name.startswith(".") or name.endswith(".pyc"):
                continue
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if name.lower().endswith(".md"):
                meta, body = _parse_frontmatter(path.read_text(encoding="utf-8"), path)
                key = rel[:-3]
                raw_title = meta.get("title")
                title = (
                    str(raw_title).strip()
                    if isinstance(raw_title, str) and raw_title.strip()
                    else (_first_h1(body) or key.replace("/", " / "))
                )
                raw_desc = meta.get("description")
                description = str(raw_desc).strip() if isinstance(raw_desc, str) else ""
                raw_order = meta.get("order")
                try:
                    order = float(raw_order) if raw_order is not None else 100.0
                except (TypeError, ValueError):
                    order = 100.0
                pages.append(
                    DocPage(
                        key=key,
                        rel_md=rel,
                        source=path,
                        title=title,
                        description=description,
                        order=order,
                        body=body,
                    )
                )
            else:
                assets[rel] = path

    by_key = {p.key: p for p in pages}

    root_pages = sorted(
        (p for p in pages if "/" not in p.key),
        key=lambda p: (0 if p.key == "index" else 1, p.order, p.title.lower()),
    )
    nav: list[NavGroup] = []
    if root_pages:
        nav.append(NavGroup(title="Documentation", items=root_pages))

    subdirs = sorted({p.key.rsplit("/", 1)[0] for p in pages if "/" in p.key})
    for sub in subdirs:
        group_items = [p for p in pages if p.key.rsplit("/", 1)[0] == sub]
        ordered = sorted(
            group_items,
            key=lambda p: (0 if p.key == f"{sub}/index" else 1, p.order, p.title.lower()),
        )
        nav.append(NavGroup(title=_dir_title(sub), items=ordered))

    flat: list[DocPage] = []
    for group in nav:
        for item in group.items:
            if item not in flat:
                flat.append(item)
    return DocSet(root=root, pages=pages, by_key=by_key, nav=nav, flat=flat, assets=assets)


## Search text -----------------------------------------------------------------
def _plain_snippet_text(markdown_text: str) -> str:
    lines: list[str] = []
    in_fence = False
    for line in markdown_text.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not s or set(s) <= {"-", "*", "_"}:
            continue
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"^>\s?", "", s)
        if re.match(r"^\|?[\s:|-]+\|[\s:|-]*$", s):
            continue
        if s.startswith("|"):
            s = " ".join(c.strip() for c in s.strip("|").split("|"))
        s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
        s = s.replace("`", "").replace("**", "").replace("*", "")
        s = re.sub(r"^[-+]\s+", "", s)
        lines.append(s)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()[:6000]


## Link rewriting --------------------------------------------------------------
def _dom_prefixes(docset: DocSet) -> dict[str, str]:
    prefixes: dict[str, str] = {}
    used: set[str] = set()
    for page in docset.pages:
        base = re.sub(r"[^a-zA-Z0-9_-]+", "-", page.key.replace("/", "-")).strip("-") or "page"
        candidate = base
        counter = 1
        while candidate in used:
            candidate = f"{base}-{counter}"
            counter += 1
        used.add(candidate)
        prefixes[page.key] = candidate
    return prefixes


def _split_href(href: str) -> tuple[str, str]:
    """Return ``(path_part, fragment)`` without query or ``#`` delimiters."""
    before_hash, sep, frag = href.partition("#")
    path_part = before_hash.split("?", 1)[0]
    return path_part, (frag if sep else "")


def _github_url(href_path: str, suffix: str, is_image: bool, github_base: str, raw_base: str) -> str:
    rel = href_path
    while rel.startswith("../"):
        rel = rel[3:]
    rel = rel.lstrip("/")
    quoted = "/".join(quote(unquote(part), safe="()!$&'*,;=:@") for part in rel.split("/"))
    root = raw_base if is_image else github_base
    return f"{root.rstrip('/')}/{quoted}{suffix}"


def _data_uri(path: Path) -> str:
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{ctype};base64,{encoded}"


def _make_rewriter(
    docset:       DocSet,
    page:         DocPage,
    mode:         str,
    dom_prefixes: dict[str, str],
    github_base:  str,
    raw_base:     str,
) -> Callable[[str, bool], str]:
    page_dir_md = posixpath.dirname(page.rel_md)
    page_html_dir = posixpath.dirname(page.key + ".html")

    def rewrite(href: str, is_image: bool) -> str:
        if not href or _EXTERNAL_SCHEME_RE.match(href) or href.startswith("data:"):
            return href
        if href.startswith("#"):
            if mode == "site":
                return href
            return f"#{dom_prefixes[page.key]}--{href[1:]}"

        path_part, frag = _split_href(href)
        suffix = href[len(path_part):]  # keeps "?query" and "#fragment" verbatim
        if not path_part:
            if mode == "single" and frag:
                return f"#{dom_prefixes[page.key]}--{frag}"
            return suffix

        joined = posixpath.normpath(posixpath.join(page_dir_md or ".", unquote(path_part)))
        if joined.startswith("../") or joined == "..":
            return _github_url(joined, suffix, is_image, github_base, raw_base)

        if joined.lower().endswith(".md"):
            target_key = joined[:-3]
            if target_key not in docset.by_key:
                # Keep a missing docs/ page local so link validation reports it.
                rel = posixpath.relpath(joined, page_html_dir or ".")
                return f"{rel}{suffix}"
            if mode == "site":
                rel = posixpath.relpath(target_key + ".html", page_html_dir or ".")
                return f"{rel}{suffix}"
            dom = dom_prefixes[target_key]
            return f"#{dom}--{frag}" if frag else f"#page-{dom}"

        if mode == "site" or joined not in docset.assets:
            rel = posixpath.relpath(joined, page_html_dir or ".")
            return f"{rel}{suffix}"

        # Single-file mode: inline local images as data URIs; send file download
        # links to GitHub so no sibling files are needed.
        if is_image:
            return _data_uri(docset.assets[joined])
        return _github_url(joined, suffix, True, github_base, raw_base)

    return rewrite


## HTML fragments --------------------------------------------------------------
class _MarkupScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for k, v in attrs:
            if v is None:
                continue
            if k == "id":
                self.ids.add(v)
            elif k in ("href", "src"):
                self.urls.append(v)


def _toc_html(headings: tuple[Heading, ...], *, href_for: Callable[[str], str]) -> str:
    items = [h for h in headings if h.level in (2, 3)]
    if not items:
        return ""
    rows = []
    for h in items:
        cls = "toc-h3" if h.level == 3 else "toc-h2"
        rows.append(
            f'<li class="{cls}"><a href="{html.escape(href_for(h.id), quote=True)}">{html.escape(h.text)}</a></li>'
        )
    return f'<div class="toc-title">On this page</div><ul>{"".join(rows)}</ul>'


def _nav_html(
    docset:       DocSet,
    active_key:   str | None,
    mode:         str,
    page_href:    Callable[[str], str],
    dom_prefixes: dict[str, str],
) -> str:
    groups_html: list[str] = []
    for group in docset.nav:
        items_html: list[str] = []
        for item in group.items:
            href = page_href(item.key)
            active = ' class="active" aria-current="page"' if item.key == active_key else ""
            data_attr = f' data-page="page-{dom_prefixes[item.key]}"' if mode == "single" else ""
            items_html.append(
                f'<li><a href="{html.escape(href, quote=True)}"{active}{data_attr}>{html.escape(item.title)}</a></li>'
            )
        heading = f'<div class="nav-group-title">{html.escape(group.title)}</div>' if group.title else ""
        groups_html.append(f'<div class="nav-group">{heading}<ul class="nav-list">{"".join(items_html)}</ul></div>')
    return "".join(groups_html)


def _pager_html(prev_p: DocPage | None, next_p: DocPage | None, href_for: Callable[[DocPage], str], data_page: str | None) -> str:
    parts: list[str] = []
    if prev_p is not None:
        parts.append(
            f'<a class="prev" href="{html.escape(href_for(prev_p), quote=True)}">'
            f'<span class="pager-label">Previous</span>{html.escape(prev_p.title)}</a>'
        )
    else:
        parts.append("<span></span>")
    if next_p is not None:
        parts.append(
            f'<a class="next" href="{html.escape(href_for(next_p), quote=True)}">'
            f'<span class="pager-label">Next</span>{html.escape(next_p.title)}</a>'
        )
    attr = f' data-page="{data_page}"' if data_page else ""
    return f'<nav class="pager"{attr} aria-label="Pagination">{"".join(parts)}</nav>'


def _head_html(*, site_title: str, version: str, page_title: str, description: str, root_href: str, single: bool) -> str:
    desc_meta = f'<meta name="description" content="{html.escape(description, quote=True)}">\n' if description else ""
    if single:
        css_block = f"<style>\n{SITE_CSS}\n</style>"
    else:
        css_href = html.escape(f"{root_href}assets/style.css", quote=True)
        css_block = f'<link rel="stylesheet" href="{css_href}">'
    brand_href = "#page-index" if single else f"{root_href}index.html"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page_title)} · {html.escape(site_title)}</title>
{desc_meta}{css_block}
</head>
<body>
<header class="topbar">
  <button class="nav-toggle" type="button" aria-label="Toggle navigation">☰ Menu</button>
  <a class="brand" href="{html.escape(brand_href, quote=True)}">{html.escape(site_title)}<span class="brand-badge">v{html.escape(version)}</span></a>
  <div class="topbar-spacer"></div>
  <div class="topbar-actions">
    <div class="search-box">
      <input type="search" id="doc-search" placeholder="Search docs…" autocomplete="off" aria-label="Search documentation">
      <div class="search-results" id="search-results" role="listbox"></div>
    </div>
    <a class="btn-icon" href="{GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub</a>
    <button class="btn-icon" type="button" id="theme-toggle">Theme</button>
  </div>
</header>
"""


def _tail_html(*, single: bool, root_href: str, site_title: str, search_json: str) -> str:
    if single:
        scripts = (
            f"<script>\nwindow.HG_SEARCH_INDEX = {search_json};\n</script>\n"
            f"<script>\n{SITE_JS}\n</script>"
        )
    else:
        scripts = (
            f'<script src="{html.escape(root_href, quote=True)}assets/search-data.js"></script>\n'
            f'<script src="{html.escape(root_href, quote=True)}assets/site.js"></script>'
        )
    noscript = (
        "<noscript><style>.doc-page { display: block !important; } .sidebar, .toc { display: none !important; }"
        " .layout { grid-template-columns: minmax(0, 1fr); }</style></noscript>"
    )
    return (
        f'<footer class="site-footer">{html.escape(site_title)} documentation · exported by <code>hg docs</code></footer>\n'
        f"{noscript}\n{scripts}\n</body>\n</html>\n"
    )


## Builders --------------------------------------------------------------------
def _validate_links(html_pages: dict[str, str], all_targets: set[str], warnings: list[str]) -> None:
    """Check that internal links point to exported pages, assets, and IDs."""
    ids_by_file: dict[str, set[str]] = {}
    for rel, text in html_pages.items():
        scanner = _MarkupScanner()
        scanner.feed(text)
        ids_by_file[rel] = scanner.ids

    for rel, text in html_pages.items():
        scanner = _MarkupScanner()
        scanner.feed(text)
        base_dir = posixpath.dirname(rel)
        for url in scanner.urls:
            if not url or url.startswith("data:") or _EXTERNAL_SCHEME_RE.match(url):
                continue
            path_part, frag = _split_href(url)
            target = posixpath.normpath(posixpath.join(base_dir or ".", unquote(path_part))) if path_part else rel
            if target not in all_targets:
                warnings.append(f"{rel}: broken internal link {url!r} (missing {target})")
                continue
            if frag and target in ids_by_file and frag not in ids_by_file[target]:
                warnings.append(f"{rel}: broken fragment #{frag} in {url!r}")


def _search_json(docset: DocSet, page_urls: dict[str, str], rendered: dict[str, tuple[str, tuple[Heading, ...]]]) -> str:
    records = []
    for page in docset.pages:
        _body, headings = rendered[page.key]
        text = _plain_snippet_text(page.body)
        records.append(
            {
                "title":    page.title,
                "url":      page_urls[page.key],
                "headings": [h.text for h in headings if h.level in (2, 3)],
                "text":     f"{page.description} {text}".strip(),
            }
        )
    return json.dumps(records, ensure_ascii=False)


def build_site(
    docset:      DocSet,
    *,
    mode:        str = "site",
    site_title:  str = DEFAULT_SITE_TITLE,
    github_base: str = DEFAULT_GITHUB_BASE,
    raw_base:    str = DEFAULT_RAW_BASE,
) -> BuiltSite:
    """Render a ``DocSet`` to an in-memory mapping of relative paths to bytes."""
    if mode not in ("site", "single"):
        raise ValueError(f"unknown docs build mode {mode!r}")

    from hg.release import __version__

    dom_prefixes = _dom_prefixes(docset)
    warnings: list[str] = []
    files: dict[str, bytes] = {}
    html_pages: dict[str, str] = {}
    rendered: dict[str, tuple[str, tuple[Heading, ...]]] = {}

    # Rendering is deterministic: link targets only depend on page keys and
    # fragment strings from the source, never on other pages' heading lists.
    for p in docset.pages:
        prefix = f"{dom_prefixes[p.key]}--" if mode == "single" else ""
        rewriter = _make_rewriter(docset, p, mode, dom_prefixes, github_base, raw_base)
        r = render_markdown(p.body, link_rewriter=rewriter, heading_id_prefix=prefix)
        rendered[p.key] = (r.html, r.headings)

    if mode == "site":
        page_urls = {p.key: p.key + ".html" for p in docset.pages}
        for p in docset.pages:
            body_html, headings = rendered[p.key]
            html_rel = p.key + ".html"
            page_dir = posixpath.dirname(html_rel)
            root_prefix = posixpath.relpath(".", page_dir or ".")
            root_href = "" if root_prefix == "." else root_prefix + "/"

            nav = _nav_html(
                docset,
                active_key=p.key,
                mode=mode,
                page_href=lambda k: posixpath.relpath(k + ".html", page_dir or "."),
                dom_prefixes=dom_prefixes,
            )
            toc = _toc_html(headings, href_for=lambda hid: f"#{hid}")
            pos = docset.flat.index(p)
            prev_p = docset.flat[pos - 1] if pos > 0 else None
            next_p = docset.flat[pos + 1] if pos + 1 < len(docset.flat) else None
            pager = _pager_html(
                prev_p,
                next_p,
                lambda tp: posixpath.relpath(tp.key + ".html", page_dir or "."),
                data_page=None,
            )
            page_title = f"{site_title} — {p.title}" if p.key == "index" else p.title
            page_doc = (
                _head_html(
                    site_title=site_title,
                    version=__version__,
                    page_title=page_title,
                    description=p.description,
                    root_href=root_href,
                    single=False,
                )
                + f'<div class="layout">\n<nav class="sidebar" aria-label="Documentation navigation">\n{nav}\n</nav>\n'
                + f'<main class="content">\n<article class="doc">\n{body_html}\n{pager}\n</article>\n</main>\n'
                + f'<aside class="toc" aria-label="Table of contents">{toc}</aside>\n'
                + "</div>\n"
                + _tail_html(
                    single=False,
                    root_href=root_href,
                    site_title=site_title,
                    search_json="",
                )
            )
            html_pages[html_rel] = page_doc
            files[html_rel] = page_doc.encode("utf-8")

        files["assets/style.css"] = SITE_CSS.encode("utf-8")
        files["assets/site.js"] = SITE_JS.encode("utf-8")
        files["assets/search-data.js"] = (
            "window.HG_SEARCH_INDEX = " + _search_json(docset, page_urls, rendered) + ";\n"
        ).encode("utf-8")
        for rel_asset, src_path in docset.assets.items():
            files[rel_asset] = src_path.read_bytes()

        _validate_links(html_pages, set(files), warnings)
    else:
        page_urls = {p.key: f"#page-{dom_prefixes[p.key]}" for p in docset.pages}
        nav = _nav_html(
            docset,
            active_key=docset.flat[0].key if docset.flat else None,
            mode=mode,
            page_href=lambda k: page_urls[k],
            dom_prefixes=dom_prefixes,
        )
        sections: list[str] = []
        tocs: list[str] = []
        for p in docset.pages:
            body_html, headings = rendered[p.key]
            pos = docset.flat.index(p)
            dom = dom_prefixes[p.key]
            page_dom_id = f"page-{dom}"
            prev_p = docset.flat[pos - 1] if pos > 0 else None
            next_p = docset.flat[pos + 1] if pos + 1 < len(docset.flat) else None
            pager = _pager_html(
                prev_p,
                next_p,
                lambda tp: f"#page-{dom_prefixes[tp.key]}",
                data_page=page_dom_id,
            )
            active_cls = " active" if p.key == (docset.flat[0].key if docset.flat else "") else ""
            sections.append(
                f'<article class="doc doc-page{active_cls}" id="{page_dom_id}">\n{body_html}\n{pager}\n</article>'
            )
            toc_inner = _toc_html(headings, href_for=lambda hid: f"#{hid}")
            display_style = "" if active_cls else ' style="display: none"'
            tocs.append(f'<div class="toc-list" data-page="{page_dom_id}"{display_style}>{toc_inner}</div>')

        single_html = (
            _head_html(
                site_title=site_title,
                version=__version__,
                page_title="Documentation",
                description="Complete HunterGround Toolkit documentation in one file.",
                root_href="",
                single=True,
            )
            + f'<div class="layout">\n<nav class="sidebar" aria-label="Documentation navigation">\n{nav}\n</nav>\n'
            + f'<main class="content">\n{"".join(sections)}\n</main>\n'
            + f'<aside class="toc" aria-label="Table of contents">{"".join(tocs)}</aside>\n'
            + "</div>\n"
            + _tail_html(
                single=True,
                root_href="",
                site_title=site_title,
                search_json=_search_json(docset, page_urls, rendered),
            )
        )
        files["index.html"] = single_html.encode("utf-8")
        _validate_links({"index.html": single_html}, set(files), warnings)

    # Deduplicate while preserving order.
    seen: set[str] = set()
    unique_warnings: list[str] = []
    for w in warnings:
        if w not in seen:
            seen.add(w)
            unique_warnings.append(w)
    return BuiltSite(files=files, pages=len(docset.pages), warnings=unique_warnings)


## Public API ------------------------------------------------------------------
def export_docs(
    *,
    output:      Path,
    source:      Path | None = None,
    single_file: bool = False,
    site_title:  str = DEFAULT_SITE_TITLE,
    github_base: str = DEFAULT_GITHUB_BASE,
    raw_base:    str = DEFAULT_RAW_BASE,
    strict:      bool = False,
) -> ExportReport:
    """Export the documentation to a static site directory or one HTML file."""
    docs_dir = find_docs_dir(source)
    docset = load_docs(docs_dir)
    mode = "single" if single_file else "site"
    built = build_site(
        docset,
        mode=mode,
        site_title=site_title,
        github_base=github_base,
        raw_base=raw_base,
    )

    if strict and built.warnings:
        raise ToolError(
            f"documentation export found {len(built.warnings)} broken internal link(s):\n  "
            + "\n  ".join(built.warnings[:20])
        )

    target = output.expanduser()
    written: list[Path] = []
    if single_file:
        if target.is_dir() or str(output).endswith(("/", os.sep)) or target.suffix.lower() not in (".html", ".htm"):
            file_path = target / "index.html"
        else:
            file_path = target
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(built.files["index.html"])
        written.append(file_path.resolve())
        out_path = file_path.resolve()
    else:
        target.mkdir(parents=True, exist_ok=True)
        for rel, content in sorted(built.files.items()):
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            written.append(dest.resolve())
        out_path = target.resolve()

    return ExportReport(
        output=out_path,
        mode=mode,
        pages=built.pages,
        files=written,
        warnings=built.warnings,
    )


def serve_docs(
    *,
    source:       Path | None = None,
    host:         str = "127.0.0.1",
    port:         int = 8000,
    site_title:   str = DEFAULT_SITE_TITLE,
    github_base:  str = DEFAULT_GITHUB_BASE,
    open_browser: bool = False,
    on_ready:     Callable[[str], None] | None = None,
) -> None:
    """Serve the docs from memory, rebuilding from Markdown on every request."""
    docs_dir = find_docs_dir(source)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:
            sys.stderr.write("[hg docs] %s\n" % (fmt % args))

        def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler API)
            raw_path = unquote(urlsplit(self.path).path)
            if raw_path in ("/", ""):
                raw_path = "/index.html"
            rel = posixpath.normpath(raw_path.lstrip("/"))
            if rel.startswith("..") or rel == ".":
                self.send_error(403, "Forbidden")
                return

            try:
                docset = load_docs(docs_dir)
                built = build_site(docset, mode="site", site_title=site_title, github_base=github_base)
            except ToolError as exc:
                body = f"<!doctype html><title>Docs error</title><pre>{html.escape(str(exc))}</pre>".encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            payload = built.files.get(rel)
            if payload is None:
                self.send_error(404, "Not Found")
                return
            ctype = "application/octet-stream"
            if rel.endswith(".html"):
                ctype = "text/html; charset=utf-8"
            elif rel.endswith(".css"):
                ctype = "text/css; charset=utf-8"
            elif rel.endswith(".js"):
                ctype = "application/javascript; charset=utf-8"
            elif rel.endswith(".json"):
                ctype = "application/json; charset=utf-8"
            elif rel.endswith(".svg"):
                ctype = "image/svg+xml"
            elif rel.endswith(".png"):
                ctype = "image/png"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{httpd.server_address[1]}/"
    if open_browser:
        webbrowser.open(url)
    if on_ready is not None:
        on_ready(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
