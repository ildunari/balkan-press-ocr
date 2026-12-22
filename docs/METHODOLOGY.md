# Vision OCR Methodology, Deterministic QA & Changelog

## Origin & Context

This workflow was originally built by **Kosta Milovanović** (PhD candidate in
Biomedical Engineering at Brown University) while mapping historical Balkan villages,
migrations, and primary press records. Existing automated OCR on several 1875–1940
Montenegrin and Serbian newspapers missed or scrambled key place names, personal
names, and multi-column layouts.

Because the underlying workflow was run via a student **Google Antigravity**
subscription (providing access to **Gemini 4 Neon** and **Gemini Helium**, both
strong multimodal Vision models on degraded historical documents), the resulting
public-domain transcriptions, reproducible Python verification tools, and cost
measurements are shared openly here so digital libraries and researchers can inspect,
critique, and build on them freely.

---

## Four-Stage Pipeline (Vision Models + Deterministic Tools)

```text
Source Scans (dlib.me PDFs / pretraziva.rs Bnl Viewer master-page endpoint)
   │
   ▼
[Stage 1] Rasterization & Baseline Extraction (Python / Poppler)
   • Render working PNGs (180–220 DPI; Wave 1 capped at 2,000 px long edge)
   • Render archival JPEGs (~150 DPI, ~1,650 px tall) for compact PDF packaging
   • Extract legacy embedded text via `pdftotext` on `dlib.me` PDFs for comparison
   │
   ▼
[Stage 2] Column-Sliced Multimodal Vision OCR (Gemini 4 Neon & Gemini Helium)
   • Full-page visual inspection to map column grid, feuilletons, tables, and insets
   • Overlapping PIL column strips + 2×–3× micro-zoom crops on worn lead type,
     stamps, faded numerals, and dense obituaries
   • Dual-layer output: verbatim diplomatic (`text_verbatim`) + searchable
     (`text_normalized`), preserving original printed script (Serbian Cyrillic OR
     Croato-Serbian Latin on 1916–1917 Beogradske novine)
   • Structured named-entity lists and per-page annotation of compositor typos,
     physical tears (`[оштећено]`), and legacy OCR defects
   │
   ▼
[Stage 3] Deterministic Validation & Untruncated Metrics (`scripts/`)
   • `verify_corpus.py`: strict Schema v1.1 validation, TXT↔JSON parity,
     ISO 15924 script-vs-Unicode verification, blank-page verification, and
     mandatory `pdftotext` extraction parity across every PDF page
   • `metrics.py`: exact full-sequence Levenshtein character/word disagreement
     (zero prefix truncation), multiset word overlap, and separated mixed-script
     vs. genuine Russian-orthography diagnostics
   │
   ▼
[Stage 4] Searchable PDF Packaging & ALTO Alignment Reference (`scripts/`)
   • `export_pdf.py`: whole-word `DejaVuSans` glyph-width wrapping + binary-search
     font fitting (1.3× leading, 24-pt margins, invisible `TextRenderMode 3`) with
     mandatory >=99.9% `pdftotext` recovery & 0 out-of-bounds words
   • `align_alto.py`: reference prototype showing how libraries can preserve their
     existing master ALTO XML word coordinates while upgrading `String/@CONTENT`
```

---

## What Our Validation Proves — and What It Does Not Yet Prove

Transparency matters to archival engineers. Here is the exact boundary of our
validation as of **v1.0.1**:

| Check | Status | What It Establishes |
|---|---|---|
| Structural, encoding, TXT↔JSON & script parity (`verify_corpus.py`) | **Verified (40/40 issues, 312/312 pages)** | Every issue is contiguous, valid UTF-8, matches its declared `Cyrl`/`Latn` script, and distinguishes 311 text-bearing pages + 1 blank verso (`tezak-1911-09-30` p. 10). |
| PDF text-layer extraction (`export_pdf.py` + `pdftotext`) | **Verified (40/40 PDFs, 312/312 pages)** | Whole-word fitted layers recover **~100%** of non-whitespace characters with **0** out-of-bounds words across Poppler default, `-raw`, and `-layout` modes. |
| Inter-model consistency (16-page Neon vs. Helium blind benchmark) | **Measured** | **99.03%** macro bag-of-words F1 and **3.71%** ordered token edit disagreement between two Google Vision models (`Helium` 1.75× faster). *This is inter-model agreement, not accuracy against ground truth.* |
| Legacy `dlib.me` baseline comparison (19 issues / 98 pages) | **Measured (`metrics.py`)** | Full-sequence disagreement between `dlib.me` embedded `pdftotext` and our Vision transcript (`71.6%` char disagreement, `95.0%` word disagreement, `74.0%` multiset word overlap). *Compares two OCR systems, not human ground truth.* |
| **Human-adjudicated ground-truth CER / WER** | **Not yet measured** | No independently double-keyed human ground-truth sample has been produced yet. A stratified 20-column human-keyed sample is the right next step before claiming an exact transcription CER. |

---

## Dual-Layer Text & Dialect Preservation

- **`text_verbatim`** (aliased as `full_text_cyrillic` for backward compatibility):
  Preserves original printed spelling, historical orthography, and authentic
  19th/20th-century compositor errors verbatim.
- **`text_normalized`** (aliased as `normalized_cyrillic`): Dehyphenated, clean
  Unicode text suitable for full-text indexing while **preserving the original
  printed script** (Latin stays Latin; Cyrillic stays Cyrillic) and **preserving the
  original regional dialect** (Montenegrin Ijekavian is not converted to Ekavian).

---

## Release Changelog

### `v1.0.1` (2026-12-21 — Post-Audit Integrity Release)
Following an independent two-model adversarial review of `v1.0.0`, this release
fixes four critical defects openly and completely:
1. **Fixed PDF text-layer overflow (all 40 PDFs rebuilt):** In `v1.0.0`, computing
   line leading before 140-character slicing caused lines to extend below or past
   the page on 286/312 pages, dropping 32.2% of words under `pdftotext` and splitting
   11,960 words. Rebuilt all 40 PDFs with [`scripts/export_pdf.py`](../scripts/export_pdf.py)
   (measured `DejaVuSans` whole-word wrapping + binary-search font fitting +
   mandatory `pdftotext` verification gate: **~100% character recovery, 0 out-of-bounds words**).
2. **Retracted false "0 bytes" baseline claim for `pretraziva.rs` (`bn-1916-02-29`):**
   Our earlier baseline fetcher misparsed the UBSM viewer's `text` JSON object and
   silently recorded `0`. Live re-check confirmed UBSM already has ~10,142 words for
   `bn-1916-02-29` (~95.7% overlap with ours). Removed all unsupported "0% original
   OCR" notes from Belgrade issues and marked Belgrade baselines honestly as
   `not_audited`.
3. **Fixed script & dialect regressions:** Restored `bn-1916-02-29`'s normalized
   text, TXT, and PDF back to original **Latin script** (previously forcibly
   transliterated to Cyrillic), restored dialect-faithful normalization on
   `gc-1890-03-18` and `sm-1933-08-06`, and fixed 4 mislabeled Cyrillic issues in
   `catalog.json`/`catalog.csv`.
4. **Upgraded metrics, schema & verifier:** Replaced truncated `SequenceMatcher`
   metrics with exact untruncated Levenshtein (`scripts/metrics.py`), upgraded all 40
   issues to Schema `1.1` (per-page `model`, `script_iso`, `page_status`, uniform
   `notable_ocr_fixes` objects), scrubbed 3 personal-research phrases from fix notes,
   and replaced the shallow verifier with content-verified `scripts/verify_corpus.py`.
