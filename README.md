# Balkan Historical Press — Open Vision OCR Corpus (1875–1940)

**Отворени OCR корпус историјске штампе Србије и Црне Горе (1875–1940)**

[![Data License: CC0-1.0](https://img.shields.io/badge/Text%20%26%20Data-CC0%201.0-047857.svg)](LICENSE)
[![Code License: MIT](https://img.shields.io/badge/Scripts%20%26%20Docs-MIT-1D4ED8.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v1.0.1-0F172A.svg)](https://github.com/ildunari/balkan-press-ocr/releases/latest)
[![Issues](https://img.shields.io/badge/Complete%20Issues-40%20%2F%2040-1D4ED8.svg)](stats/catalog.csv)
[![Pages](https://img.shields.io/badge/Pages-311%20Text%20%2B%201%20Blank-B45309.svg)](stats/catalog.json)

An open-heritage corpus, validation toolkit, and cost study covering **40 complete
historical Montenegrin and Serbian newspaper issues (311 text-bearing pages + 1
inspected blank verso, 621,195 words, 3.84M Unicode characters)** from **1875–1940**,
transcribed with column-sliced multimodal Vision OCR (**Gemini 4 Neon** & **Gemini
Helium**) paired with deterministic Python QA tooling.

Originally developed by a Biomedical Engineering PhD candidate at Brown University
for historical mapping and archival research (via a student Google Antigravity
subscription), all contributor-created transcriptions, structured JSON data, PDF
builders, ALTO alignment prototypes, and cost models are shared openly here for
digital libraries and researchers.

![Corpus Overview — 40 Complete Issues, 311 Text Pages, 621,195 Words](assets/corpus-overview.png)

---

## Direct Downloads (`v1.0.1` — Unauthenticated Public Release)

> **v1.0.1 Integrity Fix:** All 40 searchable PDFs were rebuilt using whole-word
> glyph-width wrapping and binary-search font fitting (`scripts/export_pdf.py`),
> passing **~100% `pdftotext` recovery** with **0 out-of-bounds words** across all
> 312 pages (fixing a `v1.0.0` text-overflow bug). Because these PDFs carry a
> synthetic **page-level** invisible text layer over 150 DPI derivative scans (without
> word-level coordinates), we recommend using the structured JSON/TXT or ALTO
> alignment prototype rather than replacing master library PDFs. See
> [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md#release-changelog) for full details.

| Source Archive | Full Searchable PDF Bundle (PDF + TXT + JSON + Catalog) | Lightweight Text/JSON Bundle (No PDFs) | Coverage |
|---|---|---|---|
| **National Library of Montenegro (`dlib.me`)** | [`dlib-me-19-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.1/dlib-me-19-issues-full-searchable-pdfs.zip) (**93.7 MiB**) | [`dlib-me-19-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.1/dlib-me-19-issues-txt-json-stats.zip) (**1.8 MiB**) | 19 issues · 98 pp · 203,967 words (`Cyrl`) |
| **University Library Belgrade (`pretraziva.rs`)** | [`pretraziva-rs-21-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.1/pretraziva-rs-21-issues-full-searchable-pdfs.zip) (**181.6 MiB**) | [`pretraziva-rs-21-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.1/pretraziva-rs-21-issues-txt-json-stats.zip) (**4.0 MiB**) | 21 issues · 214 pp · 417,228 words (`18 Cyrl`, `3 Latn`) |

---

## Key Audit Findings & Reproducible Tooling

Direct untruncated comparison (`scripts/metrics.py`) against legacy embedded
`pdftotext` layers across all **19 `dlib.me` issues (98 pages)** shows why dense
19th/20th-century Cyrillic broadsheets challenge classical OCR:

- **25.6% unmatched words** in order-independent multiset comparison (**74.4%**
  overlap; **71.5%** full-sequence character disagreement and **94.8%** word
  disagreement driven by 4–5 column horizontal splicing). *Measured against our
  Vision transcript, not human-keyed ground truth.*
- **98.5% reduction in mixed-script / alphanumeric token noise** (`0.467%` →
  **`0.007%`** on `dlib.me`; **`0.010%`** on `pretraziva.rs`), separating genuine
  pre-reform Russian passages (163 tokens) from OCR corruption.
- **Confirmed empty PDF restored:** *Глас Црногорца* (Apr 28, 1875 OS, 4 pp., 0 bytes
  embedded → **7,120 words** recovered).
- **Candid API Economics ([`docs/COST_ANALYSIS.md`](docs/COST_ANALYSIS.md)):**
  Our interactive 73-worker agentic run (328 pages incl. benchmark) equals **$98.86**
  in raw Gemini API credits (**~$0.30/page**; $140.00 incl. mixed coordinator). A
  stateless **Gemini Helium Batch API** script drops planning estimates to
  **~$0.03–$0.05/page**, and **hybrid classical+Vision triage** (escalating only the
  hardest ~10% of pages) brings effective library-scale cost to **~$0.007/page**.

![Untruncated Baseline Comparison across 19 dlib.me Issues](assets/dlib-ocr-audit.png)

![Verified Before vs. After Vision OCR Examples](assets/before-after-examples.png)

---

## Repository Structure & Open-Source Reference Scripts

```text
balkan-press-ocr/
├── README.md                      # Overview (EN / SR), downloads, visuals & structure
├── LICENSE                        # CC0 1.0 (contributor text/data) + MIT (scripts/docs)
├── assets/                        # High-DPI PNG charts (re-verified for v1.0.1)
├── docs/
│   ├── METHODOLOGY.md             # Pipeline, validation boundaries & v1.0.1 changelog
│   ├── OCR_AUDIT_REPORT.md        # Untruncated baseline comparison & catalog notes
│   ├── COST_ANALYSIS.md           # Exact measured token receipts + library Batch/hybrid model
│   ├── DATA_SCHEMA.md             # Schema v1.1 specification (JSON, TXT, CSV, PDF)
│   └── CONTRIBUTING_BACK.md       # Honest ingestion & ALTO alignment guide (EN & SR)
├── stats/
│   ├── catalog.json               # Master v1.1 catalog of all 40 issues
│   ├── catalog.csv                # Spreadsheet-ready catalog for archivists
│   └── notable_fixes.json         # All 1,393 logged OCR & compositor annotations
├── corpus/
│   ├── dlib-me/                   # 19 Montenegrin issues (98 pp) — see dlib-me/README.md
│   └── pretraziva-rs/             # 21 Serbian issues (214 pp) — see pretraziva-rs/README.md
└── scripts/
    ├── verify_corpus.py           # Strict content, script, TXT parity & PDF pdftotext verifier
    ├── metrics.py                 # Untruncated exact Levenshtein & script-mixing analyzer
    ├── export_pdf.py              # Whole-word font-fitted searchable PDF builder + QA gate
    ├── align_alto.py              # Coordinate-preserving ALTO 4.4 XML alignment prototype
    └── estimate_cost.py           # Reproducible Neon/Helium API & hybrid-triage cost model
```

### Run Verification & Cost Estimator Locally

```bash
python3 scripts/verify_corpus.py
python3 scripts/estimate_cost.py --pages 10000
```

---

## О пројекту (Српски / Црногорски)

Овај отворени репозиторијум обједињује комплетне двослојне Unicode транскрипте
(`text_verbatim` + `text_normalized` уз очувано изворно писмо и наречје),
структурисане JSON фајлове, отворене Python алате за проверу и анализу трошкова, као
и претраживе PDF фајлове (`v1.0.1`) за **40 целих бројева (311 текстуалних страница +
1 празна полеђина, 621.195 речи)** историјске штампе Црне Горе (`dlib.me`) и Србије
(`pretraziva.rs`) из периода **1875–1940. године**.

Текстови и подаци које је аутор израдио објављени су под **CC0 1.0**, а скрипте под
**MIT** лиценцом (види [`LICENSE`](LICENSE) за права изворних скенова). Водич за
библиотеке и ALTO XML уклапање налази се у
[`docs/CONTRIBUTING_BACK.md`](docs/CONTRIBUTING_BACK.md), а детаљна анализа API
трошкова у [`docs/COST_ANALYSIS.md`](docs/COST_ANALYSIS.md).
