"""Reproducible primary-source extraction for Essay 04: When All Things Must Fail."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from bom_essays.corpus import CitationIndex, StandardWorks

ESSAY_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = ESSAY_DIR / "evidence.json"
ESSAY_PATH = ESSAY_DIR / "essay.md"


def build_evidence() -> dict[str, Any]:
    """Extract Moroni 7, Mormon 3/5/6, 1 Cor 13, and citation co-occurrence metrics."""
    sw = StandardWorks()
    ci = CitationIndex()

    core_verses = {
        "bom": {
            "Moroni 7:1": sw.get_verse("bom", "Moroni 7:1"),
            **{v.reference: v.text for v in sw.get_range("bom", "Moroni 7", 40, 48)},
            **{v.reference: v.text for v in sw.get_range("bom", "Mormon 3", 10, 16)},
            **{v.reference: v.text for v in sw.get_range("bom", "Mormon 5", 1, 5)},
            **{v.reference: v.text for v in sw.get_range("bom", "Mormon 6", 16, 22)},
            **{v.reference: v.text for v in sw.get_range("bom", "Moroni 9", 18, 22)},
        },
        "nt": {
            **{v.reference: v.text for v in sw.get_range("nt", "1 Corinthians 13", 8, 13)},
        },
    }

    rows_moro746 = ci.citations_for_verse("Moroni", 7, 46)
    rows_morm312 = ci.citations_for_verse("Mormon", 3, 12)
    rows_morm502 = ci.citations_for_verse("Mormon", 5, 2)

    ids_moro746 = {r["talk_id"] for r in rows_moro746}
    ids_morm312 = {r["talk_id"] for r in rows_morm312}
    ids_morm502 = {r["talk_id"] for r in rows_morm502}

    oct_2026_hits = [
        h
        for h in ci.search_talks(r"Moroni\s*7:46|Mormon\s*3:12|Mormon\s*5:2", include_oct_2026=True)
        if h.get("date") == "2026-10"
    ]

    return {
        "core_verses": core_verses,
        "citations": {
            "Moroni 7:46": {"distinct_talks": len(ids_moro746)},
            "Mormon 3:12": {"distinct_talks": len(ids_morm312), "talks": rows_morm312},
            "Mormon 5:2": {"distinct_talks": len(ids_morm502), "talks": rows_morm502},
        },
        "co_occurrence": {
            "moroni_7_46_and_mormon_3_12": len(ids_moro746 & ids_morm312),
            "moroni_7_46_and_mormon_5_2": len(ids_moro746 & ids_morm502),
            "mormon_3_12_and_mormon_5_2": len(ids_morm312 & ids_morm502),
            "all_three": len(ids_moro746 & ids_morm312 & ids_morm502),
        },
        "oct_2026_hits": oct_2026_hits,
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
        ("moroni_7_46", "if ye have not charity, ye are nothing, for charity never faileth. Wherefore, cleave unto charity, which is the greatest of all, for all things must fail—" in norm_essay and "if ye have not charity, ye are nothing, for charity never faileth. Wherefore, cleave unto charity, which is the greatest of all, for all things must fail—" in norm_ev),
        ("moroni_7_47", "But charity is the pure love of Christ, and it endureth forever;" in norm_essay and "But charity is the pure love of Christ, and it endureth forever;" in norm_ev),
        ("1_cor_13_8", "Charity never faileth: but whether there be prophecies, they shall fail; whether there be tongues, they shall cease; whether there be knowledge, it shall vanish away." in norm_essay and "Charity never faileth: but whether there be prophecies, they shall fail; whether there be tongues, they shall cease; whether there be knowledge, it shall vanish away." in norm_ev),
        ("1_cor_13_13", "And now abideth faith, hope, charity, these three; but the greatest of these is charity." in norm_essay and "And now abideth faith, hope, charity, these three; but the greatest of these is charity." in norm_ev),
        ("mormon_3_12", "had loved them, according to the love of God which was in me, with all my heart; and my soul had been poured out in prayer unto my God all the day long for them; nevertheless, it was without faith, because of the hardness of their hearts." in norm_essay and "had loved them, according to the love of God which was in me, with all my heart; and my soul had been poured out in prayer unto my God all the day long for them; nevertheless, it was without faith, because of the hardness of their hearts." in norm_ev),
        ("mormon_5_1", "I did go forth among the Nephites, and did repent of the oath which I had made that I would no more assist them; and they gave me command again of their armies, for they looked upon me as though I could deliver them from their afflictions." in norm_essay and "I did go forth among the Nephites, and did repent of the oath which I had made that I would no more assist them; and they gave me command again of their armies, for they looked upon me as though I could deliver them from their afflictions." in norm_ev),
        ("mormon_5_2", "But behold, I was without hope, for I knew the judgments of the Lord which should come upon them; for they repented not of their iniquities, but did struggle for their lives without calling upon that Being who created them." in norm_essay and "But behold, I was without hope, for I knew the judgments of the Lord which should come upon them; for they repented not of their iniquities, but did struggle for their lives without calling upon that Being who created them." in norm_ev),
        ("mormon_6_17", "O ye fair ones, how could ye have departed from the ways of the Lord!" in norm_essay and "O ye fair ones, how could ye have departed from the ways of the Lord!" in norm_ev),
        ("citation_counts", data["citations"]["Moroni 7:46"]["distinct_talks"] == 61 and data["citations"]["Mormon 3:12"]["distinct_talks"] == 2 and data["citations"]["Mormon 5:2"]["distinct_talks"] == 1 and data["co_occurrence"]["moroni_7_46_and_mormon_3_12"] == 0 and data["co_occurrence"]["moroni_7_46_and_mormon_5_2"] == 0),
    ]

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and verify evidence for Essay 04.")
    parser.add_argument("--verify", action="store_true", help="Verify essay.md against evidence.json.")
    args = parser.parse_args()

    if args.verify:
        raise SystemExit(verify_essay())

    data = build_evidence()
    EVIDENCE_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {EVIDENCE_PATH}")
    print("  citations:", {k: v["distinct_talks"] for k, v in data["citations"].items()})
    print("  co_occurrence:", data["co_occurrence"])
    print("  oct_2026_hits:", len(data["oct_2026_hits"]))


if __name__ == "__main__":
    main()
