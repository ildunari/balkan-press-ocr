#!/usr/bin/env python3
"""Reproducible API cost model for historical newspaper Vision OCR.

Includes:
1. Exact API-equivalent receipts from our observed 73 interactive agentic worker runs
   (328 pages: 312 production corpus pages + 16 benchmark pages) using published
   Google Gemini API rates (Global endpoint, Dec 2026).
2. Transparent planning projections for stateless direct Batch API workflows and
   hybrid classical-OCR + Vision-triage pipelines at library scale (10k & 1.5M pages).
"""
from __future__ import annotations

import argparse
import json

# Official Google AI Studio / Vertex AI Global Endpoint rates ($ per 1M tokens, Dec 2026)
RATE_CARDS = {
    "gemini-4-neon": {
        "input_per_1m": 3.00,
        "cache_read_per_1m": 0.15,
        "output_per_1m": 15.00,  # includes thinking tokens
        "batch_discount": 0.50,
    },
    "gemini-helium": {
        "input_per_1m": 1.50,
        "cache_read_per_1m": 0.075,
        "output_per_1m": 7.50,  # includes thinking tokens
        "batch_discount": 0.50,
    },
}

# Measured token totals across all 73 OCR worker transcripts (Dec 18–21, 2026)
OBSERVED_WORKLOAD = {
    "neon_workers": {"sessions": 28, "steps": 394, "input": 4_727_019, "cache_read": 33_440_772, "output": 2_361_373},
    "helium_workers": {"sessions": 45, "steps": 738, "input": 12_372_760, "cache_read": 63_328_180, "output": 2_790_797},
    "coordinator": {"sessions": 1, "steps": 474, "input": 5_138_371, "cache_read": 119_935_941, "output": 515_515},
    "pages_total_incl_benchmark": 328,
    "pages_production_corpus": 312,
    "neon_production_pages": 98,
    "helium_production_pages": 214,
}


def compute_cost(model: str, inp: int, cache: int, out: int, batch: bool = False) -> float:
    r = RATE_CARDS[model]
    raw = (inp * r["input_per_1m"] + cache * r["cache_read_per_1m"] + out * r["output_per_1m"]) / 1e6
    return raw * (r["batch_discount"] if batch else 1.0)


def stateless_page_cost(
    model: str,
    input_tokens_per_page: int = 6_000,
    output_tokens_per_page: int = 12_000,
    batch: bool = True,
) -> float:
    """Planning estimate for a 1-call/page stateless script (5 high-res crops + prompt + output/thinking)."""
    return compute_cost(model, input_tokens_per_page, 0, output_tokens_per_page, batch=batch)


def hybrid_page_cost(
    local_ocr_per_page: float = 0.001,
    helium_escalation_rate: float = 0.10,
    neon_escalation_rate: float = 0.01,
    input_tokens_per_page: int = 6_000,
    output_tokens_per_page: int = 12_000,
) -> float:
    """Hybrid library pipeline: classical OCR + deterministic triage -> Helium Batch -> Neon review."""
    h_cost = stateless_page_cost("gemini-helium", input_tokens_per_page, output_tokens_per_page, batch=True)
    n_cost = stateless_page_cost("gemini-4-neon", input_tokens_per_page, output_tokens_per_page, batch=True)
    return local_ocr_per_page + helium_escalation_rate * h_cost + neon_escalation_rate * n_cost


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute observed and projected Vision OCR API costs.")
    ap.add_argument("--pages", type=int, default=10_000, help="Target page count for library projection")
    ap.add_argument("--escalation-pct", type=float, default=10.0, help="Percent of pages routed to Helium Batch in hybrid mode")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    nw = OBSERVED_WORKLOAD["neon_workers"]
    hw = OBSERVED_WORKLOAD["helium_workers"]
    co = OBSERVED_WORKLOAD["coordinator"]

    neon_obs = compute_cost("gemini-4-neon", nw["input"], nw["cache_read"], nw["output"], batch=False)
    helium_obs = compute_cost("gemini-helium", hw["input"], hw["cache_read"], hw["output"], batch=False)
    coord_obs = compute_cost("gemini-4-neon", co["input"], co["cache_read"], co["output"], batch=False)

    h_batch_low = stateless_page_cost("gemini-helium", 6_000, 6_000, batch=True)
    h_batch_mid = stateless_page_cost("gemini-helium", 6_000, 12_000, batch=True)
    n_batch_mid = stateless_page_cost("gemini-4-neon", 6_000, 12_000, batch=True)
    hyb = hybrid_page_cost(helium_escalation_rate=args.escalation_pct / 100.0)

    report = {
        "observed_agentic_run_usd": {
            "neon_workers_28_runs": round(neon_obs, 2),
            "helium_workers_45_runs": round(helium_obs, 2),
            "all_ocr_workers_328_pages": round(neon_obs + helium_obs, 2),
            "blended_per_page_agentic": round((neon_obs + helium_obs) / 328, 4),
            "coordinator_session_non_production_mixed": round(coord_obs, 2),
            "combined_with_coordinator": round(neon_obs + helium_obs + coord_obs, 2),
        },
        "stateless_planning_estimates_per_page_usd": {
            "helium_batch_low_6k_in_6k_out": round(h_batch_low, 5),
            "helium_batch_mid_6k_in_12k_out": round(h_batch_mid, 5),
            "neon_batch_mid_6k_in_12k_out": round(n_batch_mid, 5),
            f"hybrid_triage_{args.escalation_pct:g}pct_helium_1pct_neon": round(hyb, 5),
        },
        f"projection_for_{args.pages}_pages_usd": {
            "helium_batch_low": round(h_batch_low * args.pages, 2),
            "helium_batch_mid": round(h_batch_mid * args.pages, 2),
            "neon_batch_mid": round(n_batch_mid * args.pages, 2),
            "hybrid_triage": round(hyb * args.pages, 2),
        },
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
