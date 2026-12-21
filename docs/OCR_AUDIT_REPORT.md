# Quantitative OCR Audit Report (1875–1940)

![Quantitative Baseline OCR Audit — dlib.me](../assets/dlib-ocr-audit.png)

## Executive Summary

Across **40 complete historical newspaper issues (312 pages, 621,045 words, 3.84M Unicode
characters)** digitized by Montenegro's `dlib.me` and Belgrade's `pretraziva.rs`, this
audit quantifies how much historical text is lost or rendered unsearchable by legacy
automated OCR pipelines — and verifies full recovery via column-sliced multimodal
Vision OCR.

### Key Findings

1. **Over a quarter of printed words were unsearchable in `dlib.me` legacy OCR:**
   Across all **19 Montenegrin issues (98 pages)** directly compared against embedded
   `pdftotext` output, weighted baseline **word recall averaged 73.3%** — meaning
   **26.7% of all printed words were missing, corrupted, or unsearchable**, even when
   ignoring column-order errors.
2. **Severe multi-column horizontal splicing (`64.9%` CER / `71.4%` WER):**
   When evaluating reading-order sequence similarity, legacy OCR across 4- and 5-column
   broadsheets averaged **64.9% Character Error Rate** and **71.4% Word Error Rate**
   because lines from adjacent columns were interleaved horizontally across column rules.
3. **10 completely blank (0%-OCR) archival pages recovered to 100%:**
   - *Глас Црногорца* (`gc-1875-04-28`, `dlib.me`, 4 pages): **0 bytes** in legacy PDF → **7,120 words** recovered.
   - *Beogradske novine* (`bn-1916-02-29`, `pretraziva.rs`, 6 pages): **0 bytes** searchable → **10,011 words** + all **47/47 rows** of the Mauthausen POW mortality table recovered.
4. **91.5% reduction in mixed-script / Russian-glyph noise:**
   Legacy Serbian Cyrillic OCR frequently injected non-Serbian Russian letters
   (`ы`, `э`, `ъ`, `ё`, `щ`, `й`), Latin lookalikes, and digits inside words. On `dlib.me`,
   garbled mixed-script tokens fell from **0.47% → 0.04%**; across `pretraziva.rs`
   (214 pages), the final rate is **0.01%**.
5. **Catalog & print anomalies documented rather than silently erased:**
   - `dlib.me` PDF `p1eita3svf10qq1bsu625l5i1nq45.pdf` is verified from its printed
     masthead as ***Glas Crnogorca*, Year XIX, No. 12, March 18, 1890 OS** (`gc-1890-03-18`).
   - *Slobodna misao* (`sm-1936-05-03`) carries a printed date typo (`3 АПРИЛА`) ink-corrected
     to `маја` and corroborated internally by May 3 French election dispatches.
   - *Beogradske novine* (`bn-1917-01-19`, No. 17) carries a typesetter running-header
     carryover (`1916` on pages 2–3, `1917` on pages 1 & 4), preserved verbatim in
     `full_text_cyrillic` and corrected in `normalized_cyrillic`.

---

![Real Archival Recovery Examples — Before vs. After](../assets/before-after-examples.png)

## Worst-Affected Issues (`dlib.me` Baseline Comparison)

| Rank | Issue | Pages | Words Recovered | Legacy Word Recall | Missing / Corrupted | Seq CER | Primary Failure Mode |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | `gc-1875-04-28` (*Glas Crnogorca*, 1875) | 4 | 7,120 | **0.0%** | **100.0%** | 100.0% | Completely blank text layer (0 bytes) |
| 2 | `gc-1880-02-23` (*Glas Crnogorca*, 1880) | 4 | 10,732 | **48.1%** | **51.9%** | 75.8% | Worn 1880 lead type + 4-col splicing + mangled masthead |
| 3 | `sm-1929-04-07` (*Slobodna misao*, 1929) | 6 | 8,045 | **55.3%** | **44.7%** | 53.9% | Dropped p. 3/5 columns + mangled obituaries & ads |
| 4 | `gc-1879-01-27` (*Glas Crnogorca*, 1879) | 4 | 7,259 | **55.8%** | **44.2%** | 65.4% | 1.03% mixed-script noise + feuilleton column splicing |
| 5 | `gc-1890-03-18` (*Glas Crnogorca*, 1890) | 4 | 7,959 | **69.0%** | **31.0%** | 47.6% | Dropped masthead + 1.24% garbled tokens |
| 6 | `sm-1931-01-18` (*Slobodna misao*, 1931) | 6 | 12,704 | **76.7%** | **23.3%** | 67.0% | Rotated ads, financial tables, black-bordered obituaries |
| 7 | `sm-1933-08-06` (*Slobodna misao*, 1933) | 6 | 14,274 | **76.7%** | **23.3%** | 70.6% | 5-col splicing + severe headline/proper-noun corruption |
| 8 | `sm-1940-12-15` (*Slobodna misao*, 1940) | 6 | 14,607 | **77.7%** | **22.3%** | 83.5% | Dense 5-column donor tables & mixed display ads |

See [`stats/catalog.csv`](../stats/catalog.csv) for all 40 issues and
[`stats/notable_fixes.json`](../stats/notable_fixes.json) for all **1,318** logged fixes.

---

## Резиме на српском

На узорку од **19 комплетних бројева (98 страница)** са портала `dlib.me` директно
упоређених са постојећим OCR слојем, просечно је **26,7% штампаних речи било
непретраживо или оштећено** (уз **64,9% секвенцијалног CER-а** услед хоризонталног
спајања 4–5 стубаца). Уз још **21 цео број (214 страница)** са портала `pretraziva.rs`,
овај отворени корпус доноси **621.045 чистих речи**, **11.519 помена личности** и
**6.830 локалитета** са свега **0,01%–0,04%** оштећених токена, спремних за бесплатно
преузимање и уградњу у библиотечке системе под лиценцом **CC0 1.0**.
