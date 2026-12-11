"""Reproducible primary-source extraction for Essay 03: Weak Things Made Strong."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from bom_essays.corpus import CitationIndex, HistoricalEditions, StandardWorks

ESSAY_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = ESSAY_DIR / "evidence.json"
ESSAY_PATH = ESSAY_DIR / "essay.md"

TARGET_SOURCE_CITATIONS = (
    "GC 2011-10:120",
    "GC 2014-10:56",
    "GC 2017-10:36",
    "GC 2018-04:21",
    "GC 2022-04:50",
)


def _extract_windows(text: str, regex: re.Pattern[str], window: int = 600) -> list[str]:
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
    """Extract Ether 12:23-29, biblical/D&C parallels, edition diffs, and GC metrics."""
    sw = StandardWorks()
    he = HistoricalEditions()
    ci = CitationIndex()

    core_refs = {
        "bom": [
            *[f"Ether 12:{n}" for n in range(23, 30)],
            "Mormon 8:12",
            "Mormon 9:31",
            "2 Nephi 3:13",
        ],
        "nt": [
            *[f"1 Corinthians 1:{n}" for n in range(26, 30)],
            *[f"2 Corinthians 12:{n}" for n in range(7, 11)],
            "Hebrews 11:34",
        ],
        "dc": [
            "D&C 1:19",
            "D&C 1:20",
            "D&C 35:13",
            "D&C 124:1",
            "D&C 133:58",
            "D&C 133:59",
        ],
        "pgp": [
            "Moses 6:31",
            "Moses 6:32",
        ],
        "ot": [
            "Exodus 4:10",
            "Exodus 4:11",
            "Jeremiah 1:6",
            "Jeremiah 1:7",
            "1 Samuel 3:1",
            "1 Samuel 16:7",
        ],
    }
    core_verses: dict[str, dict[str, str]] = {
        vol: {ref: sw.get_verse(vol, ref) for ref in refs}
        for vol, refs in core_refs.items()
    }

    ether_12_27_diff = he.diff_verse("ether", 12, 27)

    # Citation counts for Ether 12:23-28
    talks_by_verse: dict[int, list[dict[str, Any]]] = {}
    citation_counts: dict[str, Any] = {}
    for vs in range(23, 29):
        rows = ci.citations_for_verse("Ether", 12, vs)
        talks_by_verse[vs] = rows
        uniq = {r["talk_id"] for r in rows}
        citation_counts[f"Ether 12:{vs}"] = {
            "distinct_talks": len(uniq),
            "raw_rows": len(rows),
        }

    ids_23 = {r["talk_id"] for r in talks_by_verse[23]}
    ids_25 = {r["talk_id"] for r in talks_by_verse[25]}
    ids_26 = {r["talk_id"] for r in talks_by_verse[26]}
    ids_27 = {r["talk_id"] for r in talks_by_verse[27]}

    oct_2026_hits = [
        h
        for h in ci.search_talks(r"Ether\s*12:27|weak things become strong", include_oct_2026=True)
        if h.get("date") == "2026-10"
    ]

    focus_re = re.compile(
        r"Ether\s*12:27|weak things become strong|weakness|weaknesses|grace is sufficient",
        re.IGNORECASE,
    )
    by_citation = {r["source_citation"]: r for r in talks_by_verse[27]}
    key_talks: dict[str, Any] = {}
    for cite in TARGET_SOURCE_CITATIONS:
        meta = by_citation.get(cite)
        if meta is None:
            raise KeyError(f"Expected citation {cite!r} not found in Ether 12:27 citations")
        full = ci.get_talk(int(meta["talk_id"]))
        key_talks[cite] = {
            "talk_id": full["talk_id"],
            "date": full["date"],
            "speaker": full["speaker"],
            "title": full["title"],
            "source_citation": full["source_citation"],
            "url": full["url"],
            "excerpts": _extract_windows(full["clean_text"], focus_re, window=550),
        }

    return {
        "core_verses": core_verses,
        "ether_12_27_diff": ether_12_27_diff,
        "citation_counts": citation_counts,
        "co_occurrence": {
            "ether_12_27_distinct": len(ids_27),
            "with_12_23": len(ids_27 & ids_23),
            "with_12_25": len(ids_27 & ids_25),
            "with_12_26": len(ids_27 & ids_26),
        },
        "oct_2026_hits": oct_2026_hits,
        "key_talks": key_talks,
    }


def verify_essay() -> int:
    """Verify key quotes and counts in essay.md against evidence.json."""
    if not EVIDENCE_PATH.exists():
        raise FileNotFoundError(f"Missing {EVIDENCE_PATH}; run without --verify first.")
    data = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    essay_text = ESSAY_PATH.read_text(encoding="utf-8")
    norm_essay = re.sub(r"\s+", " ", essay_text.replace("**", ""))
    norm_ev = re.sub(r"\s+", " ", json.dumps(data, ensure_ascii=False))

    checks = [
        ("ether_12_24", "because of the awkwardness of our hands." in norm_essay and "because of the awkwardness of our hands." in norm_ev),
        ("ether_12_25", "when we write we behold our weakness, and stumble because of the placing of our words; and I fear lest the Gentiles shall mock at our words." in norm_essay and "when we write we behold our weakness, and stumble because of the placing of our words; and I fear lest the Gentiles shall mock at our words." in norm_ev),
        ("ether_12_26", "Fools mock, but they shall mourn; and my grace is sufficient for the meek, that they shall take no advantage of your weakness;" in norm_essay and "Fools mock, but they shall mourn; and my grace is sufficient for the meek, that they shall take no advantage of your weakness;" in norm_ev),
        ("ether_12_27", "I give unto men weakness that they may be humble; and my grace is sufficient for all men that humble themselves before me; for if they humble themselves before me, and have faith in me, then will I make weak things become strong unto them." in norm_essay and "I give unto men weakness that they may be humble; and my grace is sufficient for all men that humble themselves before me; for if they humble themselves before me, and have faith in me, then will I make weak things become strong unto them." in norm_ev),
        ("1_cor_1_27", "But God hath chosen the foolish things of the world to confound the wise; and God hath chosen the weak things of the world to confound the things which are mighty;" in norm_essay and "But God hath chosen the foolish things of the world to confound the wise; and God hath chosen the weak things of the world to confound the things which are mighty;" in norm_ev),
        ("2_cor_12_9", "My grace is sufficient for thee: for my strength is made perfect in weakness." in norm_essay and "My grace is sufficient for thee: for my strength is made perfect in weakness." in norm_ev),
        ("dc_1_19", "The weak things of the world shall come forth and break down the mighty and strong ones, that man should not counsel his fellow man, neither trust in the arm of flesh—" in norm_essay and "The weak things of the world shall come forth and break down the mighty and strong ones, that man should not counsel his fellow man, neither trust in the arm of flesh—" in norm_ev),
        ("dc_35_13", "Wherefore, I call upon the weak things of the world, those who are unlearned and despised, to thresh the nations by the power of my Spirit;" in norm_essay and "Wherefore, I call upon the weak things of the world, those who are unlearned and despised, to thresh the nations by the power of my Spirit;" in norm_ev),
        ("dc_124_1", "for unto this end have I raised you up, that I might show forth my wisdom through the weak things of the earth." in norm_essay and "for unto this end have I raised you up, that I might show forth my wisdom through the weak things of the earth." in norm_ev),
        ("citation_counts", data["co_occurrence"]["ether_12_27_distinct"] == 77 and data["co_occurrence"]["with_12_23"] == 1),
        ("uchtdorf_2011", "God wants to help us to eventually turn all of our weaknesses into strengths" in norm_essay and "God wants to help us to eventually turn all of our weaknesses into strengths" in norm_ev),
        ("uchtdorf_2014", "then the redeeming power of the Savior cannot heal them and make them strengths" in norm_essay and "then the redeeming power of the Savior cannot heal them and make them strengths" in norm_ev),
        ("christofferson_2017", "God will show us our flaws and failings, but He will also help us turn weakness into strength" in norm_essay and "God will show us our flaws and failings, but He will also help us turn weakness into strength" in norm_ev),
        ("hamilton_2022", "Our greatest weaknesses can become our greatest strengths." in norm_essay and "Our greatest weaknesses can become our greatest strengths." in norm_ev),
        ("d_and_c_133_59", "And by the weak things of the earth the Lord shall thresh the nations by the power of his Spirit." in norm_essay and "And by the weak things of the earth the Lord shall thresh the nations by the power of his Spirit." in norm_ev),
    ]

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and verify evidence for Essay 03.")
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
