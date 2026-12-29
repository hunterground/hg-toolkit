"""Stylesheet and browser script for exported documentation pages.

Everything is inlined or written as local static assets. There are no CDN
requests, web fonts, or analytics scripts, so an exported site works offline,
behind a corporate proxy, or from ``file://``.
"""

SITE_CSS = r"""
:root {
  --bg: #ffffff;
  --bg-soft: #f6f8fa;
  --bg-code: #f6f8fa;
  --border: #d8dee4;
  --text: #1f2328;
  --text-muted: #59636e;
  --accent: #0b6e4f;
  --accent-soft: rgba(11, 110, 79, 0.1);
  --link: #0969da;
  --sidebar-w: 272px;
  --toc-w: 228px;
  --topbar-h: 56px;
  --content-max: 880px;
  color-scheme: light;
}
[data-theme="dark"] {
  --bg: #0d1117;
  --bg-soft: #161b22;
  --bg-code: #161b22;
  --border: #30363d;
  --text: #e6edf3;
  --text-muted: #8d96a0;
  --accent: #3fb984;
  --accent-soft: rgba(63, 185, 132, 0.14);
  --link: #58a6ff;
  color-scheme: dark;
}
@media (prefers-color-scheme: dark) {
  html:not([data-theme="light"]) {
    --bg: #0d1117;
    --bg-soft: #161b22;
    --bg-code: #161b22;
    --border: #30363d;
    --text: #e6edf3;
    --text-muted: #8d96a0;
    --accent: #3fb984;
    --accent-soft: rgba(63, 185, 132, 0.14);
    --link: #58a6ff;
    color-scheme: dark;
  }
}
* { box-sizing: border-box; }
html { scroll-padding-top: calc(var(--topbar-h) + 16px); }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
  font-size: 15.5px;
  line-height: 1.65;
  color: var(--text);
  background: var(--bg);
  -webkit-font-smoothing: antialiased;
}
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }

.topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  height: var(--topbar-h);
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 0 20px;
  background: var(--bg);
  border-bottom: 1px solid var(--border);
}
.brand {
  font-weight: 650;
  font-size: 15px;
  color: var(--text);
  white-space: nowrap;
}
.brand:hover { text-decoration: none; color: var(--accent); }
.brand-badge {
  display: inline-block;
  margin-left: 8px;
  padding: 1px 7px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--accent);
  background: var(--accent-soft);
  border-radius: 999px;
  vertical-align: middle;
}
.topbar-spacer { flex: 1; }
.topbar-actions { display: flex; align-items: center; gap: 8px; position: relative; }
.search-box { position: relative; }
.search-box input {
  width: 230px;
  padding: 6px 10px 6px 30px;
  font-size: 13.5px;
  color: var(--text);
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 6px;
  outline: none;
}
.search-box input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.search-box::before {
  content: "⌕";
  position: absolute;
  left: 10px;
  top: 4px;
  font-size: 16px;
  color: var(--text-muted);
  pointer-events: none;
}
.search-results {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  width: min(420px, 90vw);
  max-height: 65vh;
  overflow-y: auto;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.14);
  display: none;
  z-index: 50;
}
.search-results.open { display: block; }
.search-results a {
  display: block;
  padding: 9px 12px;
  border-bottom: 1px solid var(--border);
  color: var(--text);
}
.search-results a:last-child { border-bottom: none; }
.search-results a:hover, .search-results a.active { background: var(--accent-soft); text-decoration: none; }
.search-results .sr-title { font-weight: 600; font-size: 14px; color: var(--accent); }
.search-results .sr-snippet {
  display: block;
  font-size: 12.5px;
  color: var(--text-muted);
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.btn-icon, .nav-toggle {
  background: var(--bg-soft);
  border: 1px solid var(--border);
  color: var(--text);
  border-radius: 6px;
  padding: 5px 10px;
  font-size: 13px;
  cursor: pointer;
  line-height: 1.4;
}
.btn-icon:hover, .nav-toggle:hover { border-color: var(--accent); }
.nav-toggle { display: none; }

.layout {
  display: grid;
  grid-template-columns: var(--sidebar-w) minmax(0, 1fr) var(--toc-w);
  max-width: calc(var(--sidebar-w) + var(--content-max) + var(--toc-w) + 80px);
  margin: 0 auto;
  gap: 32px;
  padding: 0 24px;
}
.sidebar {
  position: sticky;
  top: var(--topbar-h);
  height: calc(100vh - var(--topbar-h));
  overflow-y: auto;
  padding: 22px 8px 40px 0;
  border-right: 1px solid var(--border);
  font-size: 14px;
}
.nav-group { margin-bottom: 18px; }
.nav-group-title {
  padding: 4px 12px 6px;
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}
.nav-list { list-style: none; margin: 0; padding: 0; }
.nav-list a {
  display: block;
  padding: 5px 12px;
  color: var(--text);
  border-radius: 6px;
  line-height: 1.4;
}
.nav-list a:hover { background: var(--bg-soft); text-decoration: none; }
.nav-list a.active {
  color: var(--accent);
  background: var(--accent-soft);
  font-weight: 600;
}

.content {
  min-width: 0;
  max-width: var(--content-max);
  padding: 28px 0 72px;
}
.doc h1 {
  font-size: 2rem;
  line-height: 1.25;
  margin: 0 0 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
  letter-spacing: -0.02em;
}
.doc h2 {
  font-size: 1.45rem;
  line-height: 1.3;
  margin: 2em 0 0.6em;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
  scroll-margin-top: calc(var(--topbar-h) + 16px);
}
.doc h3 { font-size: 1.18rem; margin: 1.7em 0 0.5em; scroll-margin-top: calc(var(--topbar-h) + 16px); }
.doc h4, .doc h5, .doc h6 { margin: 1.4em 0 0.4em; scroll-margin-top: calc(var(--topbar-h) + 16px); }
.anchor-link {
  margin-left: 8px;
  opacity: 0;
  font-weight: 400;
  font-size: 0.85em;
  color: var(--accent);
}
h1:hover .anchor-link, h2:hover .anchor-link, h3:hover .anchor-link,
h4:hover .anchor-link, h5:hover .anchor-link, h6:hover .anchor-link { opacity: 1; }
.anchor-link:hover { text-decoration: none; opacity: 1; }

.doc p, .doc ul, .doc ol { margin: 0 0 14px; }
.doc li { margin: 3px 0; }
.doc li > ul, .doc li > ol { margin-top: 4px; margin-bottom: 4px; }
.doc blockquote {
  margin: 0 0 16px;
  padding: 10px 16px;
  border-left: 4px solid var(--accent);
  background: var(--accent-soft);
  border-radius: 0 6px 6px 0;
  color: var(--text);
}
.doc blockquote > :last-child { margin-bottom: 0; }
.doc hr { border: none; border-top: 1px solid var(--border); margin: 28px 0; }

code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 0.88em;
  background: var(--bg-code);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 0.12em 0.35em;
}
pre {
  position: relative;
  background: var(--bg-code);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px 16px;
  overflow-x: auto;
  margin: 0 0 18px;
  line-height: 1.55;
}
pre code {
  background: none;
  border: none;
  padding: 0;
  font-size: 13px;
}
.copy-btn {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 3px 8px;
  font-size: 11.5px;
  background: var(--bg);
  color: var(--text-muted);
  border: 1px solid var(--border);
  border-radius: 5px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.12s;
}
pre:hover .copy-btn { opacity: 1; }
.copy-btn:focus { opacity: 1; }

.table-wrap { overflow-x: auto; margin: 0 0 18px; border: 1px solid var(--border); border-radius: 8px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { padding: 8px 12px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }
th { background: var(--bg-soft); font-weight: 600; white-space: nowrap; }
tr:last-child td { border-bottom: none; }
tbody tr:nth-child(even) { background: var(--bg-soft); }
img { max-width: 100%; height: auto; }
kbd {
  font-family: ui-monospace, monospace;
  font-size: 12px;
  padding: 1px 5px;
  border: 1px solid var(--border);
  border-bottom-width: 2px;
  border-radius: 4px;
  background: var(--bg-soft);
}

.toc {
  position: sticky;
  top: var(--topbar-h);
  height: calc(100vh - var(--topbar-h));
  overflow-y: auto;
  padding: 30px 0 40px;
  font-size: 13px;
  border-left: 1px solid var(--border);
  padding-left: 16px;
}
.toc-title {
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
  margin-bottom: 8px;
}
.toc ul { list-style: none; margin: 0; padding: 0; }
.toc li { margin: 4px 0; }
.toc a { color: var(--text-muted); display: block; line-height: 1.4; }
.toc a:hover { color: var(--accent); text-decoration: none; }
.toc .toc-h3 { padding-left: 14px; font-size: 12.5px; }

.pager {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 48px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}
.pager a {
  flex: 1;
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--accent);
  font-weight: 600;
  font-size: 14px;
}
.pager a:hover { text-decoration: none; border-color: var(--accent); background: var(--accent-soft); }
.pager a.next { text-align: right; }
.pager .pager-label { display: block; font-size: 11.5px; font-weight: 500; color: var(--text-muted); text-transform: uppercase; }

.doc-page { display: none; }
.doc-page.active { display: block; }
footer.site-footer {
  padding: 18px 24px 28px;
  border-top: 1px solid var(--border);
  color: var(--text-muted);
  font-size: 13px;
  text-align: center;
}

@media (max-width: 1180px) {
  .layout { grid-template-columns: var(--sidebar-w) minmax(0, 1fr); }
  .toc { display: none; }
}
@media (max-width: 820px) {
  .layout { grid-template-columns: minmax(0, 1fr); padding: 0 16px; gap: 0; }
  .nav-toggle { display: inline-block; }
  .sidebar {
    position: fixed;
    left: 0;
    top: var(--topbar-h);
    width: min(300px, 85vw);
    background: var(--bg);
    z-index: 25;
    padding-left: 14px;
    transform: translateX(-105%);
    transition: transform 0.15s ease-out;
  }
  .sidebar.open { transform: translateX(0); }
  .search-box input { width: 140px; }
  .brand-badge { display: none; }
}
@media print {
  .topbar, .sidebar, .toc, .pager, .copy-btn { display: none !important; }
  .layout { display: block; max-width: none; padding: 0; }
  .doc-page { display: block !important; page-break-after: always; }
  a { color: inherit; }
}
"""

SITE_JS = r"""
(function () {
  "use strict";

  function safeStorageGet(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function safeStorageSet(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* ignore */ }
  }

  // Theme toggle
  var saved = safeStorageGet("hg-docs-theme");
  if (saved === "light" || saved === "dark") {
    document.documentElement.setAttribute("data-theme", saved);
  }
  var themeBtn = document.getElementById("theme-toggle");
  function currentTheme() {
    var explicit = document.documentElement.getAttribute("data-theme");
    if (explicit === "light" || explicit === "dark") return explicit;
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
    return "light";
  }
  function renderThemeBtn() {
    if (themeBtn) themeBtn.textContent = currentTheme() === "dark" ? "☀ Light" : "☾ Dark";
  }
  if (themeBtn) {
    renderThemeBtn();
    themeBtn.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      safeStorageSet("hg-docs-theme", next);
      renderThemeBtn();
    });
  }

  // Mobile sidebar toggle
  var navToggle = document.querySelector(".nav-toggle");
  var sidebar = document.querySelector(".sidebar");
  if (navToggle && sidebar) {
    navToggle.addEventListener("click", function () {
      sidebar.classList.toggle("open");
    });
    sidebar.addEventListener("click", function (ev) {
      if (ev.target && ev.target.tagName === "A") sidebar.classList.remove("open");
    });
  }

  // Copy buttons on code blocks
  var pres = document.querySelectorAll("pre");
  Array.prototype.forEach.call(pres, function (pre) {
    if (pre.querySelector(".copy-btn")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "copy-btn";
    btn.textContent = "Copy";
    btn.addEventListener("click", function () {
      var codeEl = pre.querySelector("code");
      var text = (codeEl || pre).textContent || "";
      function done() {
        btn.textContent = "Copied!";
        window.setTimeout(function () { btn.textContent = "Copy"; }, 1400);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      } else {
        var ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); done(); } catch (e) {}
        document.body.removeChild(ta);
      }
    });
    pre.appendChild(btn);
  });

  // Single-file page router: every .doc-page has an id="page-...". Links to
  // headings (#<key>--<slug>) or pages (#page-<key>) activate the right page.
  var pages = document.querySelectorAll(".doc-page");
  var isSingle = pages.length > 0;
  function showArticle(targetArticle, headingId) {
    Array.prototype.forEach.call(pages, function (p) {
      p.classList.toggle("active", p === targetArticle);
    });
    var links = document.querySelectorAll(".nav-list a[data-page]");
    Array.prototype.forEach.call(links, function (a) {
      a.classList.toggle("active", targetArticle && a.getAttribute("data-page") === targetArticle.id);
    });
    var tocs = document.querySelectorAll(".toc-list[data-page]");
    Array.prototype.forEach.call(tocs, function (t) {
      t.style.display = targetArticle && t.getAttribute("data-page") === targetArticle.id ? "" : "none";
    });
    var pagers = document.querySelectorAll(".pager[data-page]");
    Array.prototype.forEach.call(pagers, function (pg) {
      pg.style.display = targetArticle && pg.getAttribute("data-page") === targetArticle.id ? "" : "none";
    });
    if (headingId) {
      var el = document.getElementById(headingId);
      if (el) {
        window.setTimeout(function () { el.scrollIntoView({ block: "start" }); }, 0);
        return;
      }
    } else if (targetArticle) {
      window.scrollTo(0, 0);
    }
  }
  function routeFromHash() {
    var raw = window.location.hash ? window.location.hash.slice(1) : "";
    if (!raw) {
      var first = pages[0];
      if (first) showArticle(first, null);
      return;
    }
    var target = null;
    if (raw.indexOf("page-") === 0) {
      var byId = document.getElementById(raw);
      if (byId && byId.classList.contains("doc-page")) target = byId;
    }
    if (!target) {
      var el = document.getElementById(raw);
      if (el) {
        var node = el;
        while (node && !(node.classList && node.classList.contains("doc-page"))) node = node.parentNode;
        if (node) target = node;
        showArticle(target, raw);
        return;
      }
    }
    if (target) showArticle(target, null);
  }
  if (isSingle) {
    window.addEventListener("hashchange", routeFromHash);
    document.addEventListener("click", function (ev) {
      var node = ev.target;
      while (node && node.tagName !== "A") node = node.parentNode;
      if (!node) return;
      var href = node.getAttribute("href") || "";
      if (href.charAt(0) !== "#") return;
      // Same-hash clicks do not fire hashchange; route explicitly.
      ev.preventDefault();
      if (window.history && window.history.pushState) {
        window.history.pushState(null, "", href);
      } else {
        window.location.hash = href;
      }
      routeFromHash();
    });
    routeFromHash();
  }

  // Instant client-side search over embedded page records.
  var searchInput = document.getElementById("doc-search");
  var resultsBox = document.getElementById("search-results");
  var index = window.HG_SEARCH_INDEX || [];
  function closeResults() {
    if (resultsBox) {
      resultsBox.classList.remove("open");
      resultsBox.innerHTML = "";
    }
  }
  function runSearch(q) {
    if (!resultsBox) return;
    var query = q.trim().toLowerCase();
    if (!query) { closeResults(); return; }
    var terms = query.split(/\s+/);
    var scored = [];
    for (var i = 0; i < index.length; i++) {
      var item = index[i];
      var title = item.title.toLowerCase();
      var hay = item.text.toLowerCase();
      var headings = (item.headings || []).join(" ").toLowerCase();
      var score = 0;
      var ok = true;
      for (var t = 0; t < terms.length; t++) {
        var term = terms[t];
        var th = title.indexOf(term), hh = headings.indexOf(term), bh = hay.indexOf(term);
        if (th < 0 && hh < 0 && bh < 0) { ok = false; break; }
        if (th >= 0) score += 40;
        if (hh >= 0) score += 20;
        if (bh >= 0) score += 5 + Math.max(0, 10 - Math.min(10, bh / 400));
      }
      if (ok) {
        var pos = hay.indexOf(terms[0]);
        var start = Math.max(0, (pos < 0 ? 0 : pos) - 40);
        var snippet = (start > 0 ? "…" : "") + item.text.slice(start, start + 150) + "…";
        scored.push({ item: item, score: score, snippet: snippet });
      }
    }
    scored.sort(function (a, b) { return b.score - a.score; });
    scored = scored.slice(0, 12);
    resultsBox.innerHTML = "";
    if (!scored.length) {
      var empty = document.createElement("div");
      empty.style.padding = "10px 12px";
      empty.style.color = "var(--text-muted)";
      empty.textContent = "No matching pages";
      resultsBox.appendChild(empty);
    } else {
      scored.forEach(function (entry, idx) {
        var a = document.createElement("a");
        a.href = entry.item.url;
        a.className = idx === 0 ? "active" : "";
        var titleEl = document.createElement("span");
        titleEl.className = "sr-title";
        titleEl.textContent = entry.item.title;
        var snipEl = document.createElement("span");
        snipEl.className = "sr-snippet";
        snipEl.textContent = entry.snippet;
        a.appendChild(titleEl);
        a.appendChild(snipEl);
        a.addEventListener("click", function () {
          closeResults();
          if (searchInput) searchInput.value = "";
          if (isSingle) {
            window.setTimeout(function () {
              // Same-page hash may not fire hashchange when hash is unchanged.
              routeFromHash();
            }, 20);
          }
        });
        resultsBox.appendChild(a);
      });
    }
    resultsBox.classList.add("open");
  }
  if (searchInput) {
    searchInput.addEventListener("input", function () { runSearch(searchInput.value); });
    searchInput.addEventListener("focus", function () { runSearch(searchInput.value); });
    searchInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && resultsBox) {
        var first = resultsBox.querySelector("a");
        if (first) { ev.preventDefault(); first.click(); }
      } else if (ev.key === "Escape") {
        closeResults();
        searchInput.blur();
      }
    });
    document.addEventListener("click", function (ev) {
      if (resultsBox && !resultsBox.contains(ev.target) && ev.target !== searchInput) closeResults();
    });
  }
})();
"""
