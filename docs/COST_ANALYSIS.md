# API Cost Analysis & Library-Scale Economics

A candid question any digital library faces when evaluating multimodal Vision LLMs
for historical newspapers is **cost**: what works smoothly on 40 issues can easily
become prohibitive across 1.5 million pages unless the architecture is engineered
for scale.

This document separates **(1) what our interactive prototype run actually consumed in
exact measured tokens** from **(2) what a library production pipeline would cost**
using direct stateless Batch API calls and hybrid classical+Vision triage.

All figures can be reproduced and parameterized with [`scripts/estimate_cost.py`](../scripts/estimate_cost.py).

---

## 1. Official API Rate Cards (Google Gemini, Global Endpoint, Dec 2026)

| Model | Fresh Input (/ 1M) | Cache Read (/ 1M) | Output incl. Thinking (/ 1M) | Batch API Discount |
|---|---:|---:|---:|---:|
| **Gemini 4 Neon** | $3.00 | $0.15 | $15.00 | 50% ($1.50 / $7.50) |
| **Gemini Helium** | $1.50 | $0.075 | $7.50 | 50% ($0.75 / $3.75) |

*(Sources: [Google AI Studio Pricing](https://ai.google.dev/gemini-api/docs/pricing) and
[Batch API Documentation](https://ai.google.dev/gemini-api/docs/batch-api). Regional
Vertex AI endpoints carry roughly a 10% markup.)*

---

## 2. Exact API-Equivalent Cost of Our 40-Issue Corpus (Measured Transcripts)

Our 40-issue corpus (**312 production pages** + **16 blind-benchmark pages** = **328
processed pages**) was executed through a free student **Google Antigravity**
subscription (`$0` direct API spend). To understand true underlying API economics,
we extracted exact token receipts (`input_tokens`, `cache_read_tokens`,
`output_tokens`) across all **73 interactive OCR worker transcripts**:

| Observed Workload | Sessions | Turns | Fresh Input | Cache Reads | Output (incl. Thinking) | API-Equivalent Total |
|---|---:|---:|---:|---:|---:|---:|
| **Gemini 4 Neon workers** | 28 | 394 | 4,727,019 | 33,440,772 | 2,361,373 | **$54.62** |
| **Gemini Helium workers** | 45 | 738 | 12,372,760 | 63,328,180 | 2,790,797 | **$44.24** |
| **All 73 OCR Workers (328 pp)** | **73** | **1,132** | **17,099,779** | **96,768,952** | **5,152,170** | **$98.86** (~$0.30/page) |
| *Coordinator orchestration (mixed)* | *1* | *474* | *5,138,371* | *119,935,941* | *515,515* | *$41.14* |
| **Combined Session Equivalent** | **74** | **1,606** | **22,238,150** | **216,704,903** | **5,667,685** | **$140.00** |

### Key Observations from the Measured Receipts

- **Helium vs. Neon on identical pages (16-page paired benchmark):**
  - Gemini 4 Neon: **$0.402 / page** (`~117 s/page`)
  - Gemini Helium: **$0.226 / page** (`~67 s/page` — **1.75× faster** and **44% cheaper**)
- **Retry overhead is real:** Nine Neon chunks failed mid-run due to provider stop
  errors ($9.52 spent); Helium recovered all 36 pages cleanly for $6.36.
- **Why interactive agentic loops are expensive:** Each interactive coding-agent
  worker took ~15 turns (inspecting overview, slicing crops, zooming worn glyphs,
  writing JSON, verifying), replaying **96.8M cached tokens** of system prompts and
  prior crops. Multi-turn interactive agents also **cannot** use the 50% Batch API
  discount.
- **Coordinator cost does not scale linearly:** The $41.14 coordinator session also
  covered archival research, site engineering, charting, and repo packaging — not
  pure OCR.

---

## 3. Production Library Projections (Stateless Batch & Hybrid Triage)

In a dedicated library production pipeline, page/column cropping happens
deterministically in Python (`PIL` / OpenCV / existing ALTO block polygons), and
each page (or column strip) is sent as a **single stateless Batch API request** with
no 35k-token agent prompt and no multi-turn replay.

*Important caveat: The stateless Batch and Hybrid rows below are **planning
estimates** assuming ~6,000 input tokens (5 high-res image crops + concise prompt)
and 6,000–12,000 output tokens (including thinking) per dense broadsheet page,
pending a real 100-page stateless API pilot. They exclude human QA labor, storage,
and system integration.*

| Architecture | Est. Cost / Page | 10,000 Pages | 1,500,000 Pages* | Notes |
|---|---:|---:|---:|---|
| Observed agentic Neon workers | $0.4019 | $4,019 | $602,834 | Interactive multi-turn benchmark |
| Observed agentic Helium workers | $0.2261 | $2,261 | $339,075 | Interactive multi-turn benchmark |
| Observed blended production (incl. retries) | $0.3053 | $3,053 | $457,888 | 98 Neon pp + 214 Helium pp |
| **Stateless Neon Batch (6k in / 12k out)** | **$0.0990** | **$990** | **$148,500** | 50% Batch API discount |
| **Stateless Helium Batch (6k in / 12k out)** | **$0.0495** | **$495** | **$74,250** | Conservative high-thinking budget |
| **Stateless Helium Batch (6k in / 6k out)** | **$0.0270** | **$270** | **$40,500** | Moderate-density pages |
| **Hybrid Triage (10% Helium + 1% Neon)** | **$0.0069** | **$69** | **$10,410** | Classical OCR + Vision only on flagged pages |

*\*Note: `pretraziva.rs`'s 1.5M-page collection spans the 16th century to today
(including modern books and clean print), not solely degraded 19th-century
broadsheets. Actual escalation percentages depend heavily on material mix.*

---

## 4. Recommended Library Strategy

For institutions operating at six- or seven-figure page counts, running a frontier
Vision LLM unconditionally on every page is **unnecessary**. The highest-ROI
architecture is **deterministic triage + selective Vision escalation**:

1. **Keep fast local OCR** (existing CCS docWorks / ABBYY / Tesseract + ALTO XML) as
   the default first pass (`~$0.001/page` compute).
2. **Run deterministic quality triggers** on every page/block:
   - Missing/empty text blocks where ink density indicates printed text
   - Elevated mixed-script / alphanumeric garble ratio
   - Out-of-dictionary word spike or broken column reading-order heuristics
3. **Escalate only flagged pages/regions (~10–20%)** to **Gemini Helium Batch API**
   using existing block geometry, reserving **Gemini 4 Neon** (or human review) for
   only the hardest ~1% of degraded scans or inter-model disagreements.
4. **Pilot first:** Measure actual `usageMetadata` (including thinking tokens) on a
   stratified **100-page pilot** before committing budget.
