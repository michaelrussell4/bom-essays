"""Kindle-compatible EPUB 3 (+ NCX) generator for individual essays."""

from __future__ import annotations

import html
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import markdown

_NAMED_ENTITY_RE = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")
_REL_ESSAY_LINK_RE = re.compile(r'href="\.\./([^"/#]+)/?(#[^"]*)?"')
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_XML_ENTITIES = frozenset({"amp", "lt", "gt", "quot", "apos"})

_EPUB_CSS = """\
body {
  font-family: Georgia, "Times New Roman", serif;
  line-height: 1.55;
  margin: 0;
  padding: 0 0.4em;
}

header.essay-title-block {
  border-bottom: 1px solid #888;
  margin-bottom: 1.5em;
  padding-bottom: 1em;
}

p.eyebrow {
  font-family: sans-serif;
  font-size: 0.8em;
  font-weight: bold;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  margin: 0 0 0.4em;
}

h1 {
  font-size: 1.75em;
  line-height: 1.2;
  margin: 0 0 0.35em;
}

p.subtitle {
  font-style: italic;
  font-size: 1.08em;
  line-height: 1.35;
  margin: 0 0 0.6em;
}

p.meta-line {
  font-family: sans-serif;
  font-size: 0.82em;
  margin: 0;
}

h2 {
  font-family: sans-serif;
  font-size: 1.28em;
  line-height: 1.25;
  margin: 1.6em 0 0.6em;
  padding-top: 0.4em;
  border-top: 1px solid #bbb;
  page-break-after: avoid;
}

h3 {
  font-family: sans-serif;
  font-size: 1.08em;
  line-height: 1.3;
  margin: 1.3em 0 0.45em;
  page-break-after: avoid;
}

p {
  margin: 0 0 0.9em;
  text-indent: 0;
}

ul, ol {
  margin: 0 0 1em;
  padding-left: 1.4em;
}

li {
  margin-bottom: 0.35em;
}

blockquote {
  margin: 1em 0;
  padding: 0.15em 0 0.15em 0.9em;
  border-left: 3px solid #777;
  font-size: 0.96em;
}

code {
  font-family: monospace;
  font-size: 0.88em;
}

pre {
  font-family: monospace;
  font-size: 0.84em;
  white-space: pre-wrap;
  padding: 0.6em;
  border: 1px solid #aaa;
}

hr {
  border: none;
  border-top: 1px solid #bbb;
  margin: 1.4em 0;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-family: sans-serif;
  font-size: 0.84em;
  line-height: 1.35;
  margin: 1.1em 0;
}

th, td {
  border: 1px solid #999;
  padding: 0.4em 0.5em;
  vertical-align: top;
  text-align: left;
}

th {
  font-weight: bold;
}

footer.colophon {
  margin-top: 2em;
  padding-top: 1em;
  border-top: 1px solid #bbb;
  font-family: sans-serif;
  font-size: 0.82em;
}

nav#toc ol {
  list-style: none;
  padding-left: 0;
}

nav#toc li {
  margin-bottom: 0.4em;
}
"""


def _replace_named_entity(match: re.Match[str]) -> str:
    name = match.group(1)
    if name in _XML_ENTITIES:
        return match.group(0)
    return html.unescape(match.group(0))


def _xhtml_safe(fragment: str, site_essays_base: str) -> str:
    cleaned = _NAMED_ENTITY_RE.sub(_replace_named_entity, fragment)
    if site_essays_base:
        cleaned = _REL_ESSAY_LINK_RE.sub(
            lambda m: f'href="{xml_escape(site_essays_base)}/{m.group(1)}/{m.group(2) or ""}"',
            cleaned,
        )
    return cleaned


def _flatten_toc(tokens: list[dict[str, Any]]) -> list[tuple[int, str, str]]:
    items: list[tuple[int, str, str]] = []
    for tok in tokens:
        level = int(tok.get("level", 2))
        if level in (2, 3):
            items.append(
                (
                    level,
                    str(tok.get("id", "")),
                    html.unescape(str(tok.get("name", ""))),
                )
            )
        children = tok.get("children") or []
        if children:
            items.extend(_flatten_toc(children))
    return items


def build_essay_epub(
    *,
    essay_number: int,
    slug: str,
    title: str,
    subtitle: str,
    date: str,
    summary: str,
    tags: tuple[str, ...],
    body_md: str,
    out_path: Path,
    canonical_url: str,
) -> Path:
    """Build a Send-to-Kindle-compatible EPUB 3 (+ NCX) file for one essay."""
    md = markdown.Markdown(
        extensions=["tables", "toc", "fenced_code", "smarty", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "2-3", "permalink": False}},
        output_format="xhtml",
    )
    rendered_body = md.convert(body_md)
    site_essays_base = canonical_url.rsplit(f"/{slug}/", 1)[0] if f"/{slug}/" in canonical_url else ""
    xhtml_body = _xhtml_safe(rendered_body, site_essays_base)
    toc_items = _flatten_toc(getattr(md, "toc_tokens", []))

    book_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, canonical_url or slug))
    pub_date = date if _DATE_RE.match(date) else "2026-12-11"
    modified_iso = f"{pub_date}T00:00:00Z"
    full_title = f"Essay {essay_number:02d}: {title}"

    container_xml = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

    subject_tags = "\n    ".join(f"<dc:subject>{xml_escape(t)}</dc:subject>" for t in tags)
    content_opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId" xml:lang="en">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="BookId">urn:uuid:{book_uuid}</dc:identifier>
    <dc:title>{xml_escape(full_title)}</dc:title>
    <dc:creator>Book of Mormon Essays (AI-Assisted)</dc:creator>
    <dc:language>en</dc:language>
    <dc:date>{xml_escape(pub_date)}</dc:date>
    <dc:description>{xml_escape(summary or subtitle or title)}</dc:description>
    <dc:source>{xml_escape(canonical_url)}</dc:source>
    {subject_tags}
    <meta property="dcterms:modified">{modified_iso}</meta>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="css" href="style.css" media-type="text/css"/>
    <item id="essay" href="essay.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="essay"/>
  </spine>
</package>
"""

    nav_entries: list[str] = []
    ncx_entries: list[str] = []
    toc_source = toc_items if toc_items else [(2, "", title)]
    for play_order, (level, frag_id, heading_name) in enumerate(toc_source, start=1):
        target_href = f"essay.xhtml#{xml_escape(frag_id)}" if frag_id else "essay.xhtml"
        label = f"— {heading_name}" if level == 3 else heading_name
        nav_entries.append(f'      <li><a href="{target_href}">{xml_escape(label)}</a></li>')
        ncx_entries.append(
            f"""    <navPoint id="navPoint-{play_order}" playOrder="{play_order}">
      <navLabel><text>{xml_escape(label)}</text></navLabel>
      <content src="{target_href}"/>
    </navPoint>"""
        )

    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">
<head>
  <meta charset="utf-8" />
  <title>Contents — {xml_escape(full_title)}</title>
  <link rel="stylesheet" type="text/css" href="style.css" />
</head>
<body>
  <nav epub:type="toc" id="toc">
    <h1>Contents</h1>
    <ol>
{chr(10).join(nav_entries)}
    </ol>
  </nav>
</body>
</html>
"""

    toc_ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="urn:uuid:{book_uuid}"/>
    <meta name="dtb:depth" content="1"/>
    <meta name="dtb:totalPageCount" content="0"/>
    <meta name="dtb:maxPageNumber" content="0"/>
  </head>
  <docTitle><text>{xml_escape(full_title)}</text></docTitle>
  <navMap>
{chr(10).join(ncx_entries)}
  </navMap>
</ncx>
"""

    subtitle_el = f'<p class="subtitle">{xml_escape(subtitle)}</p>' if subtitle else ""
    meta_parts = [f"Essay {essay_number:02d}"]
    if pub_date:
        meta_parts.append(pub_date)
    if tags:
        meta_parts.append(" · ".join(tags))
    meta_line = xml_escape(" | ".join(meta_parts))

    essay_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en" lang="en">
<head>
  <meta charset="utf-8" />
  <title>{xml_escape(full_title)}</title>
  <link rel="stylesheet" type="text/css" href="style.css" />
</head>
<body>
  <header class="essay-title-block">
    <p class="eyebrow">Book of Mormon Essays</p>
    <h1>{xml_escape(title)}</h1>
    {subtitle_el}
    <p class="meta-line">{meta_line}</p>
  </header>
  <article>
    {xhtml_body}
  </article>
  <footer class="colophon">
    <p><strong>AI Transparency:</strong> Researched and drafted with AI assistance against local primary-source corpora under the repository owner&#x27;s direction.</p>
    <p>Online edition: <a href="{xml_escape(canonical_url)}">{xml_escape(canonical_url)}</a></p>
  </footer>
</body>
</html>
"""

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w") as zf:
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", _EPUB_CSS.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/essay.xhtml", essay_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

    return out_path
