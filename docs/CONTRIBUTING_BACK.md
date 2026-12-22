# Guide for Digital Libraries & Archivists

🌐 **Language / Језик:** **English** | [Српски (ћирилица)](sr/CONTRIBUTING_BACK.md) | [Back to README](../README.md)

## English

All contributor-created transcriptions, structured JSON files, verification scripts,
and audit datasets in this repository are released freely under **CC0 1.0** (data) /
**MIT** (scripts) — see [`LICENSE`](../LICENSE) for third-party scan and copyright
boundaries.

### Direct Download Bundles (`v1.1.0` — GitHub Releases)

Visit the [latest GitHub Release](https://github.com/ildunari/balkan-press-ocr/releases/latest)
for unauthenticated 1-click downloads:

| Source Archive | Full Searchable PDF Bundle (PDF + TXT + JSON + Catalog) | Lightweight Text/JSON Bundle | Coverage |
|---|---|---|---|
| **dlib.me** (National Library of Montenegro) | `dlib-me-19-issues-full-searchable-pdfs.zip` | `dlib-me-19-issues-txt-json-stats.zip` | 19 issues · 98 pp |
| **pretraziva.rs** (University Library Belgrade) | `pretraziva-rs-21-issues-full-searchable-pdfs.zip` | `pretraziva-rs-21-issues-txt-json-stats.zip` | 21 issues · 214 pp |

### Honest Integration Guidance (Especially for `Bnl Viewer` / METS-ALTO / Solr)

1. **Best immediate archival asset — `text_verbatim` in `*_ocr.json`:**
   - For historical scholarship, Montenegrin/Serbian dialect fidelity, and faithful
     indexing, start with **`text_verbatim`** (primary diplomatic layer preserving
     original script and dialect). **`text_normalized`** (and `*_full_text.txt`)
     provides an auxiliary dehyphenated search layer; pages kept identical to
     verbatim are explicitly tagged `normalization_status: "verbatim_passthrough"`.
2. **Structure-preserving ALTO XML rewriting (`scripts/alto_rewrite.py`) — built for `Bnl Viewer`:**
   - In UBSM's 2014 IFLA presentation on historical newspapers, manual OCR
     correction was noted as paused because existing editing tools altered the
     structure of METS/ALTO files.
   - [`scripts/alto_rewrite.py`](../scripts/alto_rewrite.py) addresses that exact
     constraint: it uses `xml.parsers.expat` byte offsets to patch **only**
     `CONTENT` / `SUBS_CONTENT` (and strip stale `WC`/`CC`) on targeted `<String>`
     elements in-place.
   - Original ALTO version (`1.4` through `4.4`), measurement units (`mm10`,
     `pixel`), bare unprefixed tags, all IDs, coordinates, `<HYP>`, `<SP>`,
     `<TextBlock>`/`<TextLine>` hierarchy, and METS article references remain
     untouched — verified on every run via canonical SHA-256 structure hashing.
   - Tested locally on controlled edge cases and 36 public National Library of
     Luxembourg (`Bnl Viewer` sample) ALTO files, but **not yet tested on a live
     UBSM METS/ALTO package**. A single sample METS/ALTO issue + scan from UBSM is
     all that is needed for a real integration check.
3. **About the `*_searchable.pdf` files (`export_pdf.py`):**
   - All 40 released PDFs in `v1.1.0` pass **312/312 exact ordered whitespace-token
     parity** across Poppler `default`, `-raw`, and `-layout` modes with **0
     out-of-bounds words**.
   - However, those released PDFs carry a synthetic **page-level** invisible text
     layer (`mode="flow"`) over compact 150 DPI derivative JPEGs — they do **not**
     carry word-level coordinates, so **we do not recommend replacing master library
     PDFs** with these derivatives.
   - When real ALTO/hOCR word boxes are available, `export_pdf.py --build-from-alto`
     (or `mode="spatial"`) places invisible text directly onto measured word boxes
     using font height and horizontal scaling (`Tz`).
4. **Hybrid triage & blind human QA (`triage_pages.py`, `qa_eval.py`, `run_batch_ocr.py`):**
   - Rather than running a Vision LLM on every page of a large archive, libraries can
     score legacy ALTO/TXT pages with [`scripts/triage_pages.py`](../scripts/triage_pages.py),
     run a controlled Batch API pilot with [`scripts/run_batch_ocr.py`](../scripts/run_batch_ocr.py),
     and measure true ground-truth CER/WER & entity recall with [`scripts/qa_eval.py`](../scripts/qa_eval.py).
5. **Attribution question (`NLS_00014`):**
   - The three *Beogradske novine* issues (1916–1917) carry `NLS_00014_*` identifiers.
     If these master scans should be credited specifically to the National Library of
     Serbia alongside UBSM, please let us know and we will update `catalog.json` and
     `README.md` immediately.

---

## Српски / Црногорски

Сви транскрипти, JSON скупови података, извештаји и скрипте које је аутор израдио
објављени су слободно под лиценцама **CC0 1.0** (подаци) и **MIT** (скрипте). Изворни
скенови остају власништво матичних библиотека (`dlib.me`, `pretraziva.rs`, Народна
библиотека Србије).

### Препоручени начин коришћења у библиотечким системима

- **Ин-плејс измена ALTO XML фајлова (`scripts/alto_rewrite.py`):** Алат мења
  искључиво препознати текст (`CONTENT` / `SUBS_CONTENT`) на нивоу бајтова у
  постојећем ALTO фајлу (верзије 1.4–4.4, укључујући `mm10` без префикса). Ознаке
  блокова, редова и речи, координате, `<HYP>` и везе са структуром чланака остају
  непромењени, што се аутоматски проверава SHA-256 хашом структуре на сваком фајлу.
- **За пуну претрагу и истраживање:** Најпоузданији је изворни слој `text_verbatim`
  у `*_ocr.json` (са очуваним изворним писмом и наречјем), уз помоћни нормализовани
  слој `text_normalized` и чисти `*_full_text.txt`.
- **О претраживим PDF фајловима (`v1.1.0`):** Свих 40 PDF фајлова пролази **312/312
  тачног поретка речи** кроз `pdftotext` (`default`, `-raw`, `-layout`) без изласка
  ван маргина, али текстуални слој је на **нивоу странице** преко смањених 150 DPI
  копија скена. Због тога **не препоручујемо** замену библиотечких мастер PDF-ова;
  када постоје ALTO координате, `export_pdf.py` подржава и просторни (`spatial`) мод.
