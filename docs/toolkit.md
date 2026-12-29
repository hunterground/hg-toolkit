---
title: Toolkit and docs
description: Shell completion, docs commands, Markdown/site rules, and how to publish the exported documentation.
order: 70
---

# Toolkit and docs

This page covers `hg`-level utilities: shell completion and the `hg docs` documentation system.

## Shell completion

`hg completion` generates shell completion scripts from the live argparse command tree.

```sh
hg completion bash
hg completion zsh
hg completion fish
```

Setup (add to your shell profile):

```sh
# Bash (~/.bashrc)
eval "$(hg completion bash)"

# Zsh (~/.zshrc)
eval "$(hg completion zsh)"

# Fish (~/.config/fish/config.fish)
hg completion fish | source
```

Notes:

- The hidden `hg __complete` command is the completion backend used by generated scripts; it is not a normal user workflow.
- After upgrading `hg`, restart your shell or re-source the profile so the generated completion matches the installed command tree.

## `hg docs` commands

`hg docs` reads Markdown docs from `docs/` (or a bundled copy inside the installed package) and can print, export, or serve them.

| Command | Purpose |
| --- | --- |
| `hg docs list [--json] [--source DIR]` | List available docs pages (`key`, `title`, `description`, `path`). |
| `hg docs show [page] [--source DIR] [--out FILE]` | Print raw Markdown for a page (default: `index`). |
| `hg docs export [-o DIR] [--single-file] [--source DIR] [--title ...] [--github-base URL] [--strict] [--json]` | Export docs as a static site or a single HTML file. |
| `hg docs serve [--host 127.0.0.1] [--port 8000] [--source DIR] [--title ...] [--github-base URL] [--open]` | Serve docs locally with live rebuild on request. |

### Page keys

`hg docs show` accepts a page key like `index`, `manifest`, or `examples/challenge`. It also accepts `manifest.md` / `manifest.html` style names and normalizes them. A directory key like `examples` resolves to `examples/index` when that page exists.

### Export modes

**Multi-page site (default):**

```sh
hg docs export -o site
```

Writes a browsable static site directory:

- `index.html` and one `<page>.html` per doc
- `assets/style.css`
- `assets/site.js`
- `assets/search-data.js` (`window.HG_SEARCH_INDEX`)
- non-Markdown assets copied from the docs tree

**Single self-contained HTML file:**

```sh
hg docs export --single-file -o hg-docs.html
```

Writes one portable HTML file (inline CSS/JS, local images embedded as `data:` URIs, hash-based page navigation). If `--output` ends with `.html`/`.htm` (and is not an existing directory / trailing-slash path), that exact file is written; otherwise `hg` writes `<output>/index.html`.

Options:

- `--source DIR` — use a specific docs directory (must contain `index.md`).
- `--title` — site/page title.
- `--github-base URL` — base URL used for unresolved relative links that escape the docs root (default points to this repo's `main` branch on GitHub).
- `--strict` — fail export on broken internal links/anchors (and other export warnings).
- `--json` (export) — print export metadata as JSON.

### Serve mode

```sh
hg docs serve
hg docs serve --host 127.0.0.1 --port 8000 --open
```

`hg docs serve` starts a local HTTP server (default `127.0.0.1:8000`). It rebuilds pages from disk on every request (no stale cache), serves `/` as `index.html`, blocks path traversal, and returns a readable 500 page when docs fail to render/load.

`--open` asks the local browser opener to open the URL. The server keeps running until interrupted (Ctrl+C).

## Documentation source and frontmatter

`hg docs` loads `.md` files recursively under the docs root.

- Skips dotfiles/dotdirs and common build/cache dirs (`site`, `dist`, `node_modules`, `.git`, `.hg`, `__pycache__`).
- Each page may begin with YAML frontmatter:

```yaml
---
title: Manifest reference
description: Challenge manifest schema and lint rules.
order: 30
---
```

Supported frontmatter keys used by the renderer:

- `title` (string)
- `description` (string)
- `order` (number; default `100.0`)

Navigation grouping/sorting:

- root-level docs appear in group `Documentation`
- docs in subdirectories appear under a group named from the subdir (for example `examples/` -> `Examples`)
- `index.md` / `<subdir>/index.md` is sorted first inside its group
- then pages sort by `order`, then title (case-insensitive)

The export also builds prev/next navigation from the flattened nav order.

## Markdown support and limitations

The renderer is dependency-free and supports a practical GitHub-flavored subset:

- ATX headings (`#` .. `######`) with generated anchor IDs
- paragraphs, blockquotes, horizontal rules
- fenced code blocks (``` / ~~~) and indented code blocks
- ordered/unordered lists (including nested lists)
- pipe tables with alignment row
- inline code, emphasis, strong, strikethrough
- links, images, autolinks, reference-style links
- Markdown `.md` links rewritten for export targets

Important safety/formatting rules:

- raw HTML is **escaped** (not passed through)
- HTML comments are stripped
- avoid raw HTML in docs; use Markdown
- prefer simple Markdown over complex nested inline constructs
- link/anchor rewriting validates internal targets in `--strict` mode

## Link and asset rewriting

During export, relative links are rewritten for the selected output mode:

- links to docs pages (`*.md`) become `.html` links in site mode or hash links in single-file mode
- in-page `#fragment` links are remapped to page-scoped IDs in single-file mode
- relative assets inside docs (images/files) are copied into site exports; images are embedded as data URIs in single-file export
- links that point outside the docs root are rewritten to a GitHub/base URL when possible

`--strict` export fails on broken internal links/anchors so docs can be validated before publishing.

## Publishing exported docs

The static export (`hg docs export -o site`) can be hosted on any static file host:

- GitHub Pages (publish the `site/` directory)
- Cloudflare Pages / Netlify / S3+CDN / any web server

For a quick handoff, the single-file export (`hg docs export --single-file -o hg-docs.html`) is convenient to attach/share.

Typical local preview:

```sh
hg docs serve --open
```

Typical CI/publish artifact:

```sh
hg docs export -o site --strict
```

## See also

- [CLI reference](cli.md)
- [Getting started](getting-started.md)
- [Troubleshooting](troubleshooting.md)
