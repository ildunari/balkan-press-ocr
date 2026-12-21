# Vision OCR Methodology & Quality Assurance Pipeline

Historical Balkan broadsheets (1875–1940) are notoriously difficult for classical
layout-segmentation and OCR engines (such as legacy FineReader / Tesseract pipelines).
This repository documents and delivers an end-to-end **full-issue Vision OCR** pipeline
designed specifically for dense 19th- and early-20th-century Serbian and Montenegrin
press.

---

## Why Classical OCR Fails on Historical Balkan Press

Direct comparison of embedded baseline OCR layers across **19 Montenegrin issues
(98 pages)** on `dlib.me` revealed four systemic failure modes:

1. **Zero-byte / completely missing text layers:** Early broadsheets such as
   *Glas Crnogorca* (Apr 28, 1875 OS) and WWI *Beogradske novine* (Feb 29, 1916)
   had **0 bytes** of searchable text across entire issues.
2. **Multi-column horizontal splicing:** 4-, 5-, and 6-column broadsheets with thin
   column rules and bottom-of-page *podlistak* / *listak* feuilletons are frequently
   read horizontally across column boundaries, scrambling every sentence and producing
   a **64.9% mean sequence CER** and **71.4% mean sequence WER** even when individual
   words are recognizable.
3. **Script & alphabet confusion (Russian/Latin leakage):** Serbian Cyrillic glyphs
   (`ђ`, `ј`, `љ`, `њ`, `ћ`, `џ`) and worn lead type are systematically misread into
   non-Serbian Russian letters (`ы`, `э`, `ъ`, `ё`, `щ`, `й`), Latin homoglyphs, or
   digits (`СЛОБОДНА МИСАО` → `ихатзт`, `ПРОСВЈЕТНЕ РЕФОРМЕ` → `0Р0С8ЈЕШ РЕФбРМЕ`).
4. **Collapsed display type, mastheads, tables, and obituaries:** Large serif
   mastheads, rotated advertisements, financial balance sheets, parliamentary roll-calls,
   and black-bordered obituaries (*čitulje*) are frequently dropped or mangled into
   unsearchable noise — erasing the exact personal names and village names historians
   and genealogists search for.

---

## Four-Stage Production Pipeline

```
Source Scan (dlib.me PDF / pretraziva.rs IIIF)
   │
   ▼
[Stage 1] High-Resolution Rasterization & Baseline Extraction
   • Render 220 DPI lossless PNGs for Vision inspection
   • Render 150 DPI archival JPEGs for compact searchable PDF re-embedding
   • Extract existing baseline OCR via pdftotext (where present) for quantitative audit
   │
   ▼
[Stage 2] Column-Sliced Multimodal Vision OCR (Dual-Layer)
   • Inspect full-page layout to map column count, feuilletons, tables, and inset boxes
   • Slice dense 4–6 column scans into overlapping high-resolution column crops
   • Apply 2×–3× micro-zoom crops on worn lead type, smudged numerals, stamps, and names
   • Produce BOTH verbatim (`full_text_cyrillic`) and searchable (`normalized_cyrillic`) layers
   • Preserve original printed script faithfully (Serbian Cyrillic OR Croato-Serbian Latin
     for 1916–1917 Beogradske novine — zero forced transliteration)
   • Extract structured named entities (people, places, dates, units/organizations)
   • Log original typesetting errors, paper tears, and baseline OCR defects
   │
   ▼
[Stage 3] Automated Quality Gates & Baseline Benchmarking
   • JSON schema & complete page-coverage verification (312 / 312 pages)
   • Mixed-script / Russian-glyph homoglyph scan (cut to 0.01%–0.04% corpus-wide)
   • Sequence similarity (CER / WER) & bag-of-words recall vs. legacy pdftotext baseline
   │
   ▼
[Stage 4] Searchable Unicode PDF & Archival Corpus Packaging
   • Embed invisible Unicode text layer (DejaVuSans, PDF render mode 3) over every scan
   • Verify embedded text extraction with pdftotext spot-checks
   • Export UTF-8 .txt, structured .json, master CSV/JSON catalog, and release ZIP bundles
```

---

## Dual-Layer Text Philosophy

Every page in every `*_ocr.json` file preserves two complementary text layers:

| Layer | JSON Field | Purpose |
|---|---|---|
| **Verbatim Diplomatic** | `full_text_cyrillic` | Preserves original historical orthography, line-break hyphenation, archaic spellings, and authentic 19th/20th-century typesetter misprints (with physical tears marked `[оштећено]` / `[?]`). |
| **Modernized Searchable** | `normalized_cyrillic` | Dehyphenated, clean Unicode text with obvious compositor typos resolved and archaic ligatures/diacritics normalized so full-text search engines match modern queries reliably. Used for `*_full_text.txt` and embedded inside `*_searchable.pdf`. |

*(Note: For Latin-script issues of 1916–1917 **Beogradske novine**, both fields retain
the original Latin script verbatim/normalized rather than forcibly transliterating into
Cyrillic; the page's `"script"` field explicitly records `"Latin (Serbian/Croatian)"`.)*

---

## Model Benchmarking Note

A blind 16-page head-to-head benchmark across dense 5-column Cyrillic, Latin WWI
newspaper, and 47-row Mauthausen POW tables measured **99.03% word-for-word agreement**
across high-tier Vision OCR models while delivering a **1.75× throughput speedup** on
high-speed multimodal passes (`~67 s/page` vs. `~117 s/page`) with improved completeness
on illustrated ads and dense numeric tables.
