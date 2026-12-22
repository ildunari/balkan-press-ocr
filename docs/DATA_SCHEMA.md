# Data Schema (v1.1) & File Formats

🌐 **Language / Језик:** **English** | [Српски (ћирилица)](sr/DATA_SCHEMA.md) | [Back to README](../README.md)

Every issue in this repository is delivered in synchronized plain-text, structured
JSON, and searchable Unicode PDF formats, backed by strict stdlib-only automated
verification in [`scripts/verify_corpus.py`](../scripts/verify_corpus.py).

---

## Canonical Issue Naming

Slugs follow `<publication>-<YYYY>-<MM>-<DD>` based on the printed masthead date
(Julian Old Style dates for pre-1919 issues are noted in `title`):

| Prefix | Publication | Institution | Script (`script_iso`) |
|---|---|---|---|
| `gc-` | *Глас Црногорца* (*Glas Crnogorca*) | `dlib.me` | `Cyrl` |
| `sm-` | *Слободна мисао* (*Slobodna misao*) | `dlib.me` | `Cyrl` |
| `zeta-` | *Зета* (*Zeta*) | `dlib.me` | `Cyrl` |
| `bn-` | *Beogradske novine* (1916–1917) | `pretraziva.rs` | `Latn` |
| `mn-` | *Мале новине* (*Male novine*) | `pretraziva.rs` | `Cyrl` |
| `ns-` | *Народна скупштина* (*Narodna skupština*) | `pretraziva.rs` | `Cyrl` |
| `pg-` | *Полицијски гласник* (*Policijski glasnik*) | `pretraziva.rs` | `Cyrl` |
| `pravda-` | *Правда* (*Pravda*, Belgrade & Thessaloniki) | `pretraziva.rs` | `Cyrl` |
| `tezak-` | *Тежак* (*Težak*) | `pretraziva.rs` | `Cyrl` |
| `vreme-` | *Време* (*Vreme*) | `pretraziva.rs` | `Cyrl` |

---

## 1. Plain UTF-8 Text (`<slug>_full_text.txt`)

- **Encoding:** UTF-8 (no BOM), LF line endings.
- **Contents:** Metadata header lines (`# ...`), explicit page delimiters
  (`==================== PAGE N / TOTAL ====================`), and exact
  per-page `text_normalized` content (or `[Blank verso page]` for genuine blank
  verso pages such as `tezak-1911-09-30` page 10), verified page-by-page against
  `<slug>_ocr.json` with zero truncation tolerance.

---

## 2. Structured Archival JSON (`<slug>_ocr.json`, Schema `1.1`)

```json
{
  "schema_version": "1.1",
  "slug": "sm-1933-08-06",
  "institution": "dlib.me",
  "title": "Slobodna misao (Nikšić, Aug 6, 1933 — No. 29)",
  "models": ["gemini-helium-high"],
  "model": "gemini-helium-high",
  "script": "Serbian Cyrillic",
  "script_iso": "Cyrl",
  "source_url": "https://www.dlib.me/fajlovi/p1gnhkftme1nui17h5hgk18pqca35.pdf",
  "source_url_precision": "issue",
  "baseline_status": "available",
  "page_count": 6,
  "text_pages": 6,
  "blank_pages": 0,
  "pages": [
    {
      "page": 1,
      "page_status": "text",
      "normalization_status": "verbatim_passthrough",
      "model": "gemini-helium-high",
      "script": "Serbian Cyrillic",
      "script_iso": "Cyrl",
      "columns": 5,
      "headings": ["Питање овогодишњег извоза"],
      "text_verbatim": "Original diplomatic transcription...",
      "text_normalized": "Original diplomatic transcription...",
      "full_text_cyrillic": "(backward-compatible alias of text_verbatim)",
      "normalized_cyrillic": "(backward-compatible alias of text_normalized)",
      "named_entities": {
        "people": ["..."],
        "places": ["..."],
        "dates": ["..."],
        "units_orgs": ["..."]
      },
      "notable_ocr_fixes": [
        { "note": "Baseline mangled masthead '»миклчлЈ' -> 'СЛОБОДНА МИСАО'" }
      ],
      "baseline_status": "available",
      "baseline_old_ocr_chars": 13915
    }
  ],
  "stats": [
    {
      "page": 1,
      "baseline_status": "available",
      "old_chars": 13915,
      "new_chars": 13655,
      "old_words": 2310,
      "new_words": 2274,
      "char_edits": 9812,
      "word_edits": 2150,
      "char_disagreement": 0.72,
      "word_disagreement": 0.94,
      "word_overlap_recall": 0.77,
      "word_overlap_f1": 0.76,
      "baseline_mixed_or_alnum_pct": 0.36,
      "new_mixed_or_alnum_pct": 0.0,
      "new_russian_orthography_tokens": 0,
      "notable_fixes_count": 9
    }
  ]
}
```

### Key Schema `1.1` Guarantees
- **`script_iso`:** Standard ISO 15924 code (`Cyrl`, `Latn`, or `Zyyy` for blank
  pages), verified directly against the Unicode code points in the page text.
- **`normalization_status`:** Explicitly marks `"normalized"`,
  `"verbatim_passthrough"` (when `text_normalized == text_verbatim`, e.g., on
  `bn-1916-02-29`, `gc-1890-03-18`, `sm-1933-08-06`), or `"blank_verso"`.
- **`baseline_status`:** Explicitly distinguishes `"available"` (legacy text
  present), `"confirmed_empty"` (verified 0-byte PDF text layer on `gc-1875-04-28`),
  and `"not_audited"` (Belgrade `pretraziva.rs` issues where live baseline was not
  audited programmatically).
- **`source_url_precision`:** Distinguishes `"issue"` (direct issue/PDF URL) from
  `"portal_only"` (the 8 Wave 3 `dlib.me` issues whose direct viewer-session PDF
  hash URL was not captured during acquisition).
- **`notable_ocr_fixes`:** Every entry is a uniform JSON object; `verify_corpus.py`
  enforces exact multiset equality between `stats/notable_fixes.json` and the union
  of all 40 issue JSONs.

---

## 3. Searchable Unicode PDF (`<slug>_searchable.pdf` — GitHub Releases)

Published as direct ZIP assets on [GitHub Releases](https://github.com/ildunari/balkan-press-ocr/releases/latest)
and built with [`scripts/export_pdf.py`](../scripts/export_pdf.py):

- **Image layer:** Compact derivative JPEGs (~150 DPI, longest side capped at
  ~1,650–2,000 px in Wave 1 and ~1,800–2,600 px working scans in Tier 2 / Wave 3) —
  intended for lightweight archival sharing, not master preservation.
- **Released `flow` text layer:** Synthetic **page-level** invisible `DejaVuSans`
  Unicode text overlay (`PDF TextRenderMode 3`), reflowed with hyphen-attached
  whole-word wrapping and floorless binary search inside 24-pt margins. Passes
  **312/312 exact ordered whitespace-token parity** across Poppler `default`,
  `-raw`, and `-layout` modes with **0 out-of-bounds words**.
- **Optional `spatial` mode (`export_pdf.py --build-from-alto`):** When real ALTO
  XML or hOCR word bounding boxes are available, places invisible text directly onto
  measured word boxes with font height and horizontal scaling (`Tz`) rather than
  synthetic flow lines. For in-place viewer highlighting in `Bnl Viewer` / Solr,
  prefer [`scripts/alto_rewrite.py`](../scripts/alto_rewrite.py).
