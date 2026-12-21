# Balkan Historical Press — Open Vision OCR Corpus (1875–1940)

**Отворени OCR корпус историјске штампе Србије и Црне Горе (1875–1940)**

[![License: CC0-1.0](https://img.shields.io/badge/Corpus%20License-CC0%201.0%20Public%20Domain-047857.svg)](LICENSE)
[![Issues](https://img.shields.io/badge/Complete%20Issues-40%20%2F%2040-1D4ED8.svg)](stats/catalog.csv)
[![Pages](https://img.shields.io/badge/Pages%20Transcribed-312%20%2F%20312-1D4ED8.svg)](stats/catalog.json)
[![Words](https://img.shields.io/badge/Clean%20Words-621%2C045-B45309.svg)](stats/catalog.json)

A public-domain, librarian-ready archive of **40 complete historical Montenegrin and
Serbian newspaper issues (312 pages, 621,045 words, 3.84M Unicode characters)**
spanning **1875–1940**, restored with column-sliced multimodal Vision OCR and delivered
as:

1. **Clean UTF-8 plain text** (`*_full_text.txt`) in true column reading order
2. **Dual-layer structured JSON** (`*_ocr.json`) with verbatim diplomatic text,
   modernized searchable text, headings, named entities (`11,519` people, `6,830`
   places), and `1,318` documented baseline OCR/compositor notes
3. **Searchable Unicode PDFs** (`*_searchable.pdf`, **346 MB** total across all 40
   issues) published as 1-click ZIP bundles on [GitHub Releases](https://github.com/ildunari/balkan-press-ocr/releases/latest)

![Corpus Overview — 40 Complete Issues, 312 Pages, 621,045 Clean Words](assets/corpus-overview.png)

---

## Quick Downloads for Digital Libraries & Researchers

All full-resolution **searchable Unicode PDFs** (with invisible `DejaVuSans` text layers
verified via `pdftotext`) and lightweight text/JSON bundles are available for direct,
unauthenticated download under **CC0 1.0 Public Domain**:

| Source Archive | Full Searchable PDF Bundle (PDF + TXT + JSON + Catalog) | Lightweight Text/JSON Bundle (No PDFs) | Coverage |
|---|---|---|---|
| **National Library of Montenegro (`dlib.me`)** | [`dlib-me-19-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.0/dlib-me-19-issues-full-searchable-pdfs.zip) (**93.5 MiB**) | [`dlib-me-19-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.0/dlib-me-19-issues-txt-json-stats.zip) (**1.6 MiB**) | 19 issues · 98 pp · 203,823 words (1875–1940) |
| **University Library Belgrade (`pretraziva.rs`)** | [`pretraziva-rs-21-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.0/pretraziva-rs-21-issues-full-searchable-pdfs.zip) (**180.8 MiB**) | [`pretraziva-rs-21-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.0.0/pretraziva-rs-21-issues-txt-json-stats.zip) (**3.2 MiB**) | 21 issues · 214 pp · 417,222 words (1888–1939) |

---

## What We Found in Legacy Archival OCR

Direct page-by-page benchmarking against legacy embedded `pdftotext` layers across all
**19 `dlib.me` issues (98 pages)** shows why historical Cyrillic broadsheets often fail
keyword searches:

- **26.7% of printed words** were missing, corrupted, or unsearchable in legacy OCR
  (weighted word recall **73.3%**; up to **51.9%** missing in 1880 and **100%** blank in 1875).
- **64.9% sequence CER / 71.4% WER** caused primarily by horizontal splicing across
  4–5 newspaper columns and bottom-of-page feuilletons.
- **91.5% reduction in mixed-script / Russian-glyph garbage** (`0.47%` → **`0.04%`** on
  `dlib.me`; **`0.01%`** across `pretraziva.rs`).
- **10 completely blank (0%-OCR) pages** restored to 100% full-text searchability
  (*Glas Crnogorca* Apr 28, 1875 [4 pp.] + *Beogradske novine* Feb 29, 1916 [6 pp.]).

![Quantitative Baseline OCR Audit across 19 dlib.me Issues](assets/dlib-ocr-audit.png)

![Real Before vs. After Vision OCR Examples](assets/before-after-examples.png)

---

## Repository Structure

```text
balkan-press-ocr/
├── README.md                      # Project overview (EN / SR) & direct download links
├── LICENSE                        # CC0 1.0 Public Domain (corpus) + MIT (docs/scripts)
├── assets/                        # Publication-grade PNG visuals & OCR audit charts
├── docs/
│   ├── METHODOLOGY.md             # Column-sliced Vision OCR pipeline & dual-layer design
│   ├── OCR_AUDIT_REPORT.md        # Quantitative baseline error analysis & catalog errata
│   ├── DATA_SCHEMA.md             # Exact specification for TXT, JSON, CSV & Searchable PDFs
│   └── CONTRIBUTING_BACK.md       # Ingestion guide for digital libraries (EN & SR)
├── stats/
│   ├── catalog.json               # Master machine-readable index of all 40 issues
│   ├── catalog.csv                # Spreadsheet-ready catalog for archivists & researchers
│   └── notable_fixes.json         # All 1,318 logged OCR fixes & compositor annotations
├── corpus/
│   ├── dlib-me/                   # 19 Montenegrin issues (98 pp) — see dlib-me/README.md
│   └── pretraziva-rs/             # 21 Serbian issues (214 pp) — see pretraziva-rs/README.md
└── scripts/
    └── verify_corpus.py           # Reproducible integrity & schema verification script
```

### Browse by Institution
- **[National Library of Montenegro (`corpus/dlib-me/`)](corpus/dlib-me/README.md)** —
  *Глас Црногорца* (8 issues, 1875–1915), *Слободна мисао* (10 issues, 1922–1940), *Зета* (1930)
- **[University Library "Svetozar Marković" (`corpus/pretraziva-rs/`)](corpus/pretraziva-rs/README.md)** —
  *Мале новине* (1888), *Народна скупштина* (1890), *Полицијски гласник* (1901, 1910),
  *Тежак* (1905, 1911, 1925), *Правда* (Belgrade & Thessaloniki, 1908–1939),
  *Beogradske novine* (Latin script, 1916–1917), *Време* (1925, 1932, 1937)

### Verify Locally

```bash
python3 scripts/verify_corpus.py
```

---

## О пројекту (Српски / Црногорски)

Овај отворени репозиторијум обједињује комплетне, визуелно верификоване Unicode
транскрипте, структурисане JSON скупове података и претраживе PDF фајлове за **40
целих бројева (312 страница, 621.045 речи)** историјске штампе Црне Горе (`dlib.me`)
и Србије (`pretraziva.rs`) из периода **1875–1940. године**.

Сав материјал је уступљен у **јавно добро (CC0 1.0)** без икаквих ограничења, са циљем
да дигиталним библиотекама, архивима и истраживачима олакша замену или допуну
старијих OCR слојева. Детаљна упутства за увоз налазе се у
[`docs/CONTRIBUTING_BACK.md`](docs/CONTRIBUTING_BACK.md) и
[`docs/OCR_AUDIT_REPORT.md`](docs/OCR_AUDIT_REPORT.md).

### Attribution / Захвалност
Original digitized page scans belong to the collections of the **National Library of
Montenegro "Đurđe Crnojević"** (`dlib.me`) and the **University Library "Svetozar
Marković", Belgrade** (`pretraziva.rs` / `istorijskenovine.unilib.rs`).
