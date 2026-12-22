# Историјска штампа Балкана — отворени Vision OCR корпус и библиотечки алати (1875–1940)

🌐 **Језик / Language:** [English](README.md) | **Српски (ћирилица)**

[![Лиценца података: CC0-1.0](https://img.shields.io/badge/Текстови%20и%20подаци-CC0%201.0-047857.svg)](LICENSE)
[![Лиценца кода: MIT](https://img.shields.io/badge/Скрипте%20и%20документација-MIT-1D4ED8.svg)](LICENSE)
[![Издање](https://img.shields.io/badge/Издање-v1.1.0-0F172A.svg)](https://github.com/ildunari/balkan-press-ocr/releases/latest)
[![Бројеви](https://img.shields.io/badge/Цели%20бројеви-40%20%2F%2040-1D4ED8.svg)](stats/catalog.csv)
[![Странице](https://img.shields.io/badge/Странице-311%20текст%20%2B%201%20празна-B45309.svg)](stats/catalog.json)

Отворени корпус, библиотечки алати и анализа трошкова за **40 целих бројева
историјске штампе Црне Горе и Србије (311 текстуалних страница + 1 прегледана
празна полеђина, 621.200 речи, 3,84 милиона Unicode карактера)** из периода
**1875–1940. године**. Транскрипција је рађена вишестубачним мултимодалним
Vision OCR приступом (**Gemini 4 Neon** и **Gemini Helium**), уз отворене Python
скрипте за ин-плејс измену ALTO XML фајлова без промене структуре, претраживе PDF
фајлове (просторни и текстуални мод), тријажу страница, слепу људску проверу
тачности и офлајн тестирану Batch API скрипту.

Поступак је првобитно развијен за лично историјско мапирање и архивско истраживање
(докторанд биомедицинског инжењерства на Универзитету Браун, преко студентске
претплате на Google Antigravity). Сви ауторски транскрипти, структурисани JSON
подаци, скрипте за интеграцију у библиотечке системе и тестови објављени су
слободно овде.

![Преглед корпуса — 40 целих бројева, 311 текстуалних страница, 621.200 речи](assets/corpus-overview.png)

---

## Директно преузимање (`v1.1.0` — јавно издање без пријаве)

> **Шта је ново у издању `v1.1.0`:**
> - **Бајт-прецизна измена ALTO XML фајлова ([`scripts/alto_rewrite.py`](scripts/alto_rewrite.py)):**
>   Мења искључиво препознати текст (`CONTENT` / `SUBS_CONTENT`) и уклања застареле
>   атрибуте `WC`/`CC` само на измењеним `<String>` елементима преко тачних `expat`
>   бајт-позиција. Верзија ALTO-а (`1.4`–`4.4`), мерне јединице (`mm10`/`pixel`),
>   ознаке без префикса, идентификатори, координате, `<HYP>`, `<SP>` и METS везе са
>   чланцима остају непромењени, што се проверава канонским SHA-256 хашом структуре.
> - **312/312 тачног поретка речи кроз сва 3 режима алата `pdftotext` ([`scripts/export_pdf.py`](scripts/export_pdf.py)):**
>   Свих 40 претраживих PDF фајлова поново је генерисано са уклапањем целих речи и
>   везаних цртица унутар маргина (**312/312 тачног поретка** у `default`, `-raw` и
>   `-layout` режимима, **0 речи ван странице**), уз нови просторни (`spatial`) мод
>   када постоје ALTO/hOCR координате.
> - **Строги верификатор без спољних пакета + 44 теста у CI-ју ([`scripts/verify_corpus.py`](scripts/verify_corpus.py), `tests/`):**
>   Ради на чистом Python-у 3 без иједне додатне библиотеке и открива скраћивање
>   TXT фајлова, обрнут редослед речи, лажиране статистике, замену белешки и
>   неслагање CSV табеле.

| Изворни архив | Пун пакет са претраживим PDF-овима (PDF + TXT + JSON + каталог) | Лагани пакет без PDF-ова (TXT + JSON + статистика) | Обухват |
|---|---|---|---|
| **Национална библиотека Црне Горе (`dlib.me`)** | [`dlib-me-19-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/dlib-me-19-issues-full-searchable-pdfs.zip) | [`dlib-me-19-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/dlib-me-19-issues-txt-json-stats.zip) | 19 бројева · 98 стр. · 203.969 речи (`Cyrl`) |
| **Универзитетска библиотека „Светозар Марковић“ (`pretraziva.rs`)** | [`pretraziva-rs-21-issues-full-searchable-pdfs.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/pretraziva-rs-21-issues-full-searchable-pdfs.zip) | [`pretraziva-rs-21-issues-txt-json-stats.zip`](https://github.com/ildunari/balkan-press-ocr/releases/download/v1.1.0/pretraziva-rs-21-issues-txt-json-stats.zip) | 21 број · 214 стр. · 417.231 реч (`18 Cyrl`, `3 Latn`; 58 Neon / 156 Helium стр.) |

---

## Главни налази и проверљиве бројке

Директно поређење без скраћивања текста ([`scripts/metrics.py`](scripts/metrics.py))
између постојећег `pdftotext` слоја и нашег Vision OCR транскрипта на свих **19
бројева са портала `dlib.me` (98 страница)**:

- **25,57% непоклопљених речи** без обзира на редослед (**74,43%** поклапања;
  **71,48%** пуног секвенцијалног неслагања карактера и **94,79%** неслагања речи
  услед хоризонталног спајања 4–5 новинских стубаца). *Ово је поређење два OCR
  система, не мера тачности према ручно прекуцаном узорку.*
- **98,43% мање хеуристичких грешака мешовитог писма и цифара** (`0,467%` на
  `0,007%` код `dlib.me`; `0,010%` код `pretraziva.rs`), уз одвајање изворних
  предреформских руских речи (163 токена) од правог OCR шума.
- **Обновљен потпуно празан PDF:** *Глас Црногорца* (28. IV 1875. по старом
  календару, 4 стр., 0 бајтова уграђеног текста, сада **7.120 речи**).
- **Отворена анализа API трошкова ([`docs/sr/COST_ANALYSIS.md`](docs/sr/COST_ANALYSIS.md)):**
  Наш интерактивни агентски проток на 328 страница (укључујући 16 страница слепог
  теста) одговара **98,86 USD** по званичном Google Gemini ценовнику (~0,30 USD по
  страници; 140,00 USD са мешовитом координаторском сесијом). Директна Batch API
  скрипта за Gemini Helium процењује се на **0,027–0,050 USD по страници**. На
  обиму од **392.323** новинске странице (податак УБСМ из 2014), планске процене за
  хибридну тријажу износе око **2.700 USD** (при 10% ескалираних страница) до
  **6.000 USD** (при 27%, колико је било слабијих страница на `dlib.me`).

![Поређење постојећег OCR-а на 19 бројева са dlib.me](assets/dlib-ocr-audit.png)

![Примери опоравка наслова, презимена, топонима и стубаца](assets/before-after-examples.png)

---

## Документација на српском и структура репозиторијума

- [Методологија, границе провере и историја измена (`docs/sr/METHODOLOGY.md`)](docs/sr/METHODOLOGY.md)
- [Водич за библиотеке, `Bnl Viewer` и ALTO XML (`docs/sr/CONTRIBUTING_BACK.md`)](docs/sr/CONTRIBUTING_BACK.md)
- [Извештај о поређењу постојећег OCR-а (`docs/sr/OCR_AUDIT_REPORT.md`)](docs/sr/OCR_AUDIT_REPORT.md)
- [Анализа API трошкова на библиотечкој скали (`docs/sr/COST_ANALYSIS.md`)](docs/sr/COST_ANALYSIS.md)
- [Шема података v1.1 и формати фајлова (`docs/sr/DATA_SCHEMA.md`)](docs/sr/DATA_SCHEMA.md)

```text
balkan-press-ocr/
├── README.md                      # Преглед на енглеском
├── README.sr.md                   # Преглед на српском (ова страница)
├── LICENSE                        # CC0 1.0 (ауторски текстови/подаци) + MIT (скрипте/документација)
├── requirements.txt               # Опциони пакети за PDF/rapidfuzz/pytest (основна провера је stdlib-only)
├── .github/workflows/ci.yml       # CI: чиста Python 3 провера + 44 теста
├── assets/                        # Графикони високе резолуције (v1.1.0)
├── docs/                          # Документација на енглеском (+ docs/sr/ на српском)
├── stats/
│   ├── catalog.json               # Главни v1.1 каталог свих 40 бројева
│   ├── catalog.csv                # Табеларни каталог за архивисте
│   └── notable_fixes.json         # Свих 1.393 забележених исправки и напомена
├── corpus/
│   ├── dlib-me/                   # 19 црногорских бројева (98 стр.)
│   └── pretraziva-rs/             # 21 српски број (214 стр.)
├── scripts/
│   ├── geometry.py                # Непроменљиви модел геометрије (ALTO 1.4–4.4, Poppler, hOCR)
│   ├── alto_rewrite.py            # Бајт-прецизни ALTO XML алат + SHA-256 провера структуре
│   ├── align_alto.py              # Компатибилни омотач за alto_rewrite.py
│   ├── export_pdf.py              # Верификовани `flow`, `spatial` и `auto` PDF градитељ
│   ├── verify_corpus.py           # Строги stdlib верификатор (JSON, TXT, CSV, статистике, PDF)
│   ├── metrics.py                 # Пуни Левенштајн, хеуристички шум и добитак претраге имена
│   ├── triage_pages.py            # Детерминистичка тријажа страница (`--budget-pages`)
│   ├── qa_eval.py                 # Слепо стратификовано узорковање и bootstrap CER/WER оцена
│   ├── run_batch_ocr.py           # Офлајн тестирана Gemini Batch API скрипта са SQLite-ом
│   └── estimate_cost.py           # Провера стварних и пројектованих API трошкова
└── tests/                         # 44 регресиона и анти-тампер теста (pytest)
```

### Брзо локално покретање

```bash
# Без иједне додатне библиотеке (чист Python 3):
python3 scripts/verify_corpus.py
python3 scripts/estimate_cost.py --pages 392323 --escalation-pct 27

# Сви тестови (након `pip install -r requirements.txt` и `poppler-utils`):
pytest -v tests/
```
