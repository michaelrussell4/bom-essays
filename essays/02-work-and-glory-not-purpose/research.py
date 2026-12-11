"""Reproducible primary-source extraction for Essay 02: Work and Glory Is Not Purpose."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from bom_essays.corpus import CitationIndex, HistoricalLiterature, StandardWorks

ESSAY_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = ESSAY_DIR / "evidence.json"
ESSAY_PATH = ESSAY_DIR / "essay.md"

TARGET_SOURCE_CITATIONS = (
    "GC 1973-10:2",
    "GC 1978-10:13",
    "GC 1986-10:52",
    "GC 1988-04:57",
    "GC 2014-04:32",
    "GC 2016-04:81",
    "GC 2017-10:51",
    "GC 2026-04:108",
)


def _extract_windows(text: str, regex: re.Pattern[str], window: int = 650) -> list[str]:
    """Return generous surrounding excerpts around matches without splitting words."""
    excerpts: list[str] = []
    last_end = -1
    for m in regex.finditer(text):
        if m.start() < last_end:
            continue
        start = max(0, m.start() - window)
        end = min(len(text), m.end() + window)
        while start > 0 and text[start - 1] not in (" ", "\n"):
            start -= 1
        while end < len(text) and text[end] not in (" ", "\n"):
            end += 1
        excerpts.append(text[start:end].strip())
        last_end = end
    return excerpts


def build_evidence() -> dict[str, Any]:
    """Extract Moses 1:27-42, citation metrics, and verbatim conference/literature excerpts."""
    sw = StandardWorks()
    ci = CitationIndex()
    hl = HistoricalLiterature()

    # 1. Core Pearl of Great Price passage
    moses_verses = {v.reference: v.text for v in sw.get_range("pgp", "Moses 1", 27, 42)}

    # 2. Citation counts for Moses 1:30-39 across all 7,695 DB talks
    verse_counts: dict[str, Any] = {}
    talks_by_verse: dict[int, list[dict[str, Any]]] = {}
    for vs in range(30, 40):
        rows = ci.citations_for_verse("Moses", 1, vs)
        talks_by_verse[vs] = rows
        by_corpus: dict[str, int] = {}
        for r in rows:
            c = r["corpus"]
            by_corpus[c] = by_corpus.get(c, 0) + 1
        verse_counts[f"Moses 1:{vs}"] = {
            "total": len(rows),
            "by_corpus": by_corpus,
        }

    ids_30 = {r["talk_id"] for r in talks_by_verse[30]}
    ids_31 = {r["talk_id"] for r in talks_by_verse[31]}
    ids_39 = {r["talk_id"] for r in talks_by_verse[39]}

    # Check October 2026 GC JSON for Moses 1 references
    oct_2026_hits = [
        h
        for h in ci.search_talks(
            r"Moses\s*1:|immortality and eternal life|mine own purpose have I made|remaineth in me",
            include_oct_2026=True,
        )
        if h.get("date") == "2026-10"
    ]

    # 3. Verbatim excerpts for key General Conference talks citing Moses 1:39
    focus_re = re.compile(
        r"Moses\s*1|immortality and eternal life|mine own purpose|remaineth in me|work and my glory",
        re.IGNORECASE,
    )
    by_citation = {r["source_citation"]: r for r in talks_by_verse[39]}
    key_talks: dict[str, Any] = {}
    for cite in TARGET_SOURCE_CITATIONS:
        meta = by_citation.get(cite)
        if meta is None:
            raise KeyError(f"Expected citation {cite!r} not found in Moses 1:39 citations")
        full = ci.get_talk(int(meta["talk_id"]))
        key_talks[cite] = {
            "talk_id": full["talk_id"],
            "date": full["date"],
            "speaker": full["speaker"],
            "title": full["title"],
            "source_citation": full["source_citation"],
            "url": full["url"],
            "excerpts": _extract_windows(full["clean_text"], focus_re, window=650),
        }

    # 4. Historical LDS literature excerpts (Seventy's Course, Articles of Faith)
    lit_hits = hl.search(
        r"For mine own purpose have I made these things|Here is wisdom and it remaineth in me|"
        r"immortality and eternal life of man",
        context_chars=450,
    )

    return {
        "moses_1_27_to_42": moses_verses,
        "citation_counts": verse_counts,
        "co_occurrence": {
            "moses_1_39_total": len(ids_39),
            "moses_1_31_total": len(ids_31),
            "moses_1_30_total": len(ids_30),
            "moses_1_31_and_1_39_together": len(ids_31 & ids_39),
            "moses_1_30_and_1_39_together": len(ids_30 & ids_39),
        },
        "oct_2026_hits": oct_2026_hits,
        "key_talks": key_talks,
        "historical_literature_hits": lit_hits,
    }


def verify_essay() -> int:
    """Verify verbatim quotes and key counts in essay.md against evidence.json."""
    if not EVIDENCE_PATH.exists():
        raise FileNotFoundError(f"Missing {EVIDENCE_PATH}; run without --verify first.")
    data = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    essay_text = ESSAY_PATH.read_text(encoding="utf-8")
    norm_essay = re.sub(r"\s+", " ", essay_text.replace("**", ""))
    norm_ev = re.sub(r"\s+", " ", json.dumps(data, ensure_ascii=False))

    checks = [
        ("moses_1_30", "Tell me, I pray thee, why these things are so, and by what thou madest them?" in norm_essay and "Tell me, I pray thee, why these things are so, and by what thou madest them?" in norm_ev),
        ("moses_1_31", "For mine own purpose have I made these things. Here is wisdom and it remaineth in me." in norm_essay and "For mine own purpose have I made these things. Here is wisdom and it remaineth in me." in norm_ev),
        ("moses_1_32", "And by the word of my power, have I created them, which is mine Only Begotten Son, who is full of grace and truth." in norm_essay and "And by the word of my power, have I created them, which is mine Only Begotten Son, who is full of grace and truth." in norm_ev),
        ("moses_1_33", "And worlds without number have I created; and I also created them for mine own purpose; and by the Son I created them, which is mine Only Begotten." in norm_essay and "And worlds without number have I created; and I also created them for mine own purpose; and by the Son I created them, which is mine Only Begotten." in norm_ev),
        ("moses_1_36", "Be merciful unto thy servant, O God, and tell me concerning this earth, and the inhabitants thereof, and also the heavens, and then thy servant will be content." in norm_essay and "Be merciful unto thy servant, O God, and tell me concerning this earth, and the inhabitants thereof, and also the heavens, and then thy servant will be content." in norm_ev),
        ("moses_1_38", "And as one earth shall pass away, and the heavens thereof even so shall another come; and there is no end to my works, neither to my words." in norm_essay and "And as one earth shall pass away, and the heavens thereof even so shall another come; and there is no end to my works, neither to my words." in norm_ev),
        ("moses_1_39", "For behold, this is my work and my glory—to bring to pass the immortality and eternal life of man." in norm_essay and "For behold, this is my work and my glory—to bring to pass the immortality and eternal life of man." in norm_ev),
        ("co_occurrence_counts", data["co_occurrence"]["moses_1_39_total"] == 385 and data["co_occurrence"]["moses_1_31_and_1_39_together"] == 19),
        ("wakolo_2026", "In other words, he wanted to understand the purpose." in norm_essay and "In other words, he wanted to understand the purpose." in norm_ev),
        ("lee_1973", "The Lord’s eternal purpose with respect to his plan of salvation was declared to Moses:" in norm_essay and "The Lord’s eternal purpose with respect to his plan of salvation was declared to Moses:" in norm_ev),
        ("maxwell_1986", "Through Moses, God described His purpose:" in norm_essay and "Through Moses, God described His purpose:" in norm_ev),
        ("scott_2014", "God’s purpose is 'to bring to pass the immortality and eternal life of man.'" in norm_essay and "God’s purpose is “to bring to pass the immortality and eternal life of man.”" in norm_ev),
        ("eyring_2016", "God has said that His purpose is 'to bring to pass the immortality and eternal life of man'" in norm_essay and "God has said that His purpose is “to bring to pass the immortality and eternal life of man”" in norm_ev),
        ("cook_2017", "proclaimed His true purpose:" in norm_essay and "proclaimed His true purpose:" in norm_ev),
        ("ballard_1988", "For mine own purpose have I made these things." in norm_essay and "For mine own purpose have I made these things." in norm_ev),
    ]

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and verify evidence for Essay 02.")
    parser.add_argument("--verify", action="store_true", help="Verify essay.md against evidence.json.")
    args = parser.parse_args()

    if args.verify:
        raise SystemExit(verify_essay())

    data = build_evidence()
    EVIDENCE_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {EVIDENCE_PATH}")
    print("  co_occurrence:", data["co_occurrence"])
    print("  oct_2026_hits:", len(data["oct_2026_hits"]))
    print("  key_talks:", list(data["key_talks"].keys()))


if __name__ == "__main__":
    main()
