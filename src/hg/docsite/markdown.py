"""
Dependency-free Markdown to HTML conversion for the toolkit documentation.

Supports the GitHub-flavored Markdown constructs used in ``docs/`` and in
project READMEs: ATX headings with GitHub-style anchor slugs, fenced and
indented code blocks, pipe tables with alignment, blockquotes, nested
ordered and unordered lists, horizontal rules, reference-style link
definitions, inline code, emphasis, strong, strikethrough, links, images,
and autolinks. Raw HTML is not passed through (it is escaped), and HTML
comments are dropped, so exported pages can be published without trusting
the Markdown input.
"""

from __future__ import annotations

from collections.abc    import Callable
from dataclasses        import dataclass
import html
import re


LinkRewriter = Callable[[str, bool], str]
"""``(href, is_image) -> href`` mapping applied to every link and image URL."""


@dataclass(frozen=True)
class Heading:
    level: int
    text:  str
    id:    str


@dataclass(frozen=True)
class Rendered:
    html:     str
    headings: tuple[Heading, ...]


_HEADING_RE    = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
_FENCE_RE      = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*(.*)$")
_HR_RE         = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_UL_RE         = re.compile(r"^([ \t]*)[-*+][ \t]+(.*)$")
_OL_RE         = re.compile(r"^([ \t]*)(\d{1,9})[.)][ \t]+(.*)$")
_QUOTE_RE      = re.compile(r"^ {0,3}>[ \t]?(.*)$")
_REF_DEF_RE    = re.compile(r'^ {0,3}\[([^\]]+)\]:\s*(\S+)(?:\s+["\'].*["\'])?\s*$')
_TABLE_SEP_RE  = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_COMMENT_OPEN  = re.compile(r"^ {0,3}<!--")


def slugify(text: str) -> str:
    """GitHub-compatible heading slug from plain text."""
    value = text.strip().lower()
    value = re.sub(r"[^\w\- ]", "", value, flags=re.UNICODE)
    value = value.replace(" ", "-")
    return value or "section"


def _plain_text(markdown_text: str) -> str:
    """Strip inline Markdown markers for heading slugs and TOC labels."""
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", markdown_text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", text)
    text = re.sub(r"`+([^`]+)`+", r"\1", text)
    text = re.sub(r"(\*\*|__|~~|\*|_)(.+?)(\1)", r"\2", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


def _split_table_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith(r"\|"):
        text = text[:-1]
    cells: list[str] = []
    current: list[str] = []
    in_code = False
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in ("|", "\\"):
            current.append(text[index + 1])
            index += 2
            continue
        if char == "`":
            in_code = not in_code
        if char == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    cells.append("".join(current).strip())
    return cells


def _table_aligns(sep: str, count: int) -> list[str | None]:
    parts = _split_table_row(sep)
    aligns: list[str | None] = []
    for part in parts[:count]:
        left  = part.startswith(":")
        right = part.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        elif left:
            aligns.append("left")
        else:
            aligns.append(None)
    while len(aligns) < count:
        aligns.append(None)
    return aligns


def _is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    header = lines[index]
    sep    = lines[index + 1]
    if "|" not in header or not _TABLE_SEP_RE.match(sep):
        return False
    return len(_split_table_row(sep)) == len(_split_table_row(header))


def _is_block_start(lines: list[str], index: int) -> bool:
    line = lines[index]
    if not line.strip():
        return True
    return bool(
        _HEADING_RE.match(line)
        or _FENCE_RE.match(line)
        or _HR_RE.match(line)
        or _QUOTE_RE.match(line)
        or _UL_RE.match(line)
        or _OL_RE.match(line)
        or _COMMENT_OPEN.match(line)
        or _is_table_start(lines, index)
    )


_INLINE_RE = re.compile(
    "|".join(
        [
            r"(?P<img>!\[(?P<img_alt>[^\]]*)\]\(\s*(?P<img_src><[^>]+>|[^)\s]+)(?:\s+['\"][^'\"]*['\"])?\s*\))",
            r"(?P<link>\[(?P<link_label>[^\]]+)\]\(\s*(?P<link_href><[^>]+>|[^)\s]+)(?:\s+['\"][^'\"]*['\"])?\s*\))",
            r"(?P<ref>\[(?P<ref_label>[^\]]+)\]\[(?P<ref_key>[^\]]*)\])",
            r"(?P<auto><(?P<auto_url>https?://[^<>\s]+|mailto:[^<>\s]+)>)",
            r"(?P<url>(?<![\w])(?:https?://)[^\s<>()]+(?:\([^\s<>()]*\)[^\s<>()]*)*)",
            r"(?P<strong>\*\*(?P<strong_a>\S(?:.*?\S)?)\*\*|(?<![\w])__(?P<strong_b>\S(?:.*?\S)?)__(?![\w]))",
            r"(?P<em>(?<!\*)\*(?!\*)(?P<em_a>[^*\n]+?)(?<!\*)\*(?!\*)|(?<![\w_])_(?!_)(?P<em_b>[^_\n]+?)(?<!_)_(?![\w_]))",
            r"(?P<del>~~(?P<del_text>\S(?:.*?\S)?)~~)",
        ]
    ),
    flags=re.DOTALL,
)
_CODE_SPAN_RE = re.compile(r"(`+)((?:(?!\1)[\s\S])+?)\1(?!`)")


def _clean_href(raw: str) -> str:
    href = raw.strip()
    if href.startswith("<") and href.endswith(">"):
        href = href[1:-1]
    return href


def _link_html(label_html: str, href: str, rewrite: LinkRewriter) -> str:
    target = html.escape(rewrite(href, False), quote=True)
    extra = ' rel="noopener noreferrer"' if target.startswith(("http://", "https://")) else ""
    return f'<a href="{target}"{extra}>{label_html}</a>'


def _render_inlines(
    text:        str,
    *,
    rewrite:     LinkRewriter,
    refs:        dict[str, str],
    allow_links: bool = True,
) -> str:
    """Render inline Markdown in a single paragraph fragment."""
    code_spans: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        inner = match.group(2).replace("\n", " ")
        if inner.startswith(" ") and inner.endswith(" ") and inner.strip(" "):
            inner = inner[1:-1]
        code_spans.append(f"<code>{html.escape(inner, quote=False)}</code>")
        return f"\x00C{len(code_spans) - 1}\x00"

    working = _CODE_SPAN_RE.sub(_stash_code, text)
    out: list[str] = []
    pos = 0
    for match in _INLINE_RE.finditer(working):
        out.append(html.escape(working[pos:match.start()], quote=False))
        pos = match.end()
        gd = match.groupdict()
        kind = match.lastgroup
        # lastgroup is the outer group name for named alternatives; for
        # alternatives whose inner groups are named it is the innermost group.
        # Match on whichever key is populated instead.
        if gd["img"] is not None:
            alt  = _plain_text(gd["img_alt"])
            href = _clean_href(gd["img_src"])
            target = html.escape(rewrite(href, True), quote=True)
            out.append(f'<img src="{target}" alt="{html.escape(alt, quote=True)}">')
        elif gd["link"] is not None:
            label = _render_inlines(
                gd["link_label"], rewrite=rewrite, refs=refs, allow_links=False
            )
            out.append(_link_html(label, _clean_href(gd["link_href"]), rewrite))
        elif gd["ref"] is not None:
            key = (gd["ref_key"] or gd["ref_label"]).strip().lower()
            if allow_links and key in refs:
                label = _render_inlines(
                    gd["ref_label"], rewrite=rewrite, refs=refs, allow_links=False
                )
                out.append(_link_html(label, refs[key], rewrite))
            else:
                out.append(html.escape(gd["ref"], quote=False))
        elif gd["auto"] is not None:
            url = gd["auto_url"]
            label = url[len("mailto:"):] if url.startswith("mailto:") else url
            target = html.escape(rewrite(url, False), quote=True)
            out.append(f'<a href="{target}" rel="noopener noreferrer">{html.escape(label, quote=False)}</a>')
        elif gd["url"] is not None:
            url = gd["url"]
            # Trim trailing punctuation that is almost never part of the URL.
            trail = ""
            while url and url[-1] in ".,;:!?'\"":
                trail = url[-1] + trail
                url = url[:-1]
            out.append(_link_html(html.escape(url, quote=False), url, rewrite) + html.escape(trail, quote=False))
        elif gd["strong"] is not None:
            inner = gd["strong_a"] if gd["strong_a"] is not None else gd["strong_b"]
            out.append(f"<strong>{_render_inlines(inner, rewrite=rewrite, refs=refs, allow_links=allow_links)}</strong>")
        elif gd["em"] is not None:
            inner = gd["em_a"] if gd["em_a"] is not None else gd["em_b"]
            out.append(f"<em>{_render_inlines(inner, rewrite=rewrite, refs=refs, allow_links=allow_links)}</em>")
        elif gd["del"] is not None:
            out.append(f"<del>{_render_inlines(gd['del_text'], rewrite=rewrite, refs=refs, allow_links=allow_links)}</del>")
        else:  # pragma: no cover - defensive fallback
            out.append(html.escape(match.group(0), quote=False))
        del kind
    out.append(html.escape(working[pos:], quote=False))
    rendered = "".join(out)

    while "\x00C" in rendered:
        def _restore(m: re.Match[str]) -> str:
            idx = int(m.group(1))
            if 0 <= idx < len(code_spans):
                return code_spans[idx]
            return m.group(0)  # belongs to an outer render pass

        updated = re.sub(r"\x00C(\d+)\x00", _restore, rendered)
        if updated == rendered:  # pragma: no cover - defensive loop guard
            break
        rendered = updated
    return rendered


def _inline_lines(
    lines:   list[str],
    *,
    rewrite: LinkRewriter,
    refs:    dict[str, str],
) -> str:
    """Join paragraph/list lines, honoring two-space hard line breaks."""
    parts: list[str] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        hard = line.endswith("  ") and index < len(lines) - 1
        rendered = _render_inlines(stripped, rewrite=rewrite, refs=refs)
        parts.append(rendered + ("<br>" if hard else ""))
    return "\n".join(parts)


def _collect_list(
    lines:     list[str],
    start:     int,
    rewrite:   LinkRewriter,
    refs:      dict[str, str],
    used_ids:  set[str],
    id_prefix: str = "",
) -> tuple[str, int]:
    """Parse one (possibly nested) list starting at ``start``."""
    ordered   = bool(_OL_RE.match(lines[start]))
    item_re   = _OL_RE if ordered else _UL_RE
    first     = item_re.match(lines[start])
    assert first is not None
    base_indent = len(first.group(1).expandtabs(4))

    raw_items: list[tuple[list[str], bool]] = []
    had_blank_between = False
    index = start
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            nxt = index + 1
            while nxt < len(lines) and not lines[nxt].strip():
                nxt += 1
            if nxt < len(lines):
                nm = item_re.match(lines[nxt])
                if nm and len(nm.group(1).expandtabs(4)) == base_indent:
                    had_blank_between = True
                    index = nxt
                    continue
            break

        match = item_re.match(line)
        indent = len(line) - len(line.lstrip(" "))
        if not match or len(match.group(1).expandtabs(4)) != base_indent or indent != base_indent:
            break

        prefix = re.match(r"^([ \t]*)(?:\d{1,9}[.)]|[-*+])[ \t]+", line)
        assert prefix is not None
        content_col = prefix.end()
        # CommonMark caps the marker offset at 4 spaces.
        if content_col - base_indent > 5:
            content_col = base_indent + 2

        item_lines: list[str] = [line[content_col:]]
        item_had_blank = False
        index += 1
        while index < len(lines):
            current = lines[index]
            if not current.strip():
                nxt = index + 1
                while nxt < len(lines) and not lines[nxt].strip():
                    nxt += 1
                if nxt < len(lines):
                    nxt_line = lines[nxt]
                    nxt_ind = len(nxt_line) - len(nxt_line.lstrip(" "))
                    nm = item_re.match(nxt_line)
                    if nxt_ind >= content_col:
                        item_lines.append("")
                        item_had_blank = True
                        index += 1
                        continue
                    if nm and len(nm.group(1).expandtabs(4)) == base_indent:
                        break
                break

            cur_ind = len(current) - len(current.lstrip(" "))
            if cur_ind >= content_col:
                item_lines.append(current[content_col:])
                index += 1
                continue
            cm = _UL_RE.match(current) or _OL_RE.match(current)
            if cm and cur_ind >= base_indent:
                # Nested list indented 2-3 spaces relative to item start.
                if cur_ind > base_indent and not (item_re.match(current) and cur_ind == base_indent):
                    item_lines.append(current)
                    index += 1
                    continue
                break
            # Lazy paragraph continuation (not a new block, previous line non-blank).
            if item_lines and item_lines[-1].strip() and not _is_block_start(lines, index):
                item_lines.append(current.strip())
                index += 1
                continue
            break

        raw_items.append((item_lines, item_had_blank))

    loose = had_blank_between or any(had for _, had in raw_items)
    items_html: list[str] = []
    for item_lines, _ in raw_items:
        inner = _render_blocks(
            item_lines,
            rewrite=rewrite,
            refs=refs,
            used_ids=used_ids,
            headings=None,
            tight=not loose,
            id_prefix=id_prefix,
        )
        items_html.append(f"<li>{inner}</li>")

    tag = "ol" if ordered else "ul"
    start_attr = ""
    if ordered:
        first_num = int(first.group(2))
        if first_num != 1:
            start_attr = f' start="{first_num}"'
    return f"<{tag}{start_attr}>" + "".join(items_html) + f"</{tag}>", index


def _render_blocks(
    lines:    list[str],
    *,
    rewrite:  LinkRewriter,
    refs:     dict[str, str],
    used_ids: set[str],
    headings: list[Heading] | None,
    tight:    bool = False,
    id_prefix: str = "",
) -> str:
    out: list[str] = []
    index = 0

    def register_id(base: str) -> str:
        candidate = id_prefix + base
        counter = 1
        while candidate in used_ids:
            candidate = f"{id_prefix}{base}-{counter}"
            counter += 1
        used_ids.add(candidate)
        return candidate

    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue

        if _COMMENT_OPEN.match(line):
            while index < len(lines) and "-->" not in lines[index]:
                index += 1
            index += 1
            continue

        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            char = marker[0]
            length = len(marker)
            info = fence.group(2).strip().split()
            lang = info[0].lower() if info else ""
            body: list[str] = []
            index += 1
            while index < len(lines):
                stripped = lines[index].lstrip()
                if stripped.startswith(char * length) and stripped.strip(char) == "":
                    index += 1
                    break
                body.append(lines[index])
                index += 1
            code = html.escape("\n".join(body), quote=False)
            cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
            out.append(f"<pre><code{cls}>{code}</code></pre>")
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            raw_text = re.sub(r"[ \t]+#+$", "", heading.group(2))
            plain = _plain_text(raw_text)
            anchor = register_id(slugify(plain))
            inline = _render_inlines(raw_text, rewrite=rewrite, refs=refs)
            if headings is not None:
                headings.append(Heading(level=level, text=plain, id=anchor))
            escaped_id = html.escape(anchor, quote=True)
            out.append(
                f'<h{level} id="{escaped_id}">'
                f'{inline}<a class="anchor-link" href="#{escaped_id}" aria-label="Link to section">#</a></h{level}>'
            )
            index += 1
            continue

        if _HR_RE.match(line):
            out.append("<hr>")
            index += 1
            continue

        quote = _QUOTE_RE.match(line)
        if quote:
            inner_lines: list[str] = []
            while index < len(lines):
                m = _QUOTE_RE.match(lines[index])
                if m:
                    inner_lines.append(m.group(1))
                    index += 1
                elif lines[index].strip() and inner_lines and inner_lines[-1] != "" and not _is_block_start(lines, index):
                    inner_lines.append(lines[index])
                    index += 1
                else:
                    break
            inner_html = _render_blocks(
                inner_lines, rewrite=rewrite, refs=refs, used_ids=used_ids, headings=None,
                id_prefix=id_prefix,
            )
            out.append(f"<blockquote>{inner_html}</blockquote>")
            continue

        if _is_table_start(lines, index):
            headers = _split_table_row(lines[index])
            aligns  = _table_aligns(lines[index + 1], len(headers))
            index += 2
            rows: list[list[str]] = []
            while (
                index < len(lines)
                and lines[index].strip()
                and "|" in lines[index]
                and not _HEADING_RE.match(lines[index])
                and not _FENCE_RE.match(lines[index])
                and not _QUOTE_RE.match(lines[index])
                and not _UL_RE.match(lines[index])
                and not _OL_RE.match(lines[index])
            ):
                cells = _split_table_row(lines[index])
                rows.append(cells[: len(headers)] + [""] * max(0, len(headers) - len(cells)))
                index += 1

            def _align_attr(align: str | None) -> str:
                return f' style="text-align: {align}"' if align else ""

            thead = "<thead><tr>" + "".join(
                f"<th{_align_attr(aligns[i])}>{_render_inlines(h, rewrite=rewrite, refs=refs)}</th>"
                for i, h in enumerate(headers)
            ) + "</tr></thead>"
            tbody_rows = [
                "<tr>" + "".join(
                    f"<td{_align_attr(aligns[i])}>{_render_inlines(c, rewrite=rewrite, refs=refs)}</td>"
                    for i, c in enumerate(row)
                ) + "</tr>"
                for row in rows
            ]
            tbody = "<tbody>" + "".join(tbody_rows) + "</tbody>" if tbody_rows else ""
            out.append(f'<div class="table-wrap"><table>{thead}{tbody}</table></div>')
            continue

        if _UL_RE.match(line) or _OL_RE.match(line):
            list_html, index = _collect_list(lines, index, rewrite, refs, used_ids, id_prefix)
            out.append(list_html)
            continue

        if line.startswith("    "):
            code_lines: list[str] = []
            while index < len(lines) and (lines[index].startswith("    ") or not lines[index].strip()):
                if not lines[index].strip():
                    nxt = index + 1
                    while nxt < len(lines) and not lines[nxt].strip():
                        nxt += 1
                    if nxt < len(lines) and lines[nxt].startswith("    "):
                        code_lines.append("")
                        index += 1
                        continue
                    break
                code_lines.append(lines[index][4:])
                index += 1
            code = html.escape("\n".join(code_lines), quote=False)
            out.append(f"<pre><code>{code}</code></pre>")
            continue

        para: list[str] = [line]
        index += 1
        while index < len(lines) and lines[index].strip() and not _is_block_start(lines, index):
            para.append(lines[index])
            index += 1
        inline_html = _inline_lines(para, rewrite=rewrite, refs=refs)
        out.append(inline_html if tight else f"<p>{inline_html}</p>")
    return "\n".join(out)


def render_markdown(
    text:              str,
    *,
    link_rewriter:     LinkRewriter | None = None,
    heading_id_prefix: str = "",
) -> Rendered:
    """Convert Markdown ``text`` to HTML plus a list of rendered headings."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = normalized.split("\n")

    refs: dict[str, str] = {}
    kept: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for raw in raw_lines:
        fence = _FENCE_RE.match(raw)
        if fence:
            marker = fence.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not fence.group(2).strip():
                fence_char = None
                fence_len = 0
            kept.append(raw)
            continue
        if fence_char is None:
            ref = _REF_DEF_RE.match(raw)
            if ref:
                key = ref.group(1).strip().lower()
                refs.setdefault(key, _clean_href(ref.group(2)))
                continue
        kept.append(raw)

    rewrite: LinkRewriter = link_rewriter or (lambda href, _is_image: href)
    headings: list[Heading] = []
    used_ids: set[str] = set()
    body = _render_blocks(
        kept,
        rewrite=rewrite,
        refs=refs,
        used_ids=used_ids,
        headings=headings,
        id_prefix=heading_id_prefix,
    )
    return Rendered(html=body, headings=tuple(headings))
