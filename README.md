# bom-essays

**Live Static Site:** [https://michaelrussell4.github.io/bom-essays/](https://michaelrussell4.github.io/bom-essays/)

A primary-source research workspace, Python (`uv`) toolkit, and static site for producing evidence-driven essays on Book of Mormon texts, textual history, and Latter-day Saint doctrinal evolution.

> **AI Authorship & Transparency Disclosure:** This project utilizes AI to research primary-source corpora, draft the essays, write the Python analysis toolkit, and build and deploy the static website under the direction of the repository owner (`michaelrussell4`). The owner directs the topics and perspectives to explore, reviews outputs, and publishes the repository, and explicitly does **not** claim full personal credit for authorship or implementation.

## Corpora in `resources/` (Local Only)

The offline primary-source corpora live in `resources/` and are excluded from Git (`.gitignore`) because the dataset exceeds 390 MB and includes individual database/JSONL files over GitHub's 100 MB limit:

- **`resources/lds-standard-works/`**: Complete JSON editions of the Book of Mormon, Doctrine and Covenants, Pearl of Great Price, Old Testament, and New Testament.
- **`resources/bom-historical-editions/`**: Verse-by-verse digitized text of eight historical Book of Mormon editions (`1830`, `1837`, `1840`, `1841`, `1879`, `1920`, `1981`, `2013`).
- **`resources/scripture-citation-index/`**: BYU Scripture Citation Index SQLite databases (`core.53.db` and `content.53.db`), containing 7,695 indexed talks and 126,100 scripture citations across the *Journal of Discourses* (1839–1886), *Teachings of the Prophet Joseph Smith*, and General Conference (1942–April 2026).
- **`resources/general-conference/`**: Recent General Conference JSON (`2026-10.json`).
- **`resources/lds-historical-literature/`**: 71 digitized 19th- and early-20th-century LDS books (~6 million words) in normalized JSONL format (`clean/*.jsonl`).
- **`resources/bom-onomasticon/`**: Book of Mormon onomasticon datasets.

## Reusable Python Toolkit (`src/bom_essays/`)

The `bom_essays.corpus` module exposes `StandardWorks`, `HistoricalEditions`, `CitationIndex`, and `HistoricalLiterature`, while `bom_essays.site` provides `build_site` to render all `essays/*/essay.md` files into a static HTML site:

```bash
uv run bom-essays --help
uv run bom-essays verse bom "2 Nephi 5:21"
uv run bom-essays diff 2-nephi 30 6
uv run bom-essays citations "2 Nephi" 5 21
uv run bom-essays search-talks "skin of blackness"
uv run bom-essays search-lit "white Lamanite"
uv run bom-essays search-scriptures bom "\bskins?\b"
uv run bom-essays build-site --out dist --base-url /bom-essays
```

## Static Site & GitHub Pages Deployment

Pushing to `main` triggers [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml), which installs dependencies with `uv`, runs `uv run bom-essays build-site --out dist --base-url /bom-essays`, and deploys `dist/` to GitHub Pages automatically.

## Essays

1. **[The Skin of Blackness: Textual Proof, Prophetic Consensus, and the Modern Retreat from a Literal Book of Mormon Curse](essays/01-skin-of-blackness/essay.md)**
   - Live essay: [https://michaelrussell4.github.io/bom-essays/essays/01-skin-of-blackness/](https://michaelrussell4.github.io/bom-essays/essays/01-skin-of-blackness/)
   - Metadata: [`essays/01-skin-of-blackness/meta.json`](essays/01-skin-of-blackness/meta.json)
   - Reproducible extraction & verification script: [`essays/01-skin-of-blackness/research.py`](essays/01-skin-of-blackness/research.py)
   - Verified primary-source dataset: [`essays/01-skin-of-blackness/evidence.json`](essays/01-skin-of-blackness/evidence.json)
   - Reproduce & verify locally (requires `resources/`):
     ```bash
     uv run python essays/01-skin-of-blackness/research.py
     uv run python essays/01-skin-of-blackness/research.py --verify
     ```

2. **[Work and Glory Is Not Purpose: Why Moses 1:39 Describes What God Does—Not Why He Does It](essays/02-work-and-glory-not-purpose/essay.md)**
   - Live essay: [https://michaelrussell4.github.io/bom-essays/essays/02-work-and-glory-not-purpose/](https://michaelrussell4.github.io/bom-essays/essays/02-work-and-glory-not-purpose/)
   - Metadata: [`essays/02-work-and-glory-not-purpose/meta.json`](essays/02-work-and-glory-not-purpose/meta.json)
   - Reproducible extraction & verification script: [`essays/02-work-and-glory-not-purpose/research.py`](essays/02-work-and-glory-not-purpose/research.py)
   - Verified primary-source dataset: [`essays/02-work-and-glory-not-purpose/evidence.json`](essays/02-work-and-glory-not-purpose/evidence.json)
   - Reproduce & verify locally (requires `resources/`):
     ```bash
     uv run python essays/02-work-and-glory-not-purpose/research.py
     uv run python essays/02-work-and-glory-not-purpose/research.py --verify
     ```

3. **[Weak Things Made Strong: Why Ether 12:27 Is About God Working Through Weakness—Not Turning Your Flaws Into Personal Strengths](essays/03-weak-things-become-strong/essay.md)**
   - Live essay: [https://michaelrussell4.github.io/bom-essays/essays/03-weak-things-become-strong/](https://michaelrussell4.github.io/bom-essays/essays/03-weak-things-become-strong/)
   - Metadata: [`essays/03-weak-things-become-strong/meta.json`](essays/03-weak-things-become-strong/meta.json)
   - Reproducible extraction & verification script: [`essays/03-weak-things-become-strong/research.py`](essays/03-weak-things-become-strong/research.py)
   - Verified primary-source dataset: [`essays/03-weak-things-become-strong/evidence.json`](essays/03-weak-things-become-strong/evidence.json)
   - Reproduce & verify locally (requires `resources/`):
     ```bash
     uv run python essays/03-weak-things-become-strong/research.py
     uv run python essays/03-weak-things-become-strong/research.py --verify
     ```

4. **[When All Things Must Fail: Reading Moroni 7:46 Through Mormon's Own Loss of Faith and Hope](essays/04-when-all-things-fail/essay.md)**
   - Live essay: [https://michaelrussell4.github.io/bom-essays/essays/04-when-all-things-fail/](https://michaelrussell4.github.io/bom-essays/essays/04-when-all-things-fail/)
   - Metadata: [`essays/04-when-all-things-fail/meta.json`](essays/04-when-all-things-fail/meta.json)
   - Reproducible extraction & verification script: [`essays/04-when-all-things-fail/research.py`](essays/04-when-all-things-fail/research.py)
   - Verified primary-source dataset: [`essays/04-when-all-things-fail/evidence.json`](essays/04-when-all-things-fail/evidence.json)
   - Reproduce & verify locally (requires `resources/`):
     ```bash
     uv run python essays/04-when-all-things-fail/research.py
     uv run python essays/04-when-all-things-fail/research.py --verify
     ```
