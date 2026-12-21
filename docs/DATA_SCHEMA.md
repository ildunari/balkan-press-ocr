# Data Schema & File Formats

Every issue in this repository is delivered in **three synchronized formats** so
digital libraries, full-text search indexes, and human readers can ingest whichever
layer best fits their infrastructure.

---

## Directory & Naming Convention

Canonical issue slugs follow `<publication>-<YYYY>-<MM>-<DD>` (using the printed
issue date; Old Style Julian dates for pre-1919 issues are noted in `title`):

| Prefix | Publication | Origin | Primary Script |
|---|---|---|---|
| `gc-` | *Глас Црногорца* (*Glas Crnogorca*) | Cetinje (`dlib.me`) | Serbian Cyrillic |
| `sm-` | *Слободна мисао* (*Slobodna misao*) | Nikšić (`dlib.me`) | Serbian Cyrillic |
| `zeta-` | *Зета* (*Zeta*) | Podgorica (`dlib.me`) | Serbian Cyrillic |
| `bn-` | *Beogradske novine* | Belgrade (`pretraziva.rs`) | Latin (Serbian/Croatian) |
| `mn-` | *Мале новине* (*Male novine*) | Belgrade (`pretraziva.rs`) | Serbian Cyrillic |
| `ns-` | *Народна скупштина* (*Narodna skupština*) | Belgrade (`pretraziva.rs`) | Serbian Cyrillic |
| `pg-` | *Полицијски гласник* (*Policijski glasnik*) | Belgrade (`pretraziva.rs`) | Serbian Cyrillic |
| `pravda-` | *Правда* (*Pravda*) | Belgrade & Thessaloniki (`pretraziva.rs`) | Serbian Cyrillic |
| `tezak-` | *Тежак* (*Težak*) | Belgrade (`pretraziva.rs`) | Serbian Cyrillic |
| `vreme-` | *Време* (*Vreme*) | Belgrade (`pretraziva.rs`) | Serbian Cyrillic |

---

## 1. Plain UTF-8 Text (`<slug>_full_text.txt`)

- **Encoding:** UTF-8 (no BOM), LF line endings.
- **Structure:** Metadata header lines prefixed with `#`, followed by explicit page
  dividers (`==================== PAGE N / TOTAL ====================`) and the clean
  column-ordered `normalized_cyrillic` (or normalized Latin for 1916–1917 *Beogradske
  novine*) text of each page.
- **Best for:** `ripgrep`/full-text indexing, Solr/Elasticsearch ingestion, corpus linguistics.

---

## 2. Structured Archival JSON (`<slug>_ocr.json`)

```json
{
  "slug": "sm-1933-08-06",
  "model": "gemini-helium-high",
  "institution": "dlib.me",
  "title": "Slobodna misao (Nikšić, Aug 6, 1933 — No. 29)",
  "source_url": "https://www.dlib.me/fajlovi/p1gnhkftme1nui17h5hgk18pqca35.pdf",
  "page_count": 6,
  "pages_ocrd": 6,
  "pages": [
    {
      "page": 1,
      "script": "Serbian Cyrillic",
      "columns": 5,
      "headings": ["Питање овогодишњег извоза", "..."],
      "full_text_cyrillic": "Verbatim text preserving original spelling/hyphenation...",
      "normalized_cyrillic": "Dehyphenated, searchable modern Unicode text...",
      "named_entities": {
        "people": ["..."],
        "places": ["..."],
        "dates": ["..."],
        "units_orgs": ["..."]
      },
      "notable_ocr_fixes": [
        "Baseline mangled masthead '»миклчлЈ' -> 'СЛОБОДНА МИСАО'"
      ],
      "baseline_old_ocr_chars": 13915
    }
  ],
  "stats": [
    {
      "page": 1,
      "old_chars": 13915,
      "new_chars": 13681,
      "cer_approx": 0.71,
      "wer_approx": 0.78,
      "word_recall": 0.77,
      "garbled_old_pct": 0.36,
      "garbled_new_pct": 0.0,
      "old_words": 2310,
      "new_words": 2295,
      "notable_fixes_count": 9
    }
  ]
}
```

> **Schema note:** The field names `full_text_cyrillic` and `normalized_cyrillic` are kept
> uniform across all 40 issues for drop-in parser compatibility. Check each page's `"script"`
> field (`"Serbian Cyrillic"` vs. `"Latin (Serbian/Croatian)"`) to identify Latin-script
> issues.

---

## 3. Searchable Unicode PDF (`<slug>_searchable.pdf` — GitHub Releases)

To keep Git clones fast and lightweight, the 40 full-resolution searchable PDFs
(**346 MB uncompressed / 274 MB zipped**) are published as direct-download assets on
the [GitHub Releases](https://github.com/ildunari/balkan-press-ocr/releases) page.

- **Visual layer:** High-resolution archival page scan rendered cleanly at 150 DPI.
- **Text layer:** Invisible (`PDF TextRenderMode 3`) Unicode `DejaVuSans` font layer
  containing the complete normalized page text, verified with `pdftotext` so browser
  `Ctrl+F`, desktop PDF viewers, and digital library search indexers work out of the box.

---

## 4. Master Catalogs (`stats/`)

- [`stats/catalog.json`](../stats/catalog.json) — Complete machine-readable summary and
  per-issue metrics for all 40 issues.
- [`stats/catalog.csv`](../stats/catalog.csv) — Flat spreadsheet-ready table (Excel /
  LibreOffice / Pandas compatible).
- [`stats/notable_fixes.json`](../stats/notable_fixes.json) — All **1,318** logged
  baseline OCR corrections, original compositor typos, and physical scan annotations.
