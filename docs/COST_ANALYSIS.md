# API Cost Analysis & Library-Scale Economics

🌐 **Language / Језик:** **English** | [Српски (ћирилица)](sr/COST_ANALYSIS.md) | [Back to README](../README.md)

A candid question any digital library faces when evaluating multimodal Vision LLMs
for historical newspapers is **cost**: what works smoothly on 40 issues can easily
become prohibitive across hundreds of thousands of pages unless the architecture is
engineered for selective escalation.

This document separates **(1) what our interactive prototype run actually consumed in
exact measured tokens** from **(2) transparent planning estimates** for direct
stateless Batch API calls and hybrid classical+Vision triage.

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
processed pages**; on `pretraziva.rs` specifically: **58 Neon pages + 156 Helium
pages**) was executed through a free student **Google Antigravity** subscription
(`$0` direct API spend). To understand true underlying API economics, we extracted
exact token receipts across all **73 interactive OCR worker transcripts**:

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
- **Why interactive agentic loops are expensive:** Each interactive worker took ~15
  turns, replaying **96.8M cached tokens** of system prompts and prior crops, and
  interactive multi-turn loops **cannot** use the 50% Batch API discount.
- **Output tokens dominate stateless cost (~91%):** Requesting **verbatim text only**
  (and deriving normalized search text deterministically in code, as implemented in
  [`scripts/run_batch_ocr.py`](../scripts/run_batch_ocr.py)) cuts output volume
  substantially compared to emitting dual layers from the LLM.

---

## 3. Production Library Projections (Stateless Batch & Hybrid Triage)

In a dedicated library production pipeline, page/column cropping happens
deterministically in Python (`PIL` / OpenCV / existing ALTO block polygons), and
each page or column strip is sent as a **single stateless Batch API request**.

*Important caveat: The stateless Batch and Hybrid rows below are **planning
estimates** assuming ~6,000 input tokens and 6,000–12,000 output tokens (including
thinking) per dense broadsheet page, pending a real 50–100 page stateless API pilot
(and verifying Batch `usageMetadata` receipts on a 2-page test first). They exclude
human QA labor, storage, and system integration.*

| Architecture | Est. Cost / Page | 10,000 Pages | UBSM 2014 Newspapers (392,323 pp)* | Notes |
|---|---:|---:|---:|---|
| Observed agentic Neon workers | $0.4019 | $4,019 | $157,675 | Interactive multi-turn benchmark |
| Observed agentic Helium workers | $0.2261 | $2,261 | $88,704 | Interactive multi-turn benchmark |
| **Stateless Neon Batch (6k in / 12k out)** | **$0.0990** | **$990** | **$38,840** | 50% Batch API discount |
| **Stateless Helium Batch (6k in / 12k out)** | **$0.0495** | **$495** | **$19,420** | Conservative high-thinking budget |
| **Stateless Helium Batch (6k in / 6k out)** | **$0.0270** | **$270** | **$10,593** | Verbatim-only / moderate density |
| **Hybrid Triage — 27% Helium + 1% Neon** | **$0.0154** | **$154** | **$6,024** | Matches `dlib.me`'s empirical bad-page share (27%) |
| **Hybrid Triage — 10% Helium + 1% Neon** | **$0.0069** | **$69** | **$2,723** | Cleaner print / lower-damage collection |

*\*UBSM's 2014 IFLA presentation reported **392,323** digitized historical newspaper
pages; the broader `pretraziva.rs` portal today spans ~1.5M+ pages including modern
books and cleaner print. Actual escalation percentages must be calibrated per title
and decade using [`scripts/triage_pages.py`](../scripts/triage_pages.py).*

---

## 4. Recommended Library Strategy

1. **Keep existing classical OCR & ALTO geometry** (`~$0.001/page` local compute)
   as the baseline layer.
2. **Score every page/block with [`scripts/triage_pages.py`](../scripts/triage_pages.py):**
   On 94 `dlib.me` baseline pages, simple baseline-only unknown-word share (>40%
   OOV) flagged 88% of low-overlap (<75%) pages at 92% precision (AUC 0.95; char
   trigram entropy AUC 0.96). Always calibrate thresholds per title/decade and audit
   a 2% random sample of accepted pages.
3. **Run a bounded 50–100 page stateless Batch pilot (`scripts/run_batch_ocr.py`):**
   Uses SQLite SHA-256 request keys, pre-submit intent logging (guarding against
   non-idempotent Batch job creation), `--max-usd` budget caps, and exact
   `usageMetadata` logging.
4. **Patch existing ALTO XML in-place (`scripts/alto_rewrite.py`):** Upgrade only
   `<String>` text while preserving IDs, coordinates, `<HYP>`, and article structure.
