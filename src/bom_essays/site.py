"""Static site generator for Book of Mormon primary-source essays."""

from __future__ import annotations

import html
import json
import math
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import urllib.parse

import markdown

from .corpus import REPO_ROOT
from .epub import build_essay_epub

DEFAULT_REPO_URL = "https://github.com/michaelrussell4/bom-essays"
DEFAULT_SITE_ORIGIN = "https://michaelrussell4.github.io"

_ICON_MENU = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/>'
    '<line x1="3" y1="18" x2="21" y2="18"/></svg>'
)
_ICON_SHARE = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/>'
    '<line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>'
)
_ICON_BOOK = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
    '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>'
)

_FAVICON_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#7c2d2b"/>
  <rect x="4" y="4" width="56" height="56" rx="10" fill="none" stroke="#faf8f3" stroke-opacity="0.22" stroke-width="1.5"/>
  <path d="M29.2 45h5.6v11.5l-2.8-2.3-2.8 2.3Z" fill="#d4a762"/>
  <path d="M12 18.5c6.5-2.2 14.5-1.2 20 3.2 5.5-4.4 13.5-5.4 20-3.2V45c-6.5-2.2-14.5-1.2-20 3.2-5.5-4.4-13.5-5.4-20-3.2Z" fill="#faf8f3"/>
  <path d="M32 21.7v26.5" stroke="#7c2d2b" stroke-width="2.2" stroke-linecap="round"/>
  <path d="M17.5 26c3.5-.8 7.5-.4 10.5 1.2M17.5 32c3.5-.8 7.5-.4 10.5 1.2M17.5 38c3.5-.8 7.5-.4 10.5 1.2" stroke="#7c2d2b" stroke-opacity="0.45" stroke-width="1.8" stroke-linecap="round" fill="none"/>
  <path d="M46.5 26c-3.5-.8-7.5-.4-10.5 1.2M46.5 32c-3.5-.8-7.5-.4-10.5 1.2M46.5 38c-3.5-.8-7.5-.4-10.5 1.2" stroke="#7c2d2b" stroke-opacity="0.45" stroke-width="1.8" stroke-linecap="round" fill="none"/>
</svg>
"""

_LEADING_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*(?:\r?\n)+")
_TABLE_RE = re.compile(r"(<table\b[^>]*>.*?</table>)", re.DOTALL | re.IGNORECASE)
_SLUG_NUM_RE = re.compile(r"^(\d+)[-_]")
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class TocItem:
    """Flattened heading entry extracted from rendered essay Markdown."""

    level: int
    id: str
    name: str


@dataclass(frozen=True)
class EssayEntry:
    """Parsed metadata, rendered HTML, and companion paths for a single essay."""

    number: int
    slug: str
    title: str
    subtitle: str
    date: str
    summary: str
    tags: tuple[str, ...]
    word_count: int
    reading_minutes: int
    body_md: str
    body_html: str
    toc_items: tuple[TocItem, ...]
    source_dir: Path


def _normalize_base_url(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        return ""
    return cleaned if cleaned.startswith("/") else f"/{cleaned}"


def _url(base_url: str, path: str) -> str:
    norm_path = path if path.startswith("/") else f"/{path}"
    return f"{base_url}{norm_path}"


def _flatten_toc(tokens: list[dict[str, Any]]) -> list[TocItem]:
    items: list[TocItem] = []
    for tok in tokens:
        level = int(tok.get("level", 2))
        if level in (2, 3):
            items.append(
                TocItem(
                    level=level,
                    id=str(tok.get("id", "")),
                    name=html.unescape(str(tok.get("name", ""))),
                )
            )
        children = tok.get("children") or []
        if children:
            items.extend(_flatten_toc(children))
    return items


def _derive_number(slug: str, fallback: int) -> int:
    match = _SLUG_NUM_RE.match(slug)
    return int(match.group(1)) if match else fallback


def _derive_summary(raw_md: str) -> str:
    for block in raw_md.split("\n\n"):
        stripped = block.strip()
        if not stripped or stripped.startswith(("#", ">", "|", "-", "*", "---")) or re.match(r"^\d+\.", stripped):
            continue
        plain = re.sub(r"[*_`]", "", stripped)
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
        return re.sub(r"\s+", " ", plain).strip()[:280]
    return ""


def load_essays(essays_dir: Path | None = None) -> list[EssayEntry]:
    """Discover and render all essays/*/essay.md files sorted by directory name."""
    root = essays_dir or (REPO_ROOT / "essays")
    if not root.exists():
        return []

    entries: list[EssayEntry] = []
    for idx, essay_path in enumerate(sorted(root.glob("*/essay.md")), start=1):
        folder = essay_path.parent
        slug = folder.name
        raw_md = essay_path.read_text(encoding="utf-8")

        h1_match = _LEADING_H1_RE.match(raw_md)
        fallback_title = h1_match.group(1).strip() if h1_match else slug.replace("-", " ").title()
        body_md = raw_md[h1_match.end() :] if h1_match else raw_md

        meta_path = folder / "meta.json"
        meta: dict[str, Any] = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

        title = str(meta.get("title") or fallback_title)
        subtitle = str(meta.get("subtitle") or "")
        number = int(meta.get("number") or _derive_number(slug, idx))
        date = str(meta.get("date") or "")
        summary = str(meta.get("summary") or _derive_summary(body_md))
        tags = tuple(str(t) for t in meta.get("tags", ()))

        md = markdown.Markdown(
            extensions=["tables", "toc", "fenced_code", "smarty", "sane_lists"],
            extension_configs={"toc": {"toc_depth": "2-3", "permalink": "#"}},
        )
        rendered = md.convert(body_md)
        rendered = _TABLE_RE.sub(r'<div class="table-wrap">\1</div>', rendered)
        toc_items = tuple(_flatten_toc(getattr(md, "toc_tokens", [])))

        plain_words = _TAG_STRIP_RE.sub(" ", rendered).split()
        word_count = len(plain_words)
        reading_minutes = max(1, math.ceil(word_count / 230))

        entries.append(
            EssayEntry(
                number=number,
                slug=slug,
                title=title,
                subtitle=subtitle,
                date=date,
                summary=summary,
                tags=tags,
                word_count=word_count,
                reading_minutes=reading_minutes,
                body_md=body_md,
                body_html=rendered,
                toc_items=toc_items,
                source_dir=folder,
            )
        )

    entries.sort(key=lambda e: (e.number, e.slug))
    return entries


def _all_tags(essays: list[EssayEntry]) -> list[tuple[str, int]]:
    """Return all unique tags with counts sorted alphabetically."""
    counts = Counter(t for e in essays for t in e.tags)
    return sorted(counts.items(), key=lambda kv: (kv[0].lower(), kv[0]))


def _recurring_tags(essays: list[EssayEntry], min_count: int = 2) -> list[tuple[str, int]]:
    """Return (tag, count) pairs appearing in at least min_count essays."""
    counts = Counter(t for e in essays for t in e.tags)
    return sorted(
        ((tag, count) for tag, count in counts.items() if count >= min_count),
        key=lambda kv: (-kv[1], kv[0].lower()),
    )


def _filter_attrs(e: EssayEntry) -> str:
    search_blob = f"{e.number:02d} {e.number} {e.title} {e.subtitle} {e.summary} {' '.join(e.tags)}".lower()
    tags_blob = f"|{'|'.join(t.lower() for t in e.tags)}|"
    return f'data-filter-item data-search="{html.escape(search_blob)}" data-tags="{html.escape(tags_blob)}"'


def _render_filter_bar(essays: list[EssayEntry], noun: str = "essays") -> str:
    total = len(essays)
    pills = [f'<button type="button" class="filter-pill active" data-tag-filter="">All ({total})</button>']
    for tag, count in _recurring_tags(essays):
        pills.append(
            f'<button type="button" class="filter-pill" data-tag-filter="{html.escape(tag.lower())}">{html.escape(tag)} ({count})</button>'
        )
    return f"""<div class="filter-bar">
    <div class="search-row">
      <input type="search" id="essay-search" class="search-input" placeholder="Search essays by title, scripture, or topic..." aria-label="Search essays">
    </div>
    <div class="filter-pills" role="group" aria-label="Filter essays by topic">
      {"".join(pills)}
    </div>
    <p class="filter-count" id="filter-count">Showing {total} of {total} {html.escape(noun)}</p>
  </div>"""


_STYLE_CSS = """\
:root {
  color-scheme: light;
  --bg: #faf8f3;
  --bg-elevated: #f2eee4;
  --bg-notice: #f4ece6;
  --ink: #1b1a18;
  --ink-muted: #5b574f;
  --accent: #7c2d2b;
  --accent-hover: #5e201e;
  --border: #e4dfd3;
  --code-bg: #efeae0;
  --shadow: 0 1px 3px rgba(27, 26, 24, 0.06);
  --font-serif: "Newsreader", Georgia, Cambria, "Times New Roman", serif;
  --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

[data-theme="dark"] {
  color-scheme: dark;
  --bg: #151412;
  --bg-elevated: #1e1c19;
  --bg-notice: #261c1b;
  --ink: #ece7dc;
  --ink-muted: #a9a295;
  --accent: #d47b77;
  --accent-hover: #e69894;
  --border: #2e2b26;
  --code-bg: #24211d;
  --shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
}

*, *::before, *::after { box-sizing: border-box; }

html { scroll-behavior: smooth; overflow-x: clip; }

body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: var(--font-serif);
  font-size: 1.125rem;
  line-height: 1.72;
  overflow-x: clip;
  -webkit-font-smoothing: antialiased;
}

a {
  color: var(--accent);
  text-decoration-thickness: 1px;
  text-underline-offset: 0.18em;
}
a:hover { color: var(--accent-hover); }

.reading-progress {
  position: fixed;
  top: 0;
  left: 0;
  width: 0%;
  height: 3px;
  background: var(--accent);
  z-index: 100;
  transition: width 80ms linear;
}

.site-header {
  border-bottom: 1px solid var(--border);
  background: var(--bg);
  position: sticky;
  top: 0;
  z-index: 50;
}

.header-inner {
  max-width: 1120px;
  margin: 0 auto;
  padding: 0.85rem 1.5rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  position: relative;
}

.brand {
  font-family: var(--font-sans);
  font-weight: 700;
  font-size: 0.95rem;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink);
  text-decoration: none;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 1.15rem;
  flex-shrink: 0;
}

.site-nav {
  display: flex;
  align-items: center;
  gap: 1.15rem;
  font-family: var(--font-sans);
  font-size: 0.9rem;
}

.site-nav a {
  color: var(--ink-muted);
  text-decoration: none;
  font-weight: 500;
  white-space: nowrap;
}
.site-nav a:hover, .site-nav a[aria-current="page"] {
  color: var(--ink);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.theme-btn, .menu-btn {
  font-family: var(--font-sans);
  font-size: 0.82rem;
  font-weight: 500;
  background: var(--bg-elevated);
  color: var(--ink);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.38rem 0.72rem;
  min-height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  cursor: pointer;
  white-space: nowrap;
}
.theme-btn:hover, .menu-btn:hover { border-color: var(--accent); }
.menu-btn { display: none; padding: 0.38rem 0.55rem; }

.container {
  max-width: 1120px;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 4rem;
}

.container-narrow {
  max-width: 760px;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 4rem;
}

.hero {
  margin-bottom: 2.25rem;
  padding-bottom: 1.75rem;
  border-bottom: 1px solid var(--border);
}

.eyebrow {
  font-family: var(--font-sans);
  font-size: 0.78rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  margin: 0 0 0.5rem;
}

.hero h1, .page-title {
  font-family: var(--font-serif);
  font-size: clamp(2rem, 4vw, 2.9rem);
  line-height: 1.15;
  font-weight: 700;
  margin: 0 0 0.75rem;
  letter-spacing: -0.015em;
}

.hero-lead {
  font-size: 1.2rem;
  color: var(--ink-muted);
  max-width: 64ch;
  margin: 0;
}

.ai-notice {
  background: var(--bg-notice);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  border-radius: 6px;
  padding: 1rem 1.25rem;
  margin-bottom: 2.25rem;
  font-family: var(--font-sans);
  font-size: 0.92rem;
  line-height: 1.55;
}
.ai-notice strong { color: var(--ink); }
.ai-notice p { margin: 0; color: var(--ink-muted); }

.essay-list {
  display: grid;
  gap: 1.5rem;
}

.essay-card {
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 1.6rem 1.75rem;
  box-shadow: var(--shadow);
}

.essay-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem 1rem;
  font-family: var(--font-sans);
  font-size: 0.82rem;
  color: var(--ink-muted);
  margin-bottom: 0.6rem;
}

.badge-num {
  background: var(--accent);
  color: #fff;
  font-weight: 700;
  padding: 0.15rem 0.55rem;
  border-radius: 999px;
  font-size: 0.75rem;
  letter-spacing: 0.04em;
}

.essay-card h2 {
  font-family: var(--font-serif);
  font-size: 1.65rem;
  line-height: 1.25;
  margin: 0 0 0.35rem;
}

.essay-card h2 a {
  color: var(--ink);
  text-decoration: none;
}
.essay-card h2 a:hover { color: var(--accent); }

.essay-subtitle {
  font-size: 1.05rem;
  font-style: italic;
  color: var(--ink-muted);
  margin: 0 0 0.85rem;
}

.essay-summary {
  margin: 0 0 1.1rem;
  max-width: 68ch;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-bottom: 1rem;
}

.tag {
  font-family: var(--font-sans);
  font-size: 0.76rem;
  color: var(--ink-muted);
  border: 1px solid var(--border);
  background: var(--bg);
  padding: 0.15rem 0.55rem;
  border-radius: 4px;
}

.tag-btn, .tag-link {
  display: inline-block;
  text-decoration: none;
  cursor: pointer;
  transition: border-color 120ms ease, color 120ms ease, background 120ms ease;
}
.tag-btn:hover, .tag-link:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.quick-index {
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 1.25rem 1.5rem;
  margin-bottom: 2rem;
  box-shadow: var(--shadow);
}
.quick-index-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  margin-bottom: 0.9rem;
}
.quick-index-head h2 {
  font-family: var(--font-sans);
  font-size: 0.85rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
  margin: 0;
}
.quick-index-head a {
  font-family: var(--font-sans);
  font-size: 0.86rem;
  font-weight: 600;
}
.quick-index-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.55rem 1.5rem;
  font-family: var(--font-sans);
  font-size: 0.9rem;
}
.quick-index-list li {
  display: flex;
  align-items: baseline;
  gap: 0.55rem;
  min-width: 0;
}
.quick-index-list a {
  color: var(--ink);
  text-decoration: none;
  font-weight: 500;
  flex: 1 1 auto;
  min-width: 0;
}
.quick-index-list a:hover { color: var(--accent); }
.qi-num {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--accent);
  flex: 0 0 auto;
}
.qi-meta {
  font-size: 0.78rem;
  color: var(--ink-muted);
  flex: 0 0 auto;
}

.filter-bar {
  margin-bottom: 1.5rem;
}
.search-row {
  margin-bottom: 0.75rem;
}
.search-input {
  width: 100%;
  font-family: var(--font-sans);
  font-size: 0.95rem;
  color: var(--ink);
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.6rem 0.9rem;
  outline: none;
}
.search-input:focus {
  border-color: var(--accent);
}
.filter-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-bottom: 0.65rem;
}
.filter-pill {
  font-family: var(--font-sans);
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--ink-muted);
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 0.25rem 0.75rem;
  cursor: pointer;
}
.filter-pill:hover {
  border-color: var(--accent);
  color: var(--ink);
}
.filter-pill.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.filter-count {
  font-family: var(--font-sans);
  font-size: 0.84rem;
  color: var(--ink-muted);
  margin: 0;
}

.empty-state {
  font-family: var(--font-sans);
  font-size: 0.95rem;
  color: var(--ink-muted);
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 1.25rem;
  margin: 1rem 0 0;
}
.link-btn {
  font-family: var(--font-sans);
  font-size: inherit;
  font-weight: 600;
  color: var(--accent);
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  text-decoration: underline;
}

.index-table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--font-sans);
  font-size: 0.9rem;
  line-height: 1.45;
}
.index-table th, .index-table td {
  padding: 0.75rem 0.9rem;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
}
.index-table thead th {
  background: var(--bg-elevated);
  font-weight: 700;
  text-align: left;
  border-bottom: 2px solid var(--border);
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}
.index-table tbody tr:last-child td { border-bottom: none; }
.index-title {
  font-family: var(--font-serif);
  font-size: 1.08rem;
  font-weight: 600;
  color: var(--ink);
  text-decoration: none;
}
.index-title:hover { color: var(--accent); }
.index-sub {
  font-size: 0.82rem;
  color: var(--ink-muted);
  margin-top: 0.2rem;
}
.index-topics {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
}
.index-length {
  white-space: nowrap;
  color: var(--ink-muted);
  font-size: 0.82rem;
}

.topic-directory {
  margin-top: 3rem;
  padding-top: 2rem;
  border-top: 1px solid var(--border);
}
.topic-directory h2 {
  font-family: var(--font-sans);
  font-size: 1.3rem;
  margin: 0 0 1.25rem;
}
.topic-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.25rem;
  margin-bottom: 2rem;
}
.topic-card {
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 1.1rem 1.25rem;
}
.topic-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.65rem;
}
.topic-card h3 {
  font-family: var(--font-sans);
  font-size: 0.98rem;
  margin: 0;
}
.topic-count {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  color: var(--ink-muted);
  background: var(--bg);
  border: 1px solid var(--border);
  padding: 0.1rem 0.45rem;
  border-radius: 999px;
}
.topic-list {
  list-style: none;
  padding: 0;
  margin: 0;
  font-family: var(--font-sans);
  font-size: 0.86rem;
}
.topic-list li {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 0.35rem;
}
.topic-list li:last-child { margin-bottom: 0; }
.topic-list a {
  color: var(--ink);
  text-decoration: none;
}
.topic-list a:hover { color: var(--accent); }

.all-tags-block h3 {
  font-family: var(--font-sans);
  font-size: 0.9rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ink-muted);
  margin: 0 0 0.75rem;
}

[hidden] { display: none !important; }

.card-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem 1.05rem;
  font-family: var(--font-sans);
  font-size: 0.88rem;
  font-weight: 600;
}

.action-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
  margin-top: 1.15rem;
}

.action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.42rem;
  font-family: var(--font-sans);
  font-size: 0.84rem;
  font-weight: 600;
  line-height: 1.2;
  color: var(--ink);
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.5rem 0.85rem;
  min-height: 38px;
  text-decoration: none;
  cursor: pointer;
  transition: border-color 120ms ease, color 120ms ease, background 120ms ease;
}
.action-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.action-btn.is-copied {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}
.action-btn-subtle {
  background: transparent;
  color: var(--ink-muted);
}

.essay-end-actions {
  margin-top: 2.5rem;
  padding: 1.1rem 1.25rem;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem 1rem;
  font-family: var(--font-sans);
  font-size: 0.88rem;
}
.essay-end-actions-label {
  color: var(--ink-muted);
  font-weight: 500;
}
.essay-end-actions .action-bar {
  margin-top: 0;
}

.essay-header, .essay-card, .prose {
  overflow-wrap: break-word;
}
.prose code, .prose a {
  overflow-wrap: anywhere;
}

.essay-header {
  max-width: 78ch;
  margin-bottom: 2rem;
  padding-bottom: 1.75rem;
  border-bottom: 1px solid var(--border);
}

.essay-header .subtitle {
  font-size: 1.28rem;
  font-style: italic;
  color: var(--ink-muted);
  margin: 0 0 1.1rem;
  line-height: 1.45;
}

.essay-layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 3rem;
  align-items: start;
}

.toc-sidebar {
  position: sticky;
  top: 4.5rem;
  max-height: calc(100vh - 6rem);
  overflow-y: auto;
  font-family: var(--font-sans);
  font-size: 0.83rem;
  line-height: 1.45;
  padding-right: 0.75rem;
  border-right: 1px solid var(--border);
  scrollbar-width: thin;
  scrollbar-color: transparent transparent;
}
.toc-sidebar:hover,
.toc-sidebar:focus-within {
  scrollbar-color: var(--border) transparent;
}
.toc-sidebar::-webkit-scrollbar,
.table-wrap::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}
.toc-sidebar::-webkit-scrollbar-track,
.table-wrap::-webkit-scrollbar-track {
  background: transparent;
}
.toc-sidebar::-webkit-scrollbar-thumb {
  background: transparent;
  border-radius: 999px;
}
.toc-sidebar:hover::-webkit-scrollbar-thumb,
.toc-sidebar:focus-within::-webkit-scrollbar-thumb {
  background: var(--border);
}
.toc-sidebar::-webkit-scrollbar-thumb:hover,
.table-wrap::-webkit-scrollbar-thumb:hover {
  background: var(--ink-muted);
}
.table-wrap {
  scrollbar-width: thin;
  scrollbar-color: var(--border) transparent;
}
.table-wrap::-webkit-scrollbar-thumb {
  background: var(--border);
  border-radius: 999px;
}

.toc-title {
  font-size: 0.75rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
  margin: 0 0 0.75rem;
}

.toc-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.toc-list li { margin-bottom: 0.45rem; }
.toc-list li.toc-h3 { padding-left: 0.85rem; font-size: 0.79rem; }

.toc-list a {
  color: var(--ink-muted);
  text-decoration: none;
  display: block;
}
.toc-list a:hover, .toc-list a.active {
  color: var(--accent);
  font-weight: 600;
}

.toc-mobile {
  display: none;
  margin-bottom: 1.75rem;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.75rem 1rem;
  font-family: var(--font-sans);
  font-size: 0.9rem;
}
.toc-mobile summary {
  font-weight: 600;
  cursor: pointer;
}

.prose {
  max-width: 68ch;
  min-width: 0;
}

.prose h2 {
  font-family: var(--font-sans);
  font-size: 1.45rem;
  font-weight: 700;
  line-height: 1.3;
  margin: 2.6rem 0 0.9rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--border);
  scroll-margin-top: 4.5rem;
}

.prose h3 {
  font-family: var(--font-sans);
  font-size: 1.15rem;
  font-weight: 650;
  line-height: 1.35;
  margin: 2rem 0 0.65rem;
  color: var(--ink);
  scroll-margin-top: 4.5rem;
}

.prose .headerlink {
  color: var(--border);
  text-decoration: none;
  margin-left: 0.4rem;
  font-weight: 400;
  font-size: 0.85em;
}
.prose h2:hover .headerlink, .prose h3:hover .headerlink {
  color: var(--accent);
}

.prose p { margin: 0 0 1.15rem; }

.prose ul, .prose ol {
  margin: 0 0 1.25rem;
  padding-left: 1.5rem;
}
.prose li { margin-bottom: 0.5rem; }

.prose blockquote {
  margin: 1.4rem 0;
  padding: 0.25rem 0 0.25rem 1.25rem;
  border-left: 3px solid var(--accent);
  color: var(--ink);
  font-size: 1.05rem;
}
.prose blockquote p:last-child { margin-bottom: 0; }

.prose code {
  font-family: var(--font-mono);
  font-size: 0.84em;
  background: var(--code-bg);
  padding: 0.12em 0.35em;
  border-radius: 4px;
}

.prose pre {
  background: var(--code-bg);
  padding: 1rem 1.15rem;
  border-radius: 6px;
  overflow-x: auto;
  border: 1px solid var(--border);
  font-size: 0.85rem;
  line-height: 1.55;
}
.prose pre code { background: none; padding: 0; }

.prose hr {
  border: none;
  border-top: 1px solid var(--border);
  margin: 2.25rem 0;
}

.table-wrap {
  width: 100%;
  overflow-x: auto;
  margin: 1.5rem 0;
  border: 1px solid var(--border);
  border-radius: 6px;
}

.prose table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--font-sans);
  font-size: 0.87rem;
  line-height: 1.45;
}

.prose th, .prose td {
  padding: 0.65rem 0.8rem;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
}

.prose thead th {
  background: var(--bg-elevated);
  font-weight: 700;
  text-align: left;
  border-bottom: 2px solid var(--border);
}

.prose tbody tr:last-child td { border-bottom: none; }

.essay-footer-nav {
  margin-top: 3rem;
  padding-top: 1.5rem;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 1rem;
  font-family: var(--font-sans);
  font-size: 0.9rem;
}

.site-footer {
  border-top: 1px solid var(--border);
  padding: 1.75rem 1.5rem;
  font-family: var(--font-sans);
  font-size: 0.84rem;
  color: var(--ink-muted);
}

.footer-inner {
  max-width: 1120px;
  margin: 0 auto;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.75rem 1.5rem;
}

@media (max-width: 900px) {
  .essay-layout {
    grid-template-columns: 1fr;
    gap: 1rem;
  }
  .toc-sidebar { display: none; }
  .toc-mobile { display: block; }
}

@media (max-width: 760px) {
  .header-inner {
    padding: 0.7rem 1rem;
    gap: 0.65rem;
  }
  .brand {
    font-size: 0.86rem;
    letter-spacing: 0.03em;
  }
  .menu-btn {
    display: inline-flex;
  }
  .site-nav {
    display: none;
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    background: var(--bg);
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
    box-shadow: var(--shadow);
    flex-direction: column;
    align-items: stretch;
    gap: 0;
    padding: 0.35rem 1rem 0.65rem;
    z-index: 60;
  }
  .site-header.menu-open .site-nav {
    display: flex;
  }
  .site-nav a {
    padding: 0.68rem 0.25rem;
    border-bottom: 1px solid var(--border);
    font-size: 0.96rem;
  }
  .site-nav a:last-child {
    border-bottom: none;
  }
}

@media (max-width: 720px) {
  .quick-index-list,
  .topic-grid {
    grid-template-columns: 1fr;
  }
  .index-table-wrap {
    border: none;
    overflow: visible;
  }
  .index-table thead {
    display: none;
  }
  .index-table,
  .index-table tbody,
  .index-table tr,
  .index-table td {
    display: block;
    width: 100%;
  }
  .index-table tr {
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.95rem 1rem;
    margin-bottom: 0.85rem;
  }
  .index-table td {
    border-bottom: none;
    padding: 0.22rem 0;
  }
  .index-length br {
    display: none;
  }
  .index-length span::before {
    content: " · ";
  }
}

@media (max-width: 640px) {
  body {
    font-size: 1.03rem;
    line-height: 1.68;
  }
  .container, .container-narrow {
    padding: 1.45rem 1rem 3rem;
  }
  .hero {
    margin-bottom: 1.5rem;
    padding-bottom: 1.25rem;
  }
  .hero h1, .page-title {
    font-size: clamp(1.55rem, 6.8vw, 2.1rem);
    line-height: 1.18;
  }
  .hero-lead, .essay-header .subtitle {
    font-size: 1.05rem;
  }
  .ai-notice, .quick-index, .essay-card {
    padding: 1.1rem 1.05rem;
  }
  .essay-card h2 {
    font-size: 1.35rem;
  }
  .essay-header {
    margin-bottom: 1.4rem;
    padding-bottom: 1.25rem;
  }
  .prose h2 {
    font-size: 1.26rem;
    margin: 2rem 0 0.75rem;
  }
  .prose h3 {
    font-size: 1.08rem;
  }
  .prose blockquote {
    padding-left: 0.9rem;
    font-size: 0.99rem;
  }
  .essay-footer-nav {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.75rem;
  }
  .essay-end-actions {
    flex-direction: column;
    align-items: flex-start;
  }
  .action-btn {
    flex: 1 1 auto;
  }
}

@media print {
  .site-header, .toc-sidebar, .toc-mobile, .reading-progress, .theme-btn, .menu-btn, .action-bar, .essay-end-actions, .essay-footer-nav {
    display: none !important;
  }
  body { background: #fff; color: #000; font-size: 11pt; }
  .prose { max-width: none; }
}
"""

_MAIN_JS = """\
(function () {
  var btn = document.getElementById("theme-toggle");
  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }
  function updateButton() {
    if (!btn) return;
    btn.textContent = currentTheme() === "dark" ? "Light mode" : "Dark mode";
  }
  updateButton();
  if (btn) {
    btn.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("bom-essays-theme", next); } catch (e) {}
      updateButton();
    });
  }

  var siteHeader = document.getElementById("site-header");
  var menuBtn = document.getElementById("menu-toggle");
  if (siteHeader && menuBtn) {
    function closeMenu() {
      siteHeader.classList.remove("menu-open");
      menuBtn.setAttribute("aria-expanded", "false");
    }
    menuBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      var open = siteHeader.classList.toggle("menu-open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    siteHeader.querySelectorAll(".site-nav a").forEach(function (a) {
      a.addEventListener("click", closeMenu);
    });
    document.addEventListener("click", function (e) {
      if (siteHeader.classList.contains("menu-open") && !siteHeader.contains(e.target)) {
        closeMenu();
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeMenu();
    });
  }

  function showCopied(btn) {
    var span = btn.querySelector("span");
    var orig = span ? span.textContent : btn.textContent;
    if (btn._copyTimer) clearTimeout(btn._copyTimer);
    if (span) span.textContent = "Link copied!";
    else btn.textContent = "Link copied!";
    btn.classList.add("is-copied");
    btn._copyTimer = setTimeout(function () {
      if (span) span.textContent = orig;
      else btn.textContent = orig;
      btn.classList.remove("is-copied");
    }, 2200);
  }
  function copyText(text, btn) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        showCopied(btn);
      }).catch(function () {
        fallbackCopy(text, btn);
      });
    } else {
      fallbackCopy(text, btn);
    }
  }
  function fallbackCopy(text, btn) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      showCopied(btn);
    } catch (e) {}
  }
  document.querySelectorAll(".share-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var title = btn.getAttribute("data-share-title") || document.title;
      var text = btn.getAttribute("data-share-text") || "";
      var path = btn.getAttribute("data-share-path") || window.location.pathname;
      var fullUrl = window.location.href;
      try {
        fullUrl = new URL(path, window.location.href).href;
      } catch (e) {}
      if (navigator.share) {
        navigator.share({ title: title, text: text, url: fullUrl }).catch(function (err) {
          if (err && err.name !== "AbortError") copyText(fullUrl, btn);
        });
      } else {
        copyText(fullUrl, btn);
      }
    });
  });

  var bar = document.getElementById("reading-progress");
  if (bar) {
    window.addEventListener("scroll", function () {
      var doc = document.documentElement;
      var scrollTop = doc.scrollTop || document.body.scrollTop;
      var maxScroll = doc.scrollHeight - doc.clientHeight;
      var pct = maxScroll > 0 ? Math.min(100, Math.max(0, (scrollTop / maxScroll) * 100)) : 0;
      bar.style.width = pct.toFixed(1) + "%";
    }, { passive: true });
  }

  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc-sidebar a"));
  if (tocLinks.length && "IntersectionObserver" in window) {
    var linkById = {};
    var targets = [];
    tocLinks.forEach(function (a) {
      var id = (a.getAttribute("href") || "").replace(/^#/, "");
      var el = id ? document.getElementById(id) : null;
      if (el) {
        linkById[id] = a;
        targets.push(el);
      }
    });
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          tocLinks.forEach(function (l) { l.classList.remove("active"); });
          var active = linkById[entry.target.id];
          if (active) active.classList.add("active");
        }
      });
    }, { rootMargin: "-15% 0px -75% 0px" });
    targets.forEach(function (el) { observer.observe(el); });
  }

  var searchInput = document.getElementById("essay-search");
  var filterItems = Array.prototype.slice.call(document.querySelectorAll("[data-filter-item]"));
  var filterPills = Array.prototype.slice.call(document.querySelectorAll(".filter-pill[data-tag-filter]"));
  var tagClicks = Array.prototype.slice.call(document.querySelectorAll("[data-tag-click]"));
  var filterCount = document.getElementById("filter-count");
  var filterEmpty = document.getElementById("filter-empty");
  var filterReset = document.getElementById("filter-reset");
  if (filterItems.length) {
    var activeTag = "";
    function applyFilters() {
      var q = searchInput ? searchInput.value.trim().toLowerCase() : "";
      var visible = 0;
      filterItems.forEach(function (item) {
        var text = item.getAttribute("data-search") || "";
        var tags = item.getAttribute("data-tags") || "";
        var matchSearch = !q || text.indexOf(q) !== -1;
        var matchTag = !activeTag || tags.indexOf("|" + activeTag + "|") !== -1;
        var show = matchSearch && matchTag;
        item.hidden = !show;
        if (show) visible += 1;
      });
      if (filterCount) {
        filterCount.textContent = "Showing " + visible + " of " + filterItems.length + " essays";
      }
      if (filterEmpty) {
        filterEmpty.hidden = visible > 0;
      }
    }
    function setTag(tagVal, updateUrl) {
      activeTag = (tagVal || "").toLowerCase();
      filterPills.forEach(function (p) {
        var pTag = (p.getAttribute("data-tag-filter") || "").toLowerCase();
        p.classList.toggle("active", pTag === activeTag);
      });
      if (updateUrl && window.history && window.history.replaceState) {
        try {
          var url = new URL(window.location.href);
          if (activeTag) url.searchParams.set("tag", activeTag);
          else url.searchParams.delete("tag");
          window.history.replaceState(null, "", url.toString());
        } catch (e) {}
      }
      applyFilters();
    }
    if (searchInput) {
      searchInput.addEventListener("input", applyFilters);
    }
    filterPills.forEach(function (p) {
      p.addEventListener("click", function () {
        var target = (p.getAttribute("data-tag-filter") || "").toLowerCase();
        setTag(target === activeTag && target !== "" ? "" : target, true);
      });
    });
    tagClicks.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = (btn.getAttribute("data-tag-click") || "").toLowerCase();
        var shouldScroll = Boolean(btn.closest(".topic-directory"));
        setTag(target, true);
        if (shouldScroll && searchInput) {
          searchInput.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });
    if (filterReset) {
      filterReset.addEventListener("click", function () {
        if (searchInput) searchInput.value = "";
        setTag("", true);
      });
    }
    try {
      var initialTag = new URLSearchParams(window.location.search).get("tag");
      if (initialTag) setTag(initialTag, false);
    } catch (e) {}
  }
})();
"""


def _render_shell(
    *,
    title: str,
    description: str,
    base_url: str,
    repo_url: str,
    active_nav: str,
    body_html: str,
    include_progress: bool = False,
) -> str:
    style_href = _url(base_url, "/assets/style.css")
    script_src = _url(base_url, "/assets/main.js")
    favicon_href = _url(base_url, "/favicon.svg")
    home_href = _url(base_url, "/")
    index_href = _url(base_url, "/essays/")
    about_href = _url(base_url, "/about/")
    progress_el = '<div class="reading-progress" id="reading-progress" aria-hidden="true"></div>' if include_progress else ""

    nav_home_attr = ' aria-current="page"' if active_nav == "home" else ""
    nav_index_attr = ' aria-current="page"' if active_nav == "index" else ""
    nav_about_attr = ' aria-current="page"' if active_nav == "about" else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <link rel="icon" type="image/svg+xml" href="{html.escape(favicon_href)}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;0,6..72,700;1,6..72,400&display=swap" rel="stylesheet">
  <script>
    (function () {{
      try {{
        var saved = localStorage.getItem("bom-essays-theme");
        if (saved === "dark" || (!saved && window.matchMedia("(prefers-color-scheme: dark)").matches)) {{
          document.documentElement.setAttribute("data-theme", "dark");
        }}
      }} catch (e) {{}}
    }})();
  </script>
  <link rel="stylesheet" href="{html.escape(style_href)}">
</head>
<body>
  {progress_el}
  <header class="site-header" id="site-header">
    <div class="header-inner">
      <a class="brand" href="{html.escape(home_href)}">Book of Mormon Essays</a>
      <div class="header-right">
        <nav class="site-nav" id="site-nav" aria-label="Primary">
          <a href="{html.escape(home_href)}"{nav_home_attr}>Home</a>
          <a href="{html.escape(index_href)}"{nav_index_attr}>Index</a>
          <a href="{html.escape(about_href)}"{nav_about_attr} title="About &amp; AI Disclosure">About</a>
          <a href="{html.escape(repo_url)}" target="_blank" rel="noopener">GitHub</a>
        </nav>
        <div class="header-actions">
          <button class="theme-btn" id="theme-toggle" type="button" aria-label="Toggle color theme">Dark mode</button>
          <button class="menu-btn" id="menu-toggle" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Toggle navigation menu">{_ICON_MENU}</button>
        </div>
      </div>
    </div>
  </header>
  {body_html}
  <footer class="site-footer">
    <div class="footer-inner">
      <span><strong>AI Transparency:</strong> This project utilizes AI to research primary sources, draft essays, and build this site under the repository owner's direction; the owner does not claim full personal credit.</span>
      <span><a href="{html.escape(about_href)}">Methodology &amp; Disclosure</a> &middot; <a href="{html.escape(repo_url)}" target="_blank" rel="noopener">Source on GitHub</a></span>
    </div>
  </footer>
  <script src="{html.escape(script_src)}"></script>
</body>
</html>
"""


def _render_home(essays: list[EssayEntry], base_url: str, repo_url: str) -> str:
    index_href = _url(base_url, "/essays/")
    quick_items: list[str] = []
    cards: list[str] = []
    for e in essays:
        essay_href = _url(base_url, f"/essays/{e.slug}/")
        epub_href = _url(base_url, f"/essays/{e.slug}/{e.slug}.epub")
        quick_items.append(
            f'<li><span class="qi-num">{e.number:02d}</span>'
            f'<a href="{html.escape(essay_href)}">{html.escape(e.title)}</a>'
            f'<span class="qi-meta">{e.reading_minutes} min</span></li>'
        )
        tags_html = "".join(
            f'<button type="button" class="tag tag-btn" data-tag-click="{html.escape(t.lower())}">{html.escape(t)}</button>'
            for t in e.tags
        )
        links: list[str] = [
            f'<a href="{html.escape(essay_href)}">Read Essay &rarr;</a>',
            f'<a href="{html.escape(epub_href)}" download="{html.escape(e.slug)}.epub" title="Download EPUB for Kindle or e-reader">EPUB</a>',
            f'<button type="button" class="link-btn share-btn" data-share-title="{html.escape(e.title)}" data-share-text="{html.escape(e.subtitle or e.summary)}" data-share-path="{html.escape(essay_href)}">Share</button>',
            f'<a href="{html.escape(f"{repo_url}/blob/main/essays/{e.slug}/essay.md")}" target="_blank" rel="noopener">Markdown Source</a>',
        ]
        date_part = f"<span>{html.escape(e.date)}</span>" if e.date else ""
        subtitle_part = f'<p class="essay-subtitle">{html.escape(e.subtitle)}</p>' if e.subtitle else ""
        cards.append(
            f"""<article class="essay-card" {_filter_attrs(e)}>
  <div class="essay-meta-row">
    <span class="badge-num">Essay {e.number:02d}</span>
    {date_part}
    <span>{e.reading_minutes} min read &middot; {e.word_count:,} words</span>
  </div>
  <h2><a href="{html.escape(essay_href)}">{html.escape(e.title)}</a></h2>
  {subtitle_part}
  <p class="essay-summary">{html.escape(e.summary)}</p>
  <div class="tag-row">{tags_html}</div>
  <div class="card-actions">{" ".join(links)}</div>
</article>"""
        )

    quick_index_html = f"""  <section class="quick-index" aria-label="Quick Index">
    <div class="quick-index-head">
      <h2>Quick Index</h2>
      <a href="{html.escape(index_href)}">Full Index &amp; Topics &rarr;</a>
    </div>
    <ol class="quick-index-list">
      {"".join(quick_items)}
    </ol>
  </section>""" if essays else ""

    body = f"""<main class="container">
  <section class="hero">
    <p class="eyebrow">Primary-Source Research &amp; Textual Analysis</p>
    <h1>Book of Mormon Essays</h1>
    <p class="hero-lead">Evidence-focused essays auditing Book of Mormon texts, eight historical editions (1830&ndash;2013), and nearly two centuries of Latter-day Saint sermons and literature.</p>
  </section>
  <aside class="ai-notice" aria-label="AI authorship disclosure">
    <p><strong>AI Authorship &amp; Transparency Notice:</strong> This project utilizes AI to research primary-source texts, draft the essays, and build the Python toolkit and static site under the repository owner's direction. The project owner does not claim full personal credit for the writing or code.</p>
  </aside>
{quick_index_html}
  <section aria-label="Published Essays">
    {_render_filter_bar(essays)}
    <div class="essay-list">
      {"".join(cards) if cards else '<p>No essays published yet.</p>'}
    </div>
    <p class="empty-state" id="filter-empty" hidden>No essays match that filter. <button type="button" class="link-btn" id="filter-reset">Reset filters</button></p>
  </section>
</main>"""

    return _render_shell(
        title="Book of Mormon Essays",
        description="AI-assisted, primary-source essays examining Book of Mormon texts, historical editions, and Latter-day Saint discourse.",
        base_url=base_url,
        repo_url=repo_url,
        active_nav="home",
        body_html=body,
    )


def _render_index_page(essays: list[EssayEntry], base_url: str, repo_url: str) -> str:
    total_words = sum(e.word_count for e in essays)
    total_minutes = sum(e.reading_minutes for e in essays)

    rows: list[str] = []
    for e in essays:
        essay_href = _url(base_url, f"/essays/{e.slug}/")
        subtitle_html = f'<div class="index-sub">{html.escape(e.subtitle)}</div>' if e.subtitle else ""
        tags_html = "".join(
            f'<button type="button" class="tag tag-btn" data-tag-click="{html.escape(t.lower())}">{html.escape(t)}</button>'
            for t in e.tags
        )
        rows.append(
            f"""<tr {_filter_attrs(e)}>
  <td><span class="qi-num">{e.number:02d}</span></td>
  <td><a class="index-title" href="{html.escape(essay_href)}">{html.escape(e.title)}</a>{subtitle_html}</td>
  <td><div class="index-topics">{tags_html}</div></td>
  <td class="index-length">{e.reading_minutes} min<br><span>{e.word_count:,} words</span></td>
</tr>"""
        )

    topic_cards: list[str] = []
    for tag, count in _recurring_tags(essays):
        matching = [e for e in essays if tag in e.tags]
        items_html = "".join(
            f'<li><span class="qi-num">{e.number:02d}</span><a href="{html.escape(_url(base_url, f"/essays/{e.slug}/"))}">{html.escape(e.title)}</a></li>'
            for e in matching
        )
        topic_cards.append(
            f"""<article class="topic-card">
  <div class="topic-card-head">
    <h3>{html.escape(tag)}</h3>
    <span class="topic-count">{count} essays</span>
  </div>
  <ul class="topic-list">{items_html}</ul>
</article>"""
        )

    all_tags_html = "".join(
        f'<button type="button" class="tag tag-btn" data-tag-click="{html.escape(tag.lower())}">{html.escape(tag)} ({count})</button>'
        for tag, count in _all_tags(essays)
    )

    body = f"""<main class="container">
  <header class="essay-header">
    <p class="eyebrow">Archive Directory</p>
    <h1 class="page-title">Essay Index</h1>
    <p class="subtitle">{len(essays)} essays &middot; {total_words:,} total words &middot; ~{total_minutes} min total reading time</p>
  </header>

  <section aria-label="Searchable Essay Index">
    {_render_filter_bar(essays)}
    <div class="table-wrap index-table-wrap">
      <table class="index-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Essay</th>
            <th>Topics</th>
            <th>Length</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows)}
        </tbody>
      </table>
    </div>
    <p class="empty-state" id="filter-empty" hidden>No essays match that filter. <button type="button" class="link-btn" id="filter-reset">Reset filters</button></p>
  </section>

  <section class="topic-directory" aria-label="Browse by Topic">
    <h2>Browse by Topic</h2>
    <div class="topic-grid">
      {"".join(topic_cards)}
    </div>
    <div class="all-tags-block">
      <h3>All Tags</h3>
      <div class="tag-row">{all_tags_html}</div>
    </div>
  </section>
</main>"""

    return _render_shell(
        title="Essay Index — Book of Mormon Essays",
        description="Complete chronological and topic-indexed directory of published essays.",
        base_url=base_url,
        repo_url=repo_url,
        active_nav="index",
        body_html=body,
    )


def _render_essay_page(
    essay: EssayEntry,
    prev_essay: EssayEntry | None,
    next_essay: EssayEntry | None,
    base_url: str,
    repo_url: str,
) -> str:
    toc_links = "".join(
        f'<li class="toc-h{item.level}"><a href="#{html.escape(item.id)}">{html.escape(item.name)}</a></li>'
        for item in essay.toc_items
    )
    index_href = _url(base_url, "/essays/")
    essay_href = _url(base_url, f"/essays/{essay.slug}/")
    epub_href = _url(base_url, f"/essays/{essay.slug}/{essay.slug}.epub")
    tags_html = "".join(
        f'<a class="tag tag-link" href="{html.escape(f"{index_href}?tag={urllib.parse.quote_plus(t)}")}">{html.escape(t)}</a>'
        for t in essay.tags
    )
    subtitle_html = f'<p class="subtitle">{html.escape(essay.subtitle)}</p>' if essay.subtitle else ""
    date_part = f"<span>{html.escape(essay.date)}</span>" if essay.date else ""

    md_href = f"{repo_url}/blob/main/essays/{essay.slug}/essay.md"
    share_attrs = (
        f'data-share-title="{html.escape(essay.title)}" '
        f'data-share-text="{html.escape(essay.subtitle or essay.summary)}" '
        f'data-share-path="{html.escape(essay_href)}"'
    )
    action_bar_html = f"""<div class="action-bar">
      <button type="button" class="action-btn share-btn" {share_attrs}>{_ICON_SHARE}<span>Share</span></button>
      <a class="action-btn" href="{html.escape(epub_href)}" download="{html.escape(essay.slug)}.epub" title="Download EPUB for Kindle, Apple Books, or Kobo">{_ICON_BOOK}<span>Download EPUB</span></a>
      <a class="action-btn action-btn-subtle" href="{html.escape(md_href)}" target="_blank" rel="noopener">Markdown</a>
    </div>"""

    prev_html = (
        f'<a href="{html.escape(_url(base_url, f"/essays/{prev_essay.slug}/"))}">&larr; Essay {prev_essay.number:02d}: {html.escape(prev_essay.title)}</a>'
        if prev_essay
        else f'<a href="{html.escape(_url(base_url, "/"))}">&larr; All Essays</a>'
    )
    next_html = (
        f'<a href="{html.escape(_url(base_url, f"/essays/{next_essay.slug}/"))}">Essay {next_essay.number:02d}: {html.escape(next_essay.title)} &rarr;</a>'
        if next_essay
        else f'<a href="{html.escape(_url(base_url, "/about/"))}">Methodology &amp; AI Disclosure &rarr;</a>'
    )

    body = f"""<main class="container">
  <header class="essay-header">
    <div class="essay-meta-row">
      <span class="badge-num">Essay {essay.number:02d}</span>
      {date_part}
      <span>{essay.reading_minutes} min read &middot; {essay.word_count:,} words</span>
    </div>
    <h1 class="page-title">{html.escape(essay.title)}</h1>
    {subtitle_html}
    <div class="tag-row">{tags_html}</div>
    {action_bar_html}
  </header>

  {(
    f'''<details class="toc-mobile">
    <summary>Table of Contents</summary>
    <ul class="toc-list" style="margin-top:0.65rem;">{toc_links}</ul>
  </details>

  <div class="essay-layout">
    <aside class="toc-sidebar" aria-label="Table of Contents">
      <p class="toc-title">Contents</p>
      <ul class="toc-list">{toc_links}</ul>
    </aside>
    <article class="prose">'''
    if essay.toc_items
    else '<article class="prose">'
  )}
      {essay.body_html}
      <aside class="essay-end-actions" aria-label="Share or download essay">
        <span class="essay-end-actions-label">Read offline or share this essay:</span>
        <div class="action-bar">
          <button type="button" class="action-btn share-btn" {share_attrs}>{_ICON_SHARE}<span>Share Essay</span></button>
          <a class="action-btn" href="{html.escape(epub_href)}" download="{html.escape(essay.slug)}.epub" title="Download EPUB for Kindle, Apple Books, or Kobo">{_ICON_BOOK}<span>Download EPUB (Kindle)</span></a>
        </div>
      </aside>
      <nav class="essay-footer-nav" aria-label="Essay navigation">
        <span>{prev_html}</span>
        <span><a href="{html.escape(index_href)}">Essay Index</a></span>
        <span>{next_html}</span>
      </nav>
    </article>
  {("</div>" if essay.toc_items else "")}
</main>"""

    return _render_shell(
        title=f"{essay.title} — Book of Mormon Essays",
        description=essay.summary or essay.subtitle or essay.title,
        base_url=base_url,
        repo_url=repo_url,
        active_nav="index",
        body_html=body,
        include_progress=True,
    )


def _render_about(base_url: str, repo_url: str, essay_count: int) -> str:
    home_href = _url(base_url, "/")
    body = f"""<main class="container-narrow">
  <header class="essay-header">
    <p class="eyebrow">Project Documentation</p>
    <h1 class="page-title">About &amp; AI Authorship Disclosure</h1>
    <p class="subtitle">How this project is directed, researched, written, and verified.</p>
  </header>

  <article class="prose">
    <aside class="ai-notice">
      <p><strong>Full AI Disclosure:</strong> This entire project utilizes AI to research primary sources, write the essays, build the Python analysis toolkit, and generate this static website under the direction of the repository owner (<code>michaelrussell4</code>). The repository owner chooses topics and points of view to explore, reviews outputs, and publishes the repository, and explicitly does <strong>not</strong> take full personal credit for authorship or implementation.</p>
    </aside>

    <h2>Purpose</h2>
    <p><em>Book of Mormon Essays</em> is a public archive of long-form, evidence-driven essays examining Book of Mormon texts, textual evolution across historical printings, and Latter-day Saint sermon history. All quotes, historical edition comparisons, and citation counts are queried directly from primary-source corpora.</p>

    <h2>Primary Sources</h2>
    <p>Every quotation, edition comparison, and citation metric is verified against publicly identifiable primary-source works:</p>
    <ul>
      <li><strong>LDS Standard Works:</strong> Book of Mormon, Doctrine and Covenants, Pearl of Great Price, Old Testament, and New Testament.</li>
      <li><strong>Eight Book of Mormon Historical Editions:</strong> Verse-by-verse texts of the 1830, 1837, 1840, 1841, 1879, 1920, 1981, and 2013 editions.</li>
      <li><strong>BYU Scripture Citation Index &amp; General Conference:</strong> Indexed scripture citations and full texts across the <em>Journal of Discourses</em> (1839&ndash;1886), <em>Teachings of the Prophet Joseph Smith</em>, and General Conference addresses (1942&ndash;October 2026).</li>
      <li><strong>Historical Latter-day Saint Literature:</strong> 19th- and early-20th-century Latter-day Saint books and periodicals.</li>
    </ul>

    <h2>Publishing &amp; Deployment</h2>
    <p>This static site currently houses {essay_count} published essay(s) and automatically rebuilds and deploys to GitHub Pages via GitHub Actions on every push to <code>main</code>. Source code and Markdown essays are public at <a href="{html.escape(repo_url)}" target="_blank" rel="noopener">{html.escape(repo_url)}</a>.</p>

    <p><a href="{html.escape(home_href)}">&larr; Return to the Essay Archive</a></p>
  </article>
</main>"""

    return _render_shell(
        title="About & AI Disclosure — Book of Mormon Essays",
        description="Project methodology, primary-source corpora, and full AI authorship disclosure.",
        base_url=base_url,
        repo_url=repo_url,
        active_nav="about",
        body_html=body,
    )


def build_site(
    out_dir: Path | None = None,
    base_url: str = "",
    repo_url: str = DEFAULT_REPO_URL,
    essays_dir: Path | None = None,
    site_origin: str = DEFAULT_SITE_ORIGIN,
) -> Path:
    """Build the complete static site into out_dir and return the output path."""
    target = (out_dir or (REPO_ROOT / "dist")).resolve()
    norm_base = _normalize_base_url(base_url)
    essays = load_essays(essays_dir)

    if target.exists():
        shutil.rmtree(target)
    (target / "assets").mkdir(parents=True, exist_ok=True)
    (target / "essays").mkdir(parents=True, exist_ok=True)
    (target / "about").mkdir(parents=True, exist_ok=True)

    (target / ".nojekyll").write_text("", encoding="utf-8")
    (target / "favicon.svg").write_text(_FAVICON_SVG, encoding="utf-8")
    (target / "assets" / "style.css").write_text(_STYLE_CSS, encoding="utf-8")
    (target / "assets" / "main.js").write_text(_MAIN_JS, encoding="utf-8")
    (target / "index.html").write_text(_render_home(essays, norm_base, repo_url), encoding="utf-8")
    (target / "essays" / "index.html").write_text(
        _render_index_page(essays, norm_base, repo_url), encoding="utf-8"
    )
    (target / "about" / "index.html").write_text(
        _render_about(norm_base, repo_url, len(essays)), encoding="utf-8"
    )

    for i, essay in enumerate(essays):
        essay_out = target / "essays" / essay.slug
        essay_out.mkdir(parents=True, exist_ok=True)
        prev_e = essays[i - 1] if i > 0 else None
        next_e = essays[i + 1] if i + 1 < len(essays) else None
        (essay_out / "index.html").write_text(
            _render_essay_page(essay, prev_e, next_e, norm_base, repo_url),
            encoding="utf-8",
        )
        canonical_url = f"{site_origin.rstrip('/')}{_url(norm_base, f'/essays/{essay.slug}/')}"
        build_essay_epub(
            essay_number=essay.number,
            slug=essay.slug,
            title=essay.title,
            subtitle=essay.subtitle,
            date=essay.date,
            summary=essay.summary,
            tags=essay.tags,
            body_md=essay.body_md,
            out_path=essay_out / f"{essay.slug}.epub",
            canonical_url=canonical_url,
        )

    return target
