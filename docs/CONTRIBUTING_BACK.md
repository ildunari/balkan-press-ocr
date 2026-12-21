# Guide for Digital Libraries & Archivists / Водич за библиотеке и архиве

## English

All transcriptions, JSON corpora, audit tables, and searchable Unicode PDFs in this
repository are released under **CC0 1.0 (Public Domain)** so digitizing institutions
can adopt them immediately with zero licensing friction.

### Direct Download Bundles (GitHub Releases)

Visit the [latest GitHub Release](https://github.com/ildunari/balkan-press-ocr/releases/latest)
to download complete institutional packages in one click:

| Archive / Institution | Bundle | Contents | Size |
|---|---|---|---|
| **dlib.me** (National Library of Montenegro) | `dlib-me-19-issues-full-searchable-pdfs.zip` | All 19 searchable Unicode PDFs + UTF-8 TXT + JSON + catalog (98 pages) | 93.5 MiB |
| **dlib.me** (lightweight text/data only) | `dlib-me-19-issues-txt-json-stats.zip` | All 19 UTF-8 TXT + JSON + catalog (no PDFs) | 1.6 MiB |
| **pretraziva.rs** (University Library Belgrade) | `pretraziva-rs-21-issues-full-searchable-pdfs.zip` | All 21 searchable Unicode PDFs + UTF-8 TXT + JSON + catalog (214 pages) | 180.8 MiB |
| **pretraziva.rs** (lightweight text/data only) | `pretraziva-rs-21-issues-txt-json-stats.zip` | All 21 UTF-8 TXT + JSON + catalog (no PDFs) | 3.2 MiB |

### Integration Options

1. **Drop-in Searchable PDF replacement:** Replace or supplement legacy PDFs directly
   with `<slug>_searchable.pdf` (tested with `pdftotext` for full Serbian Cyrillic &
   Croato-Serbian Latin Unicode search).
2. **Search-index re-ingestion (Solr / Elastic / DSpace / Fedora):** Feed
   `<slug>_full_text.txt` directly into your existing full-text index while retaining
   your original master archival TIFF/JP2/PDF scans untouched.
3. **Structured authority & entity enrichment:** Import `named_entities` (`people`,
   `places`, `dates`, `units_orgs`) and `headings` from `<slug>_ocr.json` to power
   faceted search or prosopographical indexes.

---

## Српски / Црногорски

Сви транскрипти, JSON скупови података, извештаји о квалитету и претраживи Unicode
PDF фајлови у овом репозиторијуму објављени су под **CC0 1.0 (јавно добро)**, те их
националне и универзитетске библиотеке, архиви и истраживачи могу слободно преузимати,
уграђивати у своје дигиталне репозиторијуме и користити без икаквих ограничења.

### Како преузети комплетне пакете

На страници [GitHub Releases](https://github.com/ildunari/balkan-press-ocr/releases/latest)
налазе се четири спремна ZIP пакета (раздвојена по институцији — `dlib.me` и `pretraziva.rs`,
у пуној верзији са претраживим PDF фајловима или у лаганој TXT/JSON верзији за директно
индексирање).

### Могућности уградње

- **Замена или допуна PDF-а:** Фајлови `*_searchable.pdf` садрже оригинални скен са
  уграђеним невидљивим Unicode ћириличким (односно латиничким за *Београдске новине*
  1916–1917) текстуалним слојем, провереним помоћу `pdftotext`.
- **Директно реиндексирање претраге:** Фајлови `*_full_text.txt` дају чист, по
  ступцима уређен UTF-8 текст по страницама, спреман за увоз у постојеће системе
  претраге без мењања изворних скенова.
- **Претрага по ентитетима:** Сваки `*_ocr.json` садржи оба слоја текста (изворни и
  савремено нормализовани), наслове чланака и извучене спискове личности, места, датума
  и установа.
