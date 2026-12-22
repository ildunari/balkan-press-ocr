# Quantitative Baseline Comparison & OCR Audit Report (v1.0.1)

![Untruncated Full-Sequence Baseline Comparison — dlib.me](../assets/dlib-ocr-audit.png)

## Executive Summary

Across **40 complete historical newspaper issues (311 text-bearing pages + 1 inspected
blank verso, 621,195 words, 3.84M Unicode characters)** digitized by Montenegro's
`dlib.me` (19 issues, 98 pages) and Belgrade's `pretraziva.rs` (21 issues, 214 pages),
this report documents our untruncated comparison against legacy embedded `dlib.me`
PDF text layers (`scripts/metrics.py`).

> **Important methodological caveat:** Comparing a legacy OCR text layer against our
> Vision OCR transcript measures **inter-system disagreement**, not absolute accuracy
> against a double-keyed human ground truth. No human-keyed transcription CER has been
> measured yet.

### Key Verified Findings (`dlib.me` — 19 Issues, 98 Pages)

1. **25.6% unmatched words in order-independent comparison:**
   Micro-averaged across all 98 audited `dlib.me` pages (203,967 reference words),
   order-independent multiset word overlap between legacy embedded `pdftotext` and
   our Vision transcript is **74.43%** (**25.57%** unmatched — or ~23% excluding
   the completely blank 1875 issue).
2. **71.5% full-sequence character disagreement / 94.8% word disagreement:**
   Computed with exact untruncated Levenshtein distance (`scripts/metrics.py`, zero
   prefix truncation), sequence disagreement is dramatically higher than bag-of-words
   disagreement because legacy OCR frequently splices lines horizontally across 4–5
   newspaper columns and bottom-of-page feuilletons.
3. **1 confirmed empty (0-byte) issue restored on `dlib.me`:**
   *Глас Црногорца* (`gc-1875-04-28`, 4 pages) carried **0 bytes** of embedded text
   in the legacy PDF and now recovers **7,120 words**. *(Correction from `v1.0.0`:
   an earlier draft erroneously claimed `bn-1916-02-29` on `pretraziva.rs` had 0 bytes
   of OCR due to a parser bug in our baseline fetcher; live verification confirmed
   UBSM already has ~10,142 words for that issue, overlapping ~95.7% with ours. All
   21 Belgrade issues are now honestly marked `baseline_status: "not_audited"`.)*
4. **98.5% reduction in mixed-script / alphanumeric token noise:**
   Separating genuine pre-reform Russian passages (163 tokens, mostly in `gc-1890-03-18`
   page 3) from true mixed Cyrillic/Latin homoglyph & digit-corruption noise shows
   mixed/alnum noise dropping from **0.467% → 0.007%** on `dlib.me` (**0.010%** on
   `pretraziva.rs`).
5. **Catalog & print anomalies documented rather than silently altered:**
   - `dlib.me` PDF `p1eita3svf10qq1bsu625l5i1nq45.pdf` is verified from its printed
     masthead as ***Glas Crnogorca*, Year XIX, No. 12, March 18, 1890 OS** (`gc-1890-03-18`).
   - *Slobodna misao* (`sm-1936-05-03`) carries a printed date typo (`3 АПРИЛА`)
     ink-corrected to `маја`, corroborated internally by May 3 French election dispatches.
   - *Beogradske novine* (`bn-1917-01-19`, No. 17) carries a typesetter carryover
     year (`1916` on pages 2–3, `1917` on pages 1 & 4), preserved verbatim in
     `text_verbatim` and noted in `notable_ocr_fixes`.

---

![Verified Archival Recovery Examples — Before vs. After](../assets/before-after-examples.png)

## Lowest-Overlap Issues (`dlib.me` Untruncated Baseline Comparison)

| Rank | Issue | Pages | Words | Multiset Overlap | Unmatched | Full Char Diff | Primary Defect in Legacy Layer |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | `gc-1875-04-28` (Glas Crnogorca, 1875) | 4 | 7,120 | **0.0%** | **100.0%** | 100.0% | Confirmed empty embedded text layer (0 bytes) |
| 2 | `gc-1880-02-23` (Glas Crnogorca, 1880) | 4 | 10,732 | **48.9%** | **51.1%** | 80.1% | Worn 1880 lead type + 4-col splicing + mangled masthead |
| 3 | `gc-1879-01-27` (Glas Crnogorca, 1879) | 4 | 7,259 | **54.8%** | **45.2%** | 73.7% | Mixed-script noise + feuilleton column splicing |
| 4 | `sm-1929-04-07` (Slobodna misao, 1929) | 6 | 8,045 | **55.1%** | **44.9%** | 64.0% | Dropped p. 3/5 columns + mangled obituaries & ads |
| 5 | `gc-1890-03-18` (Glas Crnogorca, 1890) | 4 | 8,057 | **76.1%** | **23.9%** | 54.4% | Dropped masthead + dense 4-col interleaving |
| 6 | `sm-1931-01-18` (Slobodna misao, 1931) | 6 | 12,704 | **77.1%** | **22.9%** | 70.0% | Rotated ads, financial tables, black-bordered obituaries |
| 7 | `sm-1933-08-06` (Slobodna misao, 1933) | 6 | 14,320 | **77.2%** | **22.8%** | 75.2% | 5-col splicing + severe headline/proper-noun corruption |

See [`stats/catalog.csv`](../stats/catalog.csv) for all 40 issues,
[`stats/notable_fixes.json`](../stats/notable_fixes.json) for all **1,393** logged
annotations, and [`docs/COST_ANALYSIS.md`](COST_ANALYSIS.md) for API credit economics.

---

## Резиме на српском

На узорку од **19 комплетних бројева (98 страница)** са портала `dlib.me`, поређење
постојећег `pdftotext` слоја са нашим Vision OCR транскриптом (пуна Левенштајнова
удаљеност без скраћивања текста, [`scripts/metrics.py`](../scripts/metrics.py))
показује **74,4% поклапања речи** (**25,6% непоклопљених речи**) и **71,5%
секвенцијалног неслагања карактера** услед хоризонталног спајања 4–5 стубаца. Ови
бројеви мере међусобно неслагање два система, а не тачност према ручно прекуцаном
узорку. Уз још **21 цео број (214 страница)** са портала `pretraziva.rs`, отворени
корпус (`v1.0.1`) садржи **621.195 речи** са свега **0,007%–0,010%** мешовитог
латинично-ћириличног шума.
