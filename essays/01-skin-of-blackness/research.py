"""Reproducible primary-source extraction for Essay 01: The Skin of Blackness."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from bom_essays.corpus import CitationIndex, HistoricalEditions, HistoricalLiterature, StandardWorks

ESSAY_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = ESSAY_DIR / "evidence.json"
ESSAY_PATH = ESSAY_DIR / "essay.md"

ANIMAL_SKIN_GARMENT_REFS = {
    "1 Nephi 17:11",
    "Enos 1:20",
    "Alma 3:5",
    "Alma 43:20",
    "Alma 49:6",
    "3 Nephi 4:7",
}
NON_CURSE_FLESH_REFS = {"Mosiah 17:13", "Alma 20:29", "Alma 44:18"}
CURSE_SKIN_REFS = {
    "2 Nephi 5:21",
    "Jacob 3:5",
    "Jacob 3:8",
    "Jacob 3:9",
    "Alma 3:6",
    "3 Nephi 2:15",
}


def _categorize_skin_verse(ref: str) -> str:
    if ref in ANIMAL_SKIN_GARMENT_REFS:
        return "animal_skin_object_or_garment"
    if ref in NON_CURSE_FLESH_REFS:
        return "human_flesh_non_curse"
    if ref in CURSE_SKIN_REFS:
        return "lamanite_skin_color_curse_or_reversal"
    return "uncategorized"


def _era_bucket(corpus: str, year: int | None) -> str:
    if corpus in ("J", "T"):
        return "1839-1886_JoD_TPJS"
    if year is None:
        return "unknown"
    if year <= 1970:
        return "1942-1970_GC"
    if year <= 1999:
        return "1971-1999_GC"
    return "2000-2026_GC"


def _extract_paragraphs(text: str, regex: re.Pattern[str], window: int = 900) -> list[str]:
    """Return generous surrounding excerpts for every match without splitting words."""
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
    """Run all primary-source extractions across local corpora and return structured dict."""
    sw = StandardWorks()
    he = HistoricalEditions()
    ci = CitationIndex()
    hl = HistoricalLiterature()

    # 1. Complete Book of Mormon skin/skins lexical census
    skin_verses = sw.search("bom", r"\bskins?\b")
    skin_census = [
        {
            "reference": v.reference,
            "category": _categorize_skin_verse(v.reference),
            "text": v.text,
        }
        for v in skin_verses
    ]

    # 2. Core scriptural passages across BoM, PGP, OT
    core_refs = {
        "bom": [
            "1 Nephi 12:23",
            "1 Nephi 13:15",
            *[f"2 Nephi 5:{n}" for n in range(20, 26)],
            "2 Nephi 26:33",
            "2 Nephi 30:6",
            *[f"Jacob 3:{n}" for n in range(5, 11)],
            "Enos 1:20",
            *[f"Alma 3:{n}" for n in range(4, 20)],
            "Alma 23:18",
            *[f"3 Nephi 2:{n}" for n in range(14, 17)],
            "4 Nephi 1:10",
            "4 Nephi 1:17",
            "Mormon 5:15",
            "Mormon 5:17",
            "Mormon 9:6",
        ],
        "pgp": [
            "Moses 7:8",
            "Moses 7:12",
            "Moses 7:22",
            *[f"Abraham 1:{n}" for n in range(21, 28)],
        ],
        "ot": [
            "Job 30:30",
            "Lamentations 5:10",
            "Solomon's Song 1:5",
            "Solomon's Song 1:6",
        ],
    }
    core_verses: dict[str, dict[str, str]] = {}
    for vol, refs in core_refs.items():
        core_verses[vol] = {ref: sw.get_verse(vol, ref) for ref in refs}

    # 3. Eight-edition historical diffs (1830-2013)
    diff_targets = [
        ("2-nephi", 5, 21),
        ("2-nephi", 5, 22),
        ("2-nephi", 5, 23),
        ("2-nephi", 5, 24),
        ("2-nephi", 30, 6),
        ("jacob", 3, 5),
        ("jacob", 3, 8),
        ("jacob", 3, 9),
        ("alma", 3, 5),
        ("alma", 3, 6),
        *[("alma", 3, n) for n in range(14, 20)],
        ("3-nephi", 2, 14),
        ("3-nephi", 2, 15),
        ("3-nephi", 2, 16),
        ("mormon", 5, 15),
    ]
    edition_diffs = {}
    for slug, ch, vs in diff_targets:
        key = f"{slug} {ch}:{vs}"
        edition_diffs[key] = he.diff_verse(slug, ch, vs)

    # 4. Full citation timeline (1839-2026)
    citation_targets = [
        ("2 Nephi", 5, 21),
        ("2 Nephi", 5, 22),
        ("2 Nephi", 5, 23),
        ("2 Nephi", 5, 24),
        ("2 Nephi", 30, 6),
        ("Jacob", 3, 5),
        ("Jacob", 3, 8),
        ("Jacob", 3, 9),
        ("Alma", 3, 6),
        ("Alma", 3, 14),
        ("Alma", 3, 15),
        ("Alma", 3, 16),
        ("Alma", 3, 18),
        ("Alma", 3, 19),
        ("3 Nephi", 2, 15),
        ("3 Nephi", 2, 16),
        ("Mormon", 5, 15),
    ]
    citation_timeline: dict[str, Any] = {}
    for book, ch, vs in citation_targets:
        rows = ci.citations_for_verse(book, ch, vs)
        eras = {
            "1839-1886_JoD_TPJS": 0,
            "1942-1970_GC": 0,
            "1971-1999_GC": 0,
            "2000-2026_GC": 0,
        }
        for r in rows:
            b = _era_bucket(r["corpus"], r["year"])
            if b in eras:
                eras[b] += 1
        citation_timeline[f"{book} {ch}:{vs}"] = {
            "total": len(rows),
            "by_era": eras,
            "talks": rows,
        }

    # Check Oct 2026 GC explicitly for any relevant passages/citations
    oct_2026_hits = ci.search_talks(
        r"2\s*Nephi\s*5:21|Alma\s*3:6|3\s*Nephi\s*2:15|skin of blackness|dark skin|Lamanite|white and (?:a )?delightsome|pure and (?:a )?delightsome",
        include_oct_2026=True,
    )
    oct_2026_only = [h for h in oct_2026_hits if h.get("date") == "2026-10"]

    # 5. Full-text phrase timeline across all 7,695 talks + Oct 2026
    phrase_regex = (
        r"skin of blackness|dark skin|skins of the lamanites|skin became white|"
        r"white and (?:a )?delightsome|pure and (?:a )?delightsome"
    )
    phrase_hits = ci.search_talks(phrase_regex, context_chars=250, include_oct_2026=True)

    # 6. Generous verbatim excerpts for key historical talks
    key_talk_ids = [
        270064,
        270180,
        10019,
        20026,
        30050,
        40035,
        70053,
        110037,
        140012,
        180014,
        180023,
        200009,
        250017,
        293,
        298,
        394,
        479,
        594,
        823,
        1091,
        1263,
        1266,
        1778,
        3450,
        4193,
        5998,
        7274,
    ]
    focus_re = re.compile(
        r"skin|blackness|black|dark|white|pure|delightsome|loathsome|curse|cursed|"
        r"lamanite|indian|shades|complexion|mark|mix|seed|cain",
        re.IGNORECASE,
    )
    key_talks: dict[str, Any] = {}
    for tid in key_talk_ids:
        t = ci.get_talk(tid)
        excerpts = _extract_paragraphs(t["clean_text"], focus_re, window=700)
        key_talks[str(tid)] = {
            "talk_id": t["talk_id"],
            "corpus": t["corpus"],
            "date": t["date"],
            "speaker": t["speaker"],
            "title": t["title"],
            "source_citation": t["source_citation"],
            "url": t["url"],
            "excerpts": excerpts,
        }

    # 7. Historical LDS literature corpus broad scan
    lit_hits = hl.search(
        r"skin of blackness|dark skin|skins of the lamanites|skin became white|"
        r"white and (?:a )?delightsome|lamanite.{0,120}(?:curse|black|dark\s*skin|complexion|color)",
        context_chars=450,
    )

    return {
        "skin_census": skin_census,
        "core_verses": core_verses,
        "edition_diffs": edition_diffs,
        "citation_timeline": citation_timeline,
        "oct_2026_hits": oct_2026_only,
        "phrase_timeline": phrase_hits,
        "key_talks": key_talks,
        "historical_literature_hits": lit_hits,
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
        ("skin_census_count", len(data["skin_census"]) == 15),
        ("2_nephi_5_21", "as they were white, and exceedingly fair and delightsome, that they might not be enticing unto my people the Lord God did cause a skin of blackness to come upon them." in norm_essay and "as they were white, and exceedingly fair and delightsome, that they might not be enticing unto my people the Lord God did cause a skin of blackness to come upon them." in norm_ev),
        ("jacob_3_5", "whom ye hate because of their filthiness and the cursing which hath come upon their skins, are more righteous than you" in norm_essay and "whom ye hate because of their filthiness and the cursing which hath come upon their skins, are more righteous than you" in norm_ev),
        ("jacob_3_8", "their skins will be whiter than yours, when ye shall be brought with them before the throne of God." in norm_essay and "their skins will be whiter than yours, when ye shall be brought with them before the throne of God." in norm_ev),
        ("jacob_3_9", "that ye revile no more against them because of the darkness of their skins" in norm_essay and "that ye revile no more against them because of the darkness of their skins" in norm_ev),
        ("alma_3_5", "and they were naked, save it were skin which was girded about their loins" in norm_essay and "and they were naked, save it were skin which was girded about their loins" in norm_ev),
        ("alma_3_6", "And the skins of the Lamanites were dark, according to the mark which was set upon their fathers" in norm_essay and "And the skins of the Lamanites were dark, according to the mark which was set upon their fathers" in norm_ev),
        ("3_nephi_2_15", "And their curse was taken from them, and their skin became white like unto the Nephites;" in norm_essay and "And their curse was taken from them, and their skin became white like unto the Nephites;" in norm_ev),
        ("3_nephi_2_16", "And their young men and their daughters became exceeding fair" in norm_essay and "And their young men and their daughters became exceeding fair" in norm_ev),
        ("1_nephi_13_15", "they were white, and exceedingly fair and beautiful, like unto my people before they were slain." in norm_essay and "they were white, and exceedingly fair and beautiful, like unto my people before they were slain." in norm_ev),
        ("moses_7_8", "and there was a blackness came upon all the children of Canaan, that they were despised among all people." in norm_essay and "and there was a blackness came upon all the children of Canaan, that they were despised among all people." in norm_ev),
        ("moses_7_22", "save it was the seed of Cain, for the seed of Cain were black, and had not place among them." in norm_essay and "save it was the seed of Cain, for the seed of Cain were black, and had not place among them." in norm_ev),
        ("by_1853", "were it not so, you would never have seen them with dark, red skins. This is in consequence of the curse that has been placed upon them" in norm_essay and "were it not so, you would never have seen them with dark, red skins. This is in consequence of the curse that has been placed upon them" in norm_ev),
        ("by_1871", "Cain was cursed for this, with this black skin that there is so much said about." in norm_essay and "Cain was cursed for this, with this black skin that there is so much said about." in norm_ev),
        ("swk_1960", "it was evident she was several shades lighter than her parents—on the same reservation, in the same hogan, subject to the same sun and wind and weather." in norm_essay and "it was evident she was several shades lighter than her parents—on the same reservation, in the same hogan, subject to the same sun and wind and weather." in norm_ev),
        ("hunter_1970", "The latter group became dark or bronze colored, such as the American Indians." in norm_essay and "The latter group became dark or bronze colored, such as the American Indians." in norm_ev),
        ("zelph_hocl", "a white Lamanite, a large, thick-set man, and a man of God." in norm_essay),
    ]

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and verify evidence for Essay 01.")
    parser.add_argument("--verify", action="store_true", help="Verify essay.md against evidence.json.")
    args = parser.parse_args()

    if args.verify:
        raise SystemExit(verify_essay())

    data = build_evidence()
    EVIDENCE_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {EVIDENCE_PATH}")
    print(f"  skin_census: {len(data['skin_census'])} verses")
    print(f"  edition_diffs: {len(data['edition_diffs'])} verses")
    print(f"  citation_timeline: {len(data['citation_timeline'])} verses")
    print(f"  phrase_timeline: {len(data['phrase_timeline'])} talks")
    print(f"  oct_2026_hits: {len(data['oct_2026_hits'])} talks")
    print(f"  key_talks: {len(data['key_talks'])} talks")
    print(f"  historical_literature_hits: {len(data['historical_literature_hits'])} chapters")


if __name__ == "__main__":
    main()
