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

Browse the searchable **[Essay Index](https://michaelrussell4.github.io/bom-essays/essays/)** (filter by topic, scripture, or keyword).

1. **[The Skin of Blackness: Textual Proof, Prophetic Consensus, and the Modern Retreat from a Literal Book of Mormon Curse](essays/01-skin-of-blackness/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/01-skin-of-blackness/)
2. **[Work and Glory Is Not Purpose: Why Moses 1:39 Describes What God Does—Not Why He Does It](essays/02-work-and-glory-not-purpose/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/02-work-and-glory-not-purpose/)
3. **[Weak Things Made Strong: Why Ether 12:27 Is About God Working Through Weakness—Not Turning Your Flaws Into Personal Strengths](essays/03-weak-things-become-strong/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/03-weak-things-become-strong/)
4. **[When All Things Must Fail: Reading Moroni 7:46 Through Mormon's Own Loss of Faith and Hope](essays/04-when-all-things-fail/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/04-when-all-things-fail/)
5. **[One God, Father and Son: Reading Mosiah 15:1–5 Alongside the 1830 Text, Ether 3:14, and Modern Harmonizations](essays/05-one-god-mosiah-15/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/05-one-god-mosiah-15/)
6. **[Wickedness Never Was Happiness: Why Alma 41:10 Is About Resurrection Restoration—Not Everyday Mortal Mood](essays/06-wickedness-never-was-happiness/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/06-wickedness-never-was-happiness/)
7. **[After All We Can Do: Reading 2 Nephi 25:23 Through Every "After All" and Alma 24:11](essays/07-after-all-we-can-do/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/07-after-all-we-can-do/)
8. **[What Moroni's Promise Actually Says: Pondering Mercy, Asking "If Not True," and the Christological Anchor of Moroni 10:3–7](essays/08-moronis-promise/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/08-moronis-promise/)
9. **[The Firmament and the Deep: What the Creation Accounts Actually Describe—Primordial Waters, a Sky-Dome Bubble, and the Myth of Ex Nihilo](essays/09-the-firmament-and-the-deep/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/09-the-firmament-and-the-deep/)
10. **[Two Creation Accounts Stitched Together: Genesis 1 vs. Genesis 2—and How Moses 3:5 and Abraham 5 Try to Harmonize Them](essays/10-two-creation-accounts/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/10-two-creation-accounts/)
11. **[What the Seed Actually Is: Why Alma 32–33 Is About Planting Christ's Atonement—Not Testing Every Claim With a Single Feeling](essays/11-almas-seed-experiment/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/11-almas-seed-experiment/)
12. **[The Natural Man: Why Mosiah 3:19 Condemns the Unyielding Adult Ego—Not Human Biology](essays/12-the-natural-man/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/12-the-natural-man/)
13. **[That They Might Have Joy: Why 2 Nephi 2:25 Is an Argument About the Fall and Moral Opposition—Not Mortal Mood](essays/13-men-are-that-they-might-have-joy/essay.md)** — [Read on Site](https://michaelrussell4.github.io/bom-essays/essays/13-men-are-that-they-might-have-joy/)
