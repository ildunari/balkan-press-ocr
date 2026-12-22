# Guide for Digital Libraries & Archivists / Водич за библиотеке и архиве

## English

All contributor-created transcriptions, structured JSON files, verification scripts,
and audit datasets in this repository are released freely under **CC0 1.0** (data) /
**MIT** (scripts) — see [`LICENSE`](../LICENSE) for third-party scan and copyright
boundaries.

### Direct Download Bundles (`v1.0.1` — GitHub Releases)

Visit the [latest GitHub Release](https://github.com/ildunari/balkan-press-ocr/releases/latest)
for unauthenticated 1-click downloads:

| Source Archive | Full Searchable PDF Bundle (PDF + TXT + JSON + Catalog) | Lightweight Text/JSON Bundle | Coverage |
|---|---|---|---|
| **dlib.me** (National Library of Montenegro) | `dlib-me-19-issues-full-searchable-pdfs.zip` | `dlib-me-19-issues-txt-json-stats.zip` | 19 issues · 98 pp |
| **pretraziva.rs** (University Library Belgrade) | `pretraziva-rs-21-issues-full-searchable-pdfs.zip` | `pretraziva-rs-21-issues-txt-json-stats.zip` | 21 issues · 214 pp |

### Honest Integration Guidance (Especially for `Bnl Viewer` / METS-ALTO / Solr)

1. **Best immediate asset — Structured Text (`*_ocr.json` / `*_full_text.txt`):**
   - For historical scholarship and Montenegrin/Serbian dialect fidelity, prefer
     **`text_verbatim`** for archival display and **`text_normalized`** (which
     preserves original Latin/Cyrillic script and regional dialect while resolving
     line-break hyphens) for full-text search indexing.
2. **About the `*_searchable.pdf` files (Important):**
   - As of `v1.0.1`, all 40 PDFs pass 100% whole-word `pdftotext` extraction with
     zero clipping or out-of-bounds words.
   - However, they embed a **page-level** invisible text layer over compact 150 DPI
     derivative JPEGs — they do **not** include word-level `(x, y, w, h)` coordinates.
     Accordingly, **we do not recommend replacing master library PDFs** with these
     derivatives.
3. **Recommended path for `pretraziva.rs` (`Bnl Viewer` + ALTO XML + Solr):**
   - Keep the library's existing master scans and CCS docWorks / ALTO word-box
     geometry untouched, and upgrade only `String/@CONTENT` inside ALTO XML on
     pages where legacy OCR underperforms.
   - [`scripts/align_alto.py`](../scripts/align_alto.py) provides an open-source
     prototype for coordinate-preserving ALTO 4.4 alignment (anchoring Vision tokens
     to existing word boxes via 4-gram voting + monotonic matching without ever
     fabricating fake coordinates).
   - If UBSM or `dlib.me` would like to test this on a single real METS/ALTO issue
     export, we are happy to pilot it collaboratively.
4. **Attribution question (`NLS_00014`):**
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

- **За пуну претрагу и анализу:** Најкориснији су структурисани фајлови `*_ocr.json`
  (са оба слоја: изворни `text_verbatim` и нормализовани `text_normalized`, уз
  очувано изворно писмо и наречје) и чисти `*_full_text.txt`.
- **О претраживим PDF фајловима (`v1.0.1`):** Свих 40 PDF фајлова у издању `v1.0.1`
  исправно враћа ~100% текста преко `pdftotext` без одсецања, али текстуални слој је
  постављен на **нивоу странице** (без координата појединачних речи) преко смањених
  150 DPI копија скена. Због тога **не препоручујемо** да ови PDF-ови замене
  библиотечке мастер PDF фајлове.
- **ALTO XML за `Bnl Viewer` / Solr:** За системе са означавањем погодака на слици
  (као што је `istorijskenovine.unilib.rs`), прави пут је задржавање постојећих
  ALTO координата речи уз замену само препознатог текста (`String/@CONTENT`).
  Отворени прототип налази се у [`scripts/align_alto.py`](../scripts/align_alto.py).
