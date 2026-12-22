# Vision OCR Methodology, Deterministic QA & Changelog

🌐 **Language / Језик:** **English** | [Српски (ћирилица)](sr/METHODOLOGY.md) | [Back to README](../README.md)

## Origin & Context

This workflow was originally built by **Kosta Milovanović** (PhD candidate in
Biomedical Engineering at Brown University) while mapping historical Balkan villages,
migrations, and primary press records. Existing automated OCR on several 1875–1940
Montenegrin and Serbian newspapers missed or scrambled key place names, personal
names, and multi-column layouts.

Because the underlying workflow was run via a student **Google Antigravity**
subscription (providing access to **Gemini 4 Neon** and **Gemini Helium**, both
strong multimodal Vision models on degraded historical documents), the resulting
transcriptions, reproducible Python library tools, regression test suite, and cost
measurements are shared openly here so digital libraries and researchers can inspect,
critique, and build on them freely.

---

## Four-Stage Pipeline (Vision Models + Deterministic Tools)

```text
Source Scans (dlib.me PDFs / pretraziva.rs Bnl Viewer page service)
   │
   ▼
[Stage 1] Rasterization & Baseline Extraction (Python / Poppler)
   • Render working PNGs (180–200 DPI; Wave 1 capped width at 2,000 px;
     Tier 2 / Wave 3 capped longest side at 2,600 px / 1,800 px)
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
     Croato-Serbian Latin on 1916–1917 Beogradske novine) and regional dialect
   • Production model split on `pretraziva.rs` (214 pp): 58 pages Gemini 4 Neon,
     156 pages Gemini Helium (3 issues Neon-only, 15 Helium-only, 3 mixed)
   │
   ▼
[Stage 3] Deterministic Verification, Triage & Untruncated Metrics (`scripts/`)
   • `verify_corpus.py`: stdlib-only strict Schema v1.1 verifier checking exact
     full-page TXT↔JSON parity, CSV parity, recomputed stats & micro-averages,
     annotation multiset equality, script-vs-Unicode consistency, and privacy guards
   • `metrics.py`: exact full-sequence Levenshtein character/word disagreement
     (zero prefix truncation, independent char/word denominators), multiset word
     overlap, heuristic mixed-script flags, and UBSM-style proper-name search gain
   • `triage_pages.py`: deterministic text + ALTO geometry escalation router
   • `qa_eval.py`: blind stratified human-QA sampler & paired issue-bootstrap CIs
   │
   ▼
[Stage 4] Library-Native ALTO Patching, Spatial/Flow PDF & Batch Runner (`scripts/`)
   • `alto_rewrite.py` + `geometry.py`: byte-level in-place ALTO XML (v1.4–4.4)
     rewriter preserving IDs, units, coordinates, `<HYP>`/`SUBS_CONTENT`, and
     article structure, verified by canonical SHA-256 structure hashing
   • `export_pdf.py`: `flow` mode (312/312 exact 3-mode Poppler parity, 0 OOB)
     plus `spatial` & `auto` modes placing text directly on ALTO/hOCR word boxes
   • `run_batch_ocr.py`: offline-tested SQLite-checkpointed Gemini Batch API runner
```

---

## What Our Validation Proves — and What It Does Not Yet Prove

Transparency matters to archival engineers. Here is the exact boundary of our
validation as of **v1.1.0**:

| Check | Status | What It Establishes |
|---|---|---|
| Structural, full-TXT, CSV, stats, multiset & script parity (`verify_corpus.py`) | **Verified (40/40 issues, 312/312 pages)** | Runs on bare Python 3 stdlib; verifies contiguous pages, exact full-page TXT parity, recomputed summary metrics, annotation multisets, declared `Cyrl`/`Latn` scripts, and 311 text-bearing + 1 blank verso page (`tezak-1911-09-30` p. 10). |
| PDF text-layer extraction (`export_pdf.py` + `pdftotext`) | **Verified (40/40 PDFs, 312/312 pages)** | Whole-word hyphen-attached flow layers pass **312/312 exact ordered whitespace-token parity** across Poppler `default`, `-raw`, and `-layout` modes with **0** out-of-bounds words. |
| Byte-level ALTO XML structure invariance (`alto_rewrite.py`) | **Verified locally (tests + 36 BnL ALTO samples)** | Preserves XML structure, ALTO version (`1.4`–`4.4`), units (`mm10`/`pixel`), IDs, coordinates, and `<HYP>`/`SUBS_CONTENT` on every tested page; zero duplicate-token corruption. Compatibility with UBSM's live METS/ALTO package remains to be tested on a real sample. |
| Inter-model consistency (16-page Neon vs. Helium blind benchmark) | **Measured** | **99.03%** macro bag-of-words F1 and **3.71%** ordered token edit disagreement between two Google Vision models (`Helium` 1.75× faster). *Inter-model agreement, not accuracy against ground truth.* |
| Legacy `dlib.me` baseline comparison (19 issues / 98 pages) | **Measured (`metrics.py`)** | Full-sequence disagreement between `dlib.me` embedded `pdftotext` and our Vision transcript (**71.48%** char disagreement, **94.79%** word disagreement, **74.43%** multiset word overlap). *Compares two OCR systems, not human ground truth.* |
| **Human-adjudicated ground-truth CER / WER** | **Not yet measured** | No independently double-keyed human ground-truth sample has been produced yet. `scripts/qa_eval.py` provides the frozen blind sampling & paired issue-bootstrap harness for a collaborative evaluation. |

---

## Dual-Layer Text & Dialect Preservation

- **`text_verbatim`** (aliased as `full_text_cyrillic` for backward compatibility):
  Primary archival layer. Preserves original printed spelling, script, regional
  dialect, and authentic 19th/20th-century compositor errors verbatim.
- **`text_normalized`** (aliased as `normalized_cyrillic`): Dehyphenated, clean
  Unicode text suitable for full-text search while preserving the original printed
  script and regional dialect. Each page explicitly declares `normalization_status`:
  - `"normalized"`: Light orthographic/hyphen cleanup applied without changing script or dialect.
  - `"verbatim_passthrough"`: Retained verbatim (e.g., `bn-1916-02-29`, `gc-1890-03-18`,
    `sm-1933-08-06`, where earlier automated normalization drifted in script or dialect).
  - `"blank_verso"`: Inspected blank scan page (`tezak-1911-09-30` p. 10).

---

## Release Changelog

### `v1.1.0` (2026-12-21 — Library-Native ALTO Rewriter, Spatial PDF & Hardened Verification)
Following a second independent adversarial audit of `v1.0.1`:
1. **Replaced prototype `align_alto.py` with byte-level `scripts/alto_rewrite.py` + `scripts/geometry.py`:**
   Eliminated the duplicate-token corruption bug and XML reconstruction risk. The new
   rewriter patches ONLY `CONTENT` / `SUBS_CONTENT` (and strips stale `WC`/`CC`) at
   exact `expat` byte offsets, preserves original ALTO versions (`1.4`–`4.4`), units
   (`mm10`/`pixel`), bare tags, IDs, coordinates, and `<HYP>`, enforces unique token
   consumption + conservative N:1 skipping + `--min-coverage` safety gate, and proves
   invariance via canonical SHA-256 structure hashing.
2. **Upgraded `scripts/export_pdf.py` (312/312 exact 3-mode parity + `spatial` mode):**
   Reflowed text as a single whitespace-token stream with hyphen-attached wrapping
   and true floorless binary search (rejecting impossible fits cleanly), achieving
   **312/312 exact ordered whitespace-token parity** across Poppler `default`, `-raw`,
   and `-layout` modes (all 40 PDFs rebuilt). Added `spatial` and `auto` modes for
   coordinate-aligned word placement from ALTO/hOCR geometry.
3. **Hardened `scripts/verify_corpus.py` + added `tests/`, `requirements.txt`, and GitHub CI:**
   Made PDF imports lazy so `python3 scripts/verify_corpus.py` runs on bare Python 3
   stdlib; closed all adversarial tampering gaps (full-page TXT parity, reversed-word
   order check, CSV field parity, recomputed summary micro-averages, annotation
   multiset equality, strict enums, path containment, unexpected-file detection).
4. **Added library-scale workflow tools:** Deterministic hybrid triage (`scripts/triage_pages.py`),
   blind human-QA sampler & paired issue-bootstrap evaluator (`scripts/qa_eval.py`),
   offline-tested SQLite-checkpointed Gemini Batch API runner (`scripts/run_batch_ocr.py`),
   proper-name search-gain reporting (`scripts/metrics.py`), and validated UBSM 2014
   cost scenarios (`scripts/estimate_cost.py`).
5. **Cleaned remaining corpus & doc slips:** Restored remaining Ekavian↔Ijekavian
   dialect flips across 19 pages (`zeta-1930-10-26`, `pg-1901-07-08`, `ns-1890-12-15`,
   `sm-1932-07-24`, `sm-1936-05-03`, `sm-1940-12-15`), added `normalization_status`
   and `source_url_precision`, updated 6 stale `bn-1916-02-29` fix notes, scrubbed 2
   remaining personal-research phrases from `gc-1910-06-19`, and corrected chart page
   citations (`p. 2`).

### `v1.0.1` (2026-12-21 — Post-Audit Integrity Release)
Fixed the `v1.0.0` PDF text-layer overflow defect, retracted the erroneous
`bn-1916-02-29` "0 bytes" Belgrade baseline claim, restored `bn-1916-02-29` back to
native Latin script, fixed major dialect drift on `gc-1890-03-18` and
`sm-1933-08-06`, replaced truncated `SequenceMatcher` metrics with exact
untruncated Levenshtein, and upgraded to Schema `1.1`.
