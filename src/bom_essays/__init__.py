"""CLI and reusable research API for Book of Mormon primary-source essays."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .corpus import CitationIndex, HistoricalEditions, HistoricalLiterature, StandardWorks
from .site import DEFAULT_REPO_URL, build_site

__all__ = [
    "CitationIndex",
    "HistoricalEditions",
    "HistoricalLiterature",
    "StandardWorks",
    "build_site",
    "main",
]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bom-essays", description="Query local LDS and Book of Mormon corpora.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_verse = sub.add_parser("verse", help="Print a canonical verse from the Standard Works.")
    p_verse.add_argument("volume", help="Volume name (bom, dc, pgp, ot, nt).")
    p_verse.add_argument("reference", help="Canonical reference (e.g., '2 Nephi 5:21').")

    p_diff = sub.add_parser("diff", help="Compare a Book of Mormon verse across all 8 editions (1830-2013).")
    p_diff.add_argument("book_slug", help="Book slug (e.g., '2-nephi', 'alma').")
    p_diff.add_argument("chapter", type=int)
    p_diff.add_argument("verse", type=int)

    p_cit = sub.add_parser("citations", help="List all talks citing a scripture verse (1839-2026-04).")
    p_cit.add_argument("book", help="Canonical book name (e.g., '2 Nephi', 'Alma').")
    p_cit.add_argument("chapter", type=int)
    p_cit.add_argument("verse", type=int)

    p_talks = sub.add_parser("search-talks", help="Search full text of 7,695 talks + Oct 2026 GC.")
    p_talks.add_argument("pattern", help="Regular expression to search.")
    p_talks.add_argument("--limit", type=int, default=20, help="Max results to print (0 for all).")

    p_lit = sub.add_parser("search-lit", help="Search the 71-book historical LDS literature corpus.")
    p_lit.add_argument("pattern", help="Regular expression to search.")
    p_lit.add_argument("--limit", type=int, default=20, help="Max results to print (0 for all).")

    p_scr = sub.add_parser("search-scriptures", help="Search a Standard Works volume by regex.")
    p_scr.add_argument("volume", help="Volume name (bom, dc, pgp, ot, nt).")
    p_scr.add_argument("pattern", help="Regular expression to search.")

    p_site = sub.add_parser("build-site", help="Build the static HTML site for all essays.")
    p_site.add_argument("--out", default="dist", help="Output directory (default: dist).")
    p_site.add_argument("--base-url", default="", help="Base path prefix (e.g., '/bom-essays').")
    p_site.add_argument("--repo-url", default=DEFAULT_REPO_URL, help="Public GitHub repository URL.")

    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Entrypoint for the bom-essays CLI."""
    args = _build_parser().parse_args(argv)

    if args.command == "verse":
        print(StandardWorks().get_verse(args.volume, args.reference))
    elif args.command == "diff":
        groups = HistoricalEditions().diff_verse(args.book_slug, args.chapter, args.verse)
        for g in groups:
            print(f"[{', '.join(g['editions'])}]: {g['text']}")
    elif args.command == "citations":
        rows = CitationIndex().citations_for_verse(args.book, args.chapter, args.verse)
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    elif args.command == "search-talks":
        rows = CitationIndex().search_talks(args.pattern)
        shown = rows if args.limit == 0 else rows[: args.limit]
        print(f"Total matching talks: {len(rows)}")
        for r in shown:
            print(f"- [{r['source_citation']}] {r['date']} | {r['speaker']} | {r['title']}")
            if r["snippets"]:
                print(f"    {r['snippets'][0]}")
    elif args.command == "search-lit":
        rows = HistoricalLiterature().search(args.pattern)
        shown = rows if args.limit == 0 else rows[: args.limit]
        print(f"Total matching chapters: {len(rows)}")
        for r in shown:
            print(f"- {r['book_title']} ({r['author']}) — {r['chapter_title']}")
            if r["snippets"]:
                print(f"    {r['snippets'][0]}")
    elif args.command == "search-scriptures":
        rows = StandardWorks().search(args.volume, args.pattern)
        print(f"Total matching verses: {len(rows)}")
        for r in rows:
            print(f"- [{r.reference}] {r.text}")
    elif args.command == "build-site":
        out = build_site(out_dir=Path(args.out), base_url=args.base_url, repo_url=args.repo_url)
        print(f"Built static site at {out}")
