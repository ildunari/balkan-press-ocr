# Balkan Historical Press — Open Vision OCR Corpus & Library Toolkit (1875–1940)

**Отворени OCR корпус и библиотечки алати за историјску штампу Србије и Црне Горе (1875–1940)**

[![Data License: CC0-1.0](https://img.shields.io/badge/Text%20%26%20Data-CC0%201.0-047857.svg)](LICENSE)
[![Code License: MIT](https://img.shields.io/badge/Scripts%20%26%20Docs-MIT-1D4ED8.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v1.1.0-0F172A.svg)](https://github.com/ildunari/balkan-press-ocr/releases/latest)
[![Issues](https://img.shields.io/badge/Complete%20Issues-40%20%2F%2040-1D4ED8.svg)](stats/catalog.csv)
[![Pages](https://img.shields.io/badge/Pages-311%20Text%20%2B%201%20Blank-B45309.svg)](stats/catalog.json)

An open-heritage corpus, library-integration toolkit, and cost study covering **40
complete historical Montenegrin and Serbian newspaper issues (311 text-bearing pages
+ 1 inspected blank verso, 621,200 words, 3.84M Unicode characters)** from
**1875–1940**, transcribed with column-sliced multimodal Vision OCR (**Gemini 4
Neon** & **Gemini Helium**) and backed by structure-preserving ALTO XML rewriting,
spatial & flow searchable PDF builders, deterministic triage, blind human-QA
evaluation, and an offline-tested stateless Batch API runner.

Originally developed by a Biomedical Engineering PhD candidate at Brown University
for historical mapping and archival research (via a student Google Antigravity
subscription), all contributor-created transcriptions, structured JSON data,
library integration scripts, and regression tests are shared openly here.

![Corpus Overview — 40 Complete Issues, 311 Text Pages, 621,200 Words](assets/corpus-overview.png)

---

## Direct Downloads (`v1.1.0` — Unauthenticated Public Release)

> **v1.1.0 Upgrades:**
> - **Structure-preserving byte-level ALTO XML rewriter (`scripts/alto_rewrite.py`):**
>   Patches ONLY `CONTENT` / `SUBS_CONTENT` (and clears stale `WC`/`CC`) on targeted
>   `<String>` elements in-place via `expat` byte offsets — preserving ALTO version
>   (1.4–4.4), units (`mm10`/`pixel`), bare or namespaced tags, IDs, coordinates,
>   `<HYP>`, `<SP>`, and METS article references, verified by canonical SHA-256
>   structure hashing.
> - **312/312 exact 3-mode Poppler PDF parity (`scripts/export_pdf.py`):** Rebuilt
>   all 40 searchable PDFs with hyphen-attached whole-word wrapping and floorless
>   binary search, passing **312/312 exact ordered whitespace-token parity** across
>   Poppler `default`, `-raw`, and `-layout` modes with **0 out-of-bounds words**
>   (plus a new `spatial` coordinate-placement mode when ALTO/hOCR geometry exists).
> - **Stdlib-only strict verifier + 44-test CI suite (`scripts/verify_corpus.py`, `tests/`):**
>   Runs with zero third-party dependencies on clean Python 3 and rejects TXT tail
>   truncation, reversed text, falsified stats, annotation swaps, and CSV drift.

| Source Archive | Full Searchable PDF Bundle (PDF + TXT + JSON + Catalog) | Lightweight Text/JSON Bundle (No PDFs) | Coverage |
|---|---|---|---|
| **National Library of Montenegro (`dlib.me`)** | [`dlib-me-19-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/dlib-me-19-issues-full-searchable-pdfs.zip) | [`dlib-me-19-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/dlib-me-19-issues-txt-json-stats.zip) | 19 issues · 98 pp · 203,969 words (`Cyrl`) |
| **University Library Belgrade (`pretraziva.rs`)** | [`pretraziva-rs-21-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/pretraziva-rs-21-issues-full-searchable-pdfs.zip) | [`pretraziva-rs-21-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/pretraziva-rs-21-issues-txt-json-stats.zip) | 21 issues · 214 pp · 417,231 words (`18 Cyrl`, `3 Latn`; 58 Neon pp / 156 Helium pp) |

---

## Key Audit Findings & Reproducible Tooling

Direct untruncated comparison (`scripts/metrics.py`) against legacy embedded
`pdftotext` layers across all **19 `dlib.me` issues (98 pages)** shows why dense
19th/20th-century Cyrillic broadsheets challenge classical OCR:

- **25.57% unmatched words** in order-independent multiset comparison (**74.43%**
  overlap; **71.48%** full-sequence character disagreement and **94.79%** word
  disagreement driven by 4–5 column horizontal splicing). *Measured against our
  Vision transcript, not human-keyed ground truth.*
- **98.43% reduction in heuristic mixed-script / alphanumeric token flags**
  (`0.467%` → **`0.007%`** on `dlib.me`; **`0.010%`** on `pretraziva.rs`),
  separating genuine pre-reform Russian passages (163 tokens) from OCR noise.
- **Confirmed empty PDF restored:** *Глас Црногорца* (Apr 28, 1875 OS, 4 pp., 0 bytes
  embedded → **7,120 words** recovered).
- **Candid API Economics ([`docs/COST_ANALYSIS.md`](docs/COST_ANALYSIS.md)):**
  Our interactive 73-worker agentic run (328 pages incl. 16-page benchmark) equals
  **$98.86** in raw Gemini API credits (**~$0.30/page**; $140.00 incl. mixed
  coordinator). A stateless **Gemini Helium Batch API** script drops planning
  estimates to **~$0.027–$0.050/page**; over UBSM's published 2014 newspaper count
  (`392,323` pages), hybrid triage planning estimates range from **~$2,700** (10%
  escalation) to **~$6,000** (27% escalation, matching `dlib.me`'s empirical share).

![Untruncated Baseline Comparison across 19 dlib.me Issues](assets/dlib-ocr-audit.png)

![Verified Before vs. After Vision OCR Examples](assets/before-after-examples.png)

---

## Repository Structure & Open-Source Reference Scripts

```text
balkan-press-ocr/
├── README.md                      # Overview (EN / SR), downloads, visuals & structure
├── LICENSE                        # CC0 1.0 (contributor text/data) + MIT (scripts/docs)
├── requirements.txt               # Optional deps for PDF/rapidfuzz/pytest (core verifier is stdlib-only)
├── .github/workflows/ci.yml       # CI: bare-Python stdlib verifier + full pytest regression suite
├── assets/                        # High-DPI PNG charts (verified for v1.1.0)
├── docs/
│   ├── METHODOLOGY.md             # Pipeline, validation boundaries & v1.1.0 changelog
│   ├── OCR_AUDIT_REPORT.md        # Untruncated baseline comparison & search-gain summary
│   ├── COST_ANALYSIS.md           # Exact measured token receipts + library Batch/hybrid model
│   ├── DATA_SCHEMA.md             # Schema v1.1 specification (JSON, TXT, CSV, PDF, ALTO)
│   └── CONTRIBUTING_BACK.md       # Honest library ingestion & ALTO XML patching guide (EN & SR)
├── stats/
│   ├── catalog.json               # Master v1.1 catalog of all 40 issues
│   ├── catalog.csv                # Spreadsheet-ready catalog for archivists
│   └── notable_fixes.json         # All 1,393 logged OCR & compositor annotations
├── corpus/
│   ├── dlib-me/                   # 19 Montenegrin issues (98 pp) — see dlib-me/README.md
│   └── pretraziva-rs/             # 21 Serbian issues (214 pp) — see pretraziva-rs/README.md
├── scripts/
│   ├── geometry.py                # Immutable page/block/line/word model (ALTO v1.4–4.4, Poppler, hOCR)
│   ├── alto_rewrite.py            # Byte-level in-place ALTO XML rewriter + SHA-256 structure check
│   ├── align_alto.py              # Compatibility wrapper delegating to alto_rewrite.py
│   ├── export_pdf.py              # Verified `flow`, `spatial`, and `auto` searchable PDF builder
│   ├── verify_corpus.py           # Stdlib-only strict content/TXT/CSV/stats/privacy/PDF verifier
│   ├── metrics.py                 # Untruncated Levenshtein, heuristic flags & proper-name search gain
│   ├── triage_pages.py            # Deterministic text+ALTO hybrid escalation router (--budget-pages)
│   ├── qa_eval.py                 # Blind stratified human-QA sampler + paired issue-bootstrap CIs
│   ├── run_batch_ocr.py           # Offline-tested SQLite-checkpointed Gemini Batch API runner
│   └── estimate_cost.py           # Reproducible observed & library-scale API cost model
└── tests/                         # 44 regression & adversarial tampering tests (pytest)
```

### Quick Start Locally

```bash
# Zero third-party dependencies required:
python3 scripts/verify_corpus.py
python3 scripts/estimate_cost.py --pages 392323 --escalation-pct 27

# Full test suite (after `pip install -r requirements.txt` + poppler-utils):
pytest -v tests/
```

---

## О пројекту (Српски / Црногорски)

Овај отворени репозиторијум обједињује двослојне Unicode транскрипте
(`text_verbatim` + `text_normalized` уз очувано изворно писмо и наречје),
структурисане JSON фајлове, отворене Python алате за проверу, тријажу, евалуацију и
**ин-плејс измену ALTO XML фајлова без промене структуре (`scripts/alto_rewrite.py`)**,
као и претраживе PDF фајлове (`v1.1.0`) за **40 целих бројева (311 текстуалних
страница + 1 празна полеђина, 621.200 речи)** историјске штампе Црне Горе (`dlib.me`)
и Србије (`pretraziva.rs`, 58 страница Gemini 4 Neon / 156 страница Gemini Helium) из
периода **1875–1940. године**.

Текстови и подаци које је аутор израдио објављени су под **CC0 1.0**, а скрипте под
**MIT** лиценцом (види [`LICENSE`](LICENSE) за права изворних скенова). Водич за
библиотеке и ALTO XML уклапање налази се у
[`docs/CONTRIBUTING_BACK.md`](docs/CONTRIBUTING_BACK.md), а детаљна анализа API
трошкова у [`docs/COST_ANALYSIS.md`](docs/COST_ANALYSIS.md).
