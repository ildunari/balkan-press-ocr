# Шема података (`v1.1`) и формати фајлова

🌐 **Језик / Language:** [English](../DATA_SCHEMA.md) | **Српски (ћирилица)** | [Назад на README](../../README.sr.md)

Сваки број у репозиторијуму објављен је у усклађеном TXT, JSON и претраживом PDF
формату, а конзистентност свих фајлова проверава
[`scripts/verify_corpus.py`](../../scripts/verify_corpus.py) на чистом Python-у 3.

## Именовање бројева

Ознаке прате облик `<публикација>-<ГГГГ>-<ММ>-<ДД>` према датуму на насловној
страни (јулијански датуми пре 1919. назначени су у пољу `title`):

| Префикс | Публикација | Установа | Писмо (`script_iso`) |
|---|---|---|---|
| `gc-` | *Глас Црногорца* | `dlib.me` | `Cyrl` |
| `sm-` | *Слободна мисао* | `dlib.me` | `Cyrl` |
| `zeta-` | *Зета* | `dlib.me` | `Cyrl` |
| `bn-` | *Beogradske novine* (1916–1917) | `pretraziva.rs` | `Latn` |
| `mn-` | *Мале новине* | `pretraziva.rs` | `Cyrl` |
| `ns-` | *Народна скупштина* | `pretraziva.rs` | `Cyrl` |
| `pg-` | *Полицијски гласник* | `pretraziva.rs` | `Cyrl` |
| `pravda-` | *Правда* (Београд и Солун) | `pretraziva.rs` | `Cyrl` |
| `tezak-` | *Тежак* | `pretraziva.rs` | `Cyrl` |
| `vreme-` | *Време* | `pretraziva.rs` | `Cyrl` |

## 1. Чист UTF-8 текст (`<slug>_full_text.txt`)

UTF-8 (без BOM-а) са заглављем метаподатака и јасним разделницима
`==================== PAGE N / TOTAL ====================`. За сваку страницу
садржи тачан текст из `text_normalized` (или `[Blank verso page]` за празну
полеђину `tezak-1911-09-30` стр. 10).

## 2. Структурисани JSON (`<slug>_ocr.json`, Schema `1.1`)

Кључна поља и гаранције (пун пример JSON структуре налази се у
[енглеској спецификацији](../DATA_SCHEMA.md)):

- **`schema_version`:** `"1.1"`.
- **`script_iso`:** ISO 15924 код (`Cyrl`, `Latn` или `Zyyy` за празну страницу),
  аутоматски проверен према стварним Unicode знаковима у тексту.
- **`text_verbatim` / `text_normalized`** (са алијасима `full_text_cyrillic` /
  `normalized_cyrillic` ради компатибилности): изворни архивски и помоћни
  нормализовани слој.
- **`normalization_status`:** `"normalized"`, `"verbatim_passthrough"` (када је
  `text_normalized == text_verbatim`, нпр. на `bn-1916-02-29`, `gc-1890-03-18`,
  `sm-1933-08-06`), или `"blank_verso"`.
- **`baseline_status`:** `"available"`, `"confirmed_empty"` (потврђених 0 бајтова
  на `gc-1875-04-28`) или `"not_audited"` (свих 21 београдских бројева).
- **`source_url_precision`:** `"issue"` (директан линк на број/PDF) или
  `"portal_only"` (8 бројева из трећег таласа са `dlib.me` где директан хаш URL
  није сачуван).
- **`notable_ocr_fixes`:** Уједначени JSON објекти; `verify_corpus.py` проверава
  потпуну мултискупну једнакост са `stats/notable_fixes.json`.

## 3. Претраживи PDF (`<slug>_searchable.pdf`, GitHub Releases)

Генерисани скриптом [`scripts/export_pdf.py`](../../scripts/export_pdf.py) преко
смањених 150 DPI JPEG скенова са невидљивим `DejaVuSans` слојем (`TextRenderMode 3`).
У издању `v1.1.0` свих 40 PDF фајлова пролази **312/312 тачног поретка речи** у
`default`, `-raw` и `-layout` режимима алата `pdftotext` са **0 речи ван
странице**. За просторно означавање речи на скеновима, `export_pdf.py` подржава
`spatial` мод (уз ALTO/hOCR координате), а за постојеће ALTO архиве препоручује се
[`scripts/alto_rewrite.py`](../../scripts/alto_rewrite.py).
