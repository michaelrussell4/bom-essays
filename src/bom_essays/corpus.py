"""Reusable corpus readers for Book of Mormon and LDS primary-source essays."""

from __future__ import annotations

import html
import json
import re
import sqlite3
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
RESOURCES_DIR = REPO_ROOT / "resources"

EDITIONS = ("1830", "1837", "1840", "1841", "1879", "1920", "1981", "2013")

VOLUME_FILES = {
    "book-of-mormon": "book-of-mormon.json",
    "bom": "book-of-mormon.json",
    "doctrine-and-covenants": "doctrine-and-covenants.json",
    "dc": "doctrine-and-covenants.json",
    "pearl-of-great-price": "pearl-of-great-price.json",
    "pgp": "pearl-of-great-price.json",
    "old-testament": "old-testament.json",
    "ot": "old-testament.json",
    "new-testament": "new-testament.json",
    "nt": "new-testament.json",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _strip_html(raw_html: str) -> str:
    """Convert HTML talk bodies into normalized plain text."""
    text = _TAG_RE.sub(" ", raw_html)
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _extract_snippets(text: str, regex: re.Pattern[str], context_chars: int = 250) -> list[str]:
    """Return contextual excerpts around every match of regex in text."""
    snippets: list[str] = []
    for match in regex.finditer(text):
        start = max(0, match.start() - context_chars)
        end = min(len(text), match.end() + context_chars)
        snippets.append(text[start:end].strip())
    return snippets


@dataclass(frozen=True)
class VerseRecord:
    """A single canonical verse from the Standard Works."""

    volume: str
    reference: str
    verse: int
    text: str


class StandardWorks:
    """Reader for the five JSON Standard Works in resources/lds-standard-works."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or (RESOURCES_DIR / "lds-standard-works")
        self._cache: dict[str, list[VerseRecord]] = {}

    def _load_volume(self, volume: str) -> list[VerseRecord]:
        key = volume.lower()
        filename = VOLUME_FILES.get(key)
        if filename is None:
            raise ValueError(f"Unknown volume {volume!r}. Expected one of {sorted(VOLUME_FILES)}")
        if filename in self._cache:
            return self._cache[filename]

        data = json.loads((self.base_dir / filename).read_text(encoding="utf-8"))
        records: list[VerseRecord] = []
        if "books" in data:
            for book in data["books"]:
                for chapter in book["chapters"]:
                    for v in chapter["verses"]:
                        records.append(VerseRecord(filename, v["reference"], int(v["verse"]), v["text"]))
        elif "sections" in data:
            for section in data["sections"]:
                for v in section["verses"]:
                    records.append(VerseRecord(filename, v["reference"], int(v["verse"]), v["text"]))
        self._cache[filename] = records
        return records

    def verses(self, volume: str) -> list[VerseRecord]:
        """Return all VerseRecord items for a canonical volume."""
        return list(self._load_volume(volume))

    def get_verse(self, volume: str, reference: str) -> str:
        """Look up exact verse text by canonical reference (e.g., '2 Nephi 5:21')."""
        target = reference.strip().lower()
        for rec in self._load_volume(volume):
            if rec.reference.lower() == target:
                return rec.text
        raise KeyError(f"Reference {reference!r} not found in {volume!r}")

    def get_range(self, volume: str, book_and_chapter: str, start_v: int, end_v: int) -> list[VerseRecord]:
        """Return an inclusive verse range (e.g., ('2 Nephi 5', 20, 25))."""
        prefix = f"{book_and_chapter.strip().lower()}:"
        return [
            rec
            for rec in self._load_volume(volume)
            if rec.reference.lower().startswith(prefix) and start_v <= rec.verse <= end_v
        ]

    def search(self, volume: str, pattern: str | re.Pattern[str]) -> list[VerseRecord]:
        """Return all verses in a volume matching a regex pattern."""
        regex = re.compile(pattern, re.IGNORECASE) if isinstance(pattern, str) else pattern
        return [rec for rec in self._load_volume(volume) if regex.search(rec.text)]


class HistoricalEditions:
    """Reader and differ for the eight digitized Book of Mormon editions (1830-2013)."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or (RESOURCES_DIR / "bom-historical-editions" / "editions")

    def get_verse(self, edition: str, book_slug: str, chapter: int, verse: int) -> str:
        """Return exact verse text for a given edition, book slug, chapter, and verse."""
        path = self.base_dir / edition / book_slug / f"{chapter}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data["verses"]:
            if int(item["verse"]) == verse:
                return str(item["text"])
        raise KeyError(f"Verse {book_slug} {chapter}:{verse} not found in edition {edition}")

    def diff_verse(
        self,
        book_slug: str,
        chapter: int,
        verse: int,
        editions: tuple[str, ...] = EDITIONS,
    ) -> list[dict[str, Any]]:
        """Group consecutive editions sharing identical text for a verse."""
        groups: list[dict[str, Any]] = []
        for ed in editions:
            text = self.get_verse(ed, book_slug, chapter, verse)
            if groups and groups[-1]["text"] == text:
                groups[-1]["editions"].append(ed)
            else:
                groups.append({"editions": [ed], "text": text})
        return groups


class CitationIndex:
    """Reader for BYU Scripture Citation Index (1839-2026-04) and Oct 2026 GC JSON."""

    def __init__(
        self,
        core_db: Path | None = None,
        content_db: Path | None = None,
        oct_2026_json: Path | None = None,
    ) -> None:
        sci_dir = RESOURCES_DIR / "scripture-citation-index"
        self.core_db_path = core_db or (sci_dir / "core.53.db")
        self.content_db_path = content_db or (sci_dir / "content.53.db")
        self.oct_2026_path = oct_2026_json or (RESOURCES_DIR / "general-conference" / "2026-10.json")

    def _connect_core(self) -> sqlite3.Connection:
        return sqlite3.connect(self.core_db_path)

    def _connect_content(self) -> sqlite3.Connection:
        return sqlite3.connect(self.content_db_path)

    @staticmethod
    def _format_source_citation(
        corpus: str,
        conf_year: int | None,
        conf_annual: str | None,
        conf_page: int | None,
        jod_vol: int | None,
        jod_page: int | None,
        stpjs_page: int | None,
    ) -> str:
        if corpus == "J" and jod_vol is not None:
            return f"JD {jod_vol}:{jod_page}" if jod_page is not None else f"JD {jod_vol}"
        if corpus == "T" and stpjs_page is not None:
            return f"TPJS {stpjs_page}"
        if conf_year is not None:
            month = "04" if conf_annual == "A" else "10"
            base = f"GC {conf_year}-{month}"
            return f"{base}:{conf_page}" if conf_page is not None else base
        return corpus

    def _load_oct_2026_talks(self) -> list[dict[str, Any]]:
        if not self.oct_2026_path.exists():
            return []
        data = json.loads(self.oct_2026_path.read_text(encoding="utf-8"))
        talks: list[dict[str, Any]] = []
        for session in data.get("sessions", []):
            for t in session.get("talks", []):
                talks.append(
                    {
                        "talk_id": f"2026-10:{t.get('slug', t.get('sequence'))}",
                        "corpus": "G",
                        "date": "2026-10",
                        "year": 2026,
                        "speaker": t.get("speaker", ""),
                        "title": (t.get("title") or "").strip(),
                        "source_citation": "GC 2026-10",
                        "url": t.get("url", ""),
                        "clean_text": _strip_html(t.get("body_html", "")),
                    }
                )
        return talks

    def citations_for_verse(self, book_toc_name: str, chapter: int, verse: int) -> list[dict[str, Any]]:
        """Return every indexed talk citing the specified canonical verse (1839-2026-04)."""
        with self._connect_core() as conn:
            row = conn.execute(
                "SELECT ID FROM book WHERE TOCName = ? OR CiteFull = ?",
                (book_toc_name, book_toc_name),
            ).fetchone()
            if row is None:
                raise KeyError(f"Book {book_toc_name!r} not found in citation index")
            book_id = row[0]

            rows = conn.execute(
                """
                SELECT DISTINCT
                    t.ID,
                    t.Corpus,
                    t.Date,
                    TRIM(COALESCE(s.GivenNames, '') || ' ' || COALESCE(s.LastNames, '')) AS speaker,
                    t.Title,
                    ci.Verses,
                    c.Year,
                    c.Annual,
                    ct.StartPageNum,
                    jd.Volume,
                    jd.StartPageNum,
                    st.Page,
                    t.URL
                FROM citation ci
                JOIN talk t ON t.ID = ci.TalkID
                LEFT JOIN speaker s ON s.ID = t.SpeakerID
                LEFT JOIN conference_talk ct ON ct.TalkID = t.ID
                LEFT JOIN conf_session cs ON cs.ID = ct.SessionID
                LEFT JOIN conference c ON c.ID = cs.ConferenceID
                LEFT JOIN jod_discourse jd ON jd.TalkID = t.ID
                LEFT JOIN stpjs_page st ON st.TalkID = t.ID
                WHERE ci.BookID = ? AND ci.Chapter = ? AND ci.MinVerse <= ? AND ci.MaxVerse >= ?
                ORDER BY COALESCE(t.Date, '0000'), t.ID
                """,
                (book_id, chapter, verse, verse),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            date_str = r[2]
            year = r[6] if r[6] is not None else (int(date_str[:4]) if date_str else None)
            results.append(
                {
                    "talk_id": r[0],
                    "corpus": r[1],
                    "date": date_str,
                    "year": year,
                    "speaker": r[3],
                    "title": r[4] or "",
                    "verses": r[5] or "",
                    "source_citation": self._format_source_citation(
                        r[1], r[6], r[7], r[8], r[9], r[10], r[11]
                    ),
                    "url": r[12] or "",
                }
            )
        return results

    def _metadata_map(self) -> dict[int, dict[str, Any]]:
        with self._connect_core() as conn:
            rows = conn.execute(
                """
                SELECT
                    t.ID,
                    t.Corpus,
                    t.Date,
                    TRIM(COALESCE(s.GivenNames, '') || ' ' || COALESCE(s.LastNames, '')) AS speaker,
                    t.Title,
                    c.Year,
                    c.Annual,
                    ct.StartPageNum,
                    jd.Volume,
                    jd.StartPageNum,
                    st.Page,
                    t.URL
                FROM talk t
                LEFT JOIN speaker s ON s.ID = t.SpeakerID
                LEFT JOIN conference_talk ct ON ct.TalkID = t.ID
                LEFT JOIN conf_session cs ON cs.ID = ct.SessionID
                LEFT JOIN conference c ON c.ID = cs.ConferenceID
                LEFT JOIN jod_discourse jd ON jd.TalkID = t.ID
                LEFT JOIN stpjs_page st ON st.TalkID = t.ID
                """
            ).fetchall()

        meta: dict[int, dict[str, Any]] = {}
        for r in rows:
            date_str = r[2]
            year = r[5] if r[5] is not None else (int(date_str[:4]) if date_str else None)
            meta[int(r[0])] = {
                "talk_id": int(r[0]),
                "corpus": r[1],
                "date": date_str,
                "year": year,
                "speaker": r[3],
                "title": r[4] or "",
                "source_citation": self._format_source_citation(
                    r[1], r[5], r[6], r[7], r[8], r[9], r[10]
                ),
                "url": r[11] or "",
            }
        return meta

    def get_talk_text(self, talk_id: int) -> str:
        """Decompress and strip HTML for a single talk ID from content.53.db."""
        with self._connect_content() as conn:
            row = conn.execute("SELECT Text FROM talkbody WHERE TalkID = ?", (talk_id,)).fetchone()
        if row is None or not row[0]:
            raise KeyError(f"TalkID {talk_id} not found in content database")
        raw = zlib.decompress(row[0][2:]).decode("utf-8", errors="replace")
        return _strip_html(raw)

    def get_talk(self, talk_id: int) -> dict[str, Any]:
        """Return full metadata plus clean_text for a single talk ID."""
        meta = self._metadata_map().get(talk_id)
        if meta is None:
            raise KeyError(f"TalkID {talk_id} not found in core database")
        return {**meta, "clean_text": self.get_talk_text(talk_id)}

    def search_talks(
        self,
        pattern: str | re.Pattern[str],
        context_chars: int = 250,
        include_oct_2026: bool = True,
    ) -> list[dict[str, Any]]:
        """Full-text regex search across all 7,695 DB talks plus Oct 2026 General Conference."""
        regex = re.compile(pattern, re.IGNORECASE) if isinstance(pattern, str) else pattern
        meta_map = self._metadata_map()
        hits: list[dict[str, Any]] = []

        with self._connect_content() as conn:
            for tid, blob in conn.execute("SELECT TalkID, Text FROM talkbody"):
                if not blob:
                    continue
                raw = zlib.decompress(blob[2:]).decode("utf-8", errors="replace")
                clean = _strip_html(raw)
                if not regex.search(clean):
                    continue
                meta = meta_map.get(int(tid), {"talk_id": int(tid), "date": None, "corpus": "?", "speaker": "", "title": "", "source_citation": ""})
                hits.append(
                    {
                        **meta,
                        "matches": sorted({m.group(0).lower() for m in regex.finditer(clean)}),
                        "snippets": _extract_snippets(clean, regex, context_chars),
                    }
                )

        if include_oct_2026:
            for talk in self._load_oct_2026_talks():
                clean = talk["clean_text"]
                if not regex.search(clean):
                    continue
                hits.append(
                    {
                        **{k: v for k, v in talk.items() if k != "clean_text"},
                        "matches": sorted({m.group(0).lower() for m in regex.finditer(clean)}),
                        "snippets": _extract_snippets(clean, regex, context_chars),
                    }
                )

        hits.sort(key=lambda item: (item.get("date") or "0000", str(item.get("talk_id"))))
        return hits


class HistoricalLiterature:
    """Reader for the 71 digitized historical LDS works in resources/lds-historical-literature/clean."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or (RESOURCES_DIR / "lds-historical-literature" / "clean")

    def iter_chapters(self) -> Iterator[dict[str, Any]]:
        """Stream chapter JSON objects across all 71 historical LDS volumes."""
        for path in sorted(self.base_dir.glob("*.jsonl")):
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    record["_source_file"] = path.name
                    yield record

    def search(self, pattern: str | re.Pattern[str], context_chars: int = 250) -> list[dict[str, Any]]:
        """Search all 71 historical books and return chapter matches with excerpts."""
        regex = re.compile(pattern, re.IGNORECASE) if isinstance(pattern, str) else pattern
        hits: list[dict[str, Any]] = []
        for ch in self.iter_chapters():
            text = ch.get("text", "")
            if not regex.search(text):
                continue
            hits.append(
                {
                    "book_title": ch.get("book_title", ""),
                    "author": ch.get("author", ""),
                    "chapter_title": ch.get("chapter_title", ""),
                    "source_file": ch.get("_source_file", ""),
                    "snippets": _extract_snippets(text.replace("\n", " "), regex, context_chars),
                }
            )
        return hits
