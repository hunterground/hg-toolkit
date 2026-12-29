from __future__ import annotations

import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from hg.docsite.markdown import render_markdown, slugify
from hg.docsite.site import build_site, export_docs, find_docs_dir, load_docs, serve_docs
from hg.errors import ToolError
from hg.cli.main import main as cli_main


def _write(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def _sample_docs(root: Path) -> Path:
    docs = root / "docs"
    _write(docs / "index.md", """---
title: Home
description: Home page.
order: 10
---

# Home

See [Guide](guide.md) and [Guide section](guide.md#details).
""")
    _write(docs / "guide.md", """---
title: Guide
description: Guide page.
order: 20
---

# Guide

## Details

A [broken](missing.md) link is bad in strict mode.
""")
    _write(docs / "assets" / "note.txt", "hello asset\n")
    return docs


def test_markdown_renderer_slug_and_heading_ids():
    assert slugify("Hello, World!") == "hello-world"
    rendered = render_markdown("""# Title

## My Heading

Paragraph with `code` and [link](other.md#my-heading).

```sh
echo hi
```
""")
    assert 'id="my-heading"' in rendered.html
    assert 'My Heading' in rendered.html
    assert '<code class="language-sh">echo hi' in rendered.html
    assert [h.id for h in rendered.headings] == ["title", "my-heading"]


def test_export_site_and_single_rewrite_links(tmp_path: Path):
    docs = _sample_docs(tmp_path)
    # remove broken link for successful export
    _write(docs / "guide.md", """---
title: Guide
description: Guide page.
order: 20
---

# Guide

## Details

Back [home](index.md).
""")
    site_out = tmp_path / "site"
    report = export_docs(output=site_out, source=docs)
    assert report.mode == "site"
    index = (site_out / "index.html").read_text(encoding="utf-8")
    assert 'href="guide.html"' in index
    assert 'href="guide.html#details"' in index
    assert (site_out / "assets" / "style.css").is_file()
    assert (site_out / "assets" / "site.js").is_file()
    assert (site_out / "assets" / "search-data.js").is_file()

    single = tmp_path / "one.html"
    report2 = export_docs(output=single, source=docs, single_file=True)
    assert report2.mode == "single"
    html = single.read_text(encoding="utf-8")
    assert '#page-guide' in html
    assert 'id="guide--details"' in html or 'details' in html
    assert '<noscript>' in html


def test_export_strict_fails_on_broken_links(tmp_path: Path):
    docs = _sample_docs(tmp_path)
    with pytest.raises(ToolError) as ei:
        export_docs(output=tmp_path / "site", source=docs, strict=True)
    assert "broken internal link" in str(ei.value)


def test_docs_cli_happy_and_error_paths(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    docs = _sample_docs(tmp_path)
    # make docs valid
    _write(docs / "guide.md", """---
title: Guide
description: Guide page.
order: 20
---

# Guide

## Details

Ok.
""")
    cli_main(["docs", "list", "--source", str(docs), "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["slug"] == "index"

    cli_main(["docs", "show", "guide", "--source", str(docs)])
    out = capsys.readouterr().out
    assert "# Guide" in out

    with pytest.raises(SystemExit) as ei:
        cli_main(["docs", "show", "nope", "--source", str(docs)])
    assert ei.value.code == 1
    err = capsys.readouterr().err
    assert "unknown documentation page" in err

    out = tmp_path / "exported"
    cli_main(["docs", "export", "--source", str(docs), "-o", str(out), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "site"
    assert (out / "index.html").is_file()


def test_find_docs_dir_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    docs = tmp_path / "mydocs"
    _write(docs / "index.md", "---\ntitle: Home\n---\n\n# Home\n")
    # explicit source wins
    assert find_docs_dir(docs) == docs.resolve()

    # missing explicit source errors
    with pytest.raises(ToolError):
        find_docs_dir(tmp_path / "missing")

    # no explicit source: fallback can locate repo/bundled docs when running in checkout
    found = find_docs_dir(None)
    assert (found / "index.md").is_file()


def test_serve_docs_live_rebuild_and_404(tmp_path: Path):
    docs = _sample_docs(tmp_path)
    _write(docs / "guide.md", """---
title: Guide
description: Guide page.
order: 20
---

# Guide

## Details

v1
""")
    ready = {}
    def on_ready(url: str) -> None:
        ready['url'] = url
    t = threading.Thread(target=serve_docs, kwargs={
        'source': docs,
        'host': '127.0.0.1',
        'port': 0,
        'site_title': 'Test Docs',
        'open_browser': False,
        'on_ready': on_ready,
    }, daemon=True)
    t.start()
    for _ in range(100):
        if 'url' in ready:
            break
        threading.Event().wait(0.05)
    assert 'url' in ready
    host, port = ready['url'].replace('http://','').rstrip('/').split(':')
    conn = HTTPConnection(host, int(port))
    conn.request('GET', '/guide.html')
    resp = conn.getresponse()
    body = resp.read().decode('utf-8')
    assert resp.status == 200
    assert 'v1' in body
    assert resp.getheader('Cache-Control') == 'no-store'
    conn.close()

    # change source and verify live rebuild
    _write(docs / "guide.md", """---
title: Guide
description: Guide page.
order: 20
---

# Guide

## Details

v2
""")
    conn = HTTPConnection(host, int(port))
    conn.request('GET', '/guide.html')
    resp = conn.getresponse()
    body = resp.read().decode('utf-8')
    assert resp.status == 200
    assert 'v2' in body
    conn.close()

    conn = HTTPConnection(host, int(port))
    conn.request('GET', '/nope.html')
    resp = conn.getresponse()
    resp.read()
    assert resp.status == 404
    conn.close()
