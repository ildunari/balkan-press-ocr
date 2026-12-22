#!/usr/bin/env python3
"""Reproducible API cost model for historical newspaper Vision OCR.

Includes:
1. Exact API-equivalent receipts from our observed 73 interactive agentic worker runs
   (328 pages: 312 production corpus pages + 16 benchmark pages) using published
   Google Gemini API rates (Global endpoint, Dec 2026).
2. Transparent planning projections for stateless direct Batch API workflows and
   hybrid classical-OCR + Vision-triage pipelines at library scale (10,000 pages,
   UBSM's 2014 published newspaper count of 392,323 pages, or custom `--pages`).
"""
from __future__ import annotations

import argparse
import json
import math
import sys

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
    "ubsm_2014_newspaper_pages": 392_323,
}


def compute_cost(model: str, inp: int, cache: int, out: int, batch: bool = False) -> float:
    if model not in RATE_CARDS:
        raise ValueError(f"Unknown model: {model!r}")
    for name, val in (("inp", inp), ("cache", cache), ("out", out)):
        if isinstance(val, bool) or not math.isfinite(val) or val < 0:
            raise ValueError(f"Token count {name} must be finite and non-negative, got {val!r}")
    r = RATE_CARDS[model]
    raw = (inp * r["input_per_1m"] + cache * r["cache_read_per_1m"] + out * r["output_per_1m"]) / 1e6
    return raw * (r["batch_discount"] if batch else 1.0)


def stateless_page_cost(
    model: str,
    input_tokens_per_page: int = 6_000,
    output_tokens_per_page: int = 12_000,
    batch: bool = True,
) -> float:
    """Planning estimate for a 1-call/page stateless script (crops + prompt + output/thinking)."""
    return compute_cost(model, input_tokens_per_page, 0, output_tokens_per_page, batch=batch)


def hybrid_page_cost(
    local_ocr_per_page: float = 0.001,
    helium_escalation_rate: float = 0.10,
    neon_escalation_rate: float = 0.01,
    input_tokens_per_page: int = 6_000,
    output_tokens_per_page: int = 12_000,
) -> float:
    """Hybrid library pipeline: classical OCR + deterministic triage -> Helium Batch -> Neon review."""
    for name, val in (
        ("local_ocr_per_page", local_ocr_per_page),
        ("helium_escalation_rate", helium_escalation_rate),
        ("neon_escalation_rate", neon_escalation_rate),
    ):
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"{name} must be finite and non-negative, got {val!r}")
    if helium_escalation_rate > 1.0 or neon_escalation_rate > 1.0:
        raise ValueError("Escalation rates must be in [0.0, 1.0]")
    h_cost = stateless_page_cost("gemini-helium", input_tokens_per_page, output_tokens_per_page, batch=True)
    n_cost = stateless_page_cost("gemini-4-neon", input_tokens_per_page, output_tokens_per_page, batch=True)
    return local_ocr_per_page + helium_escalation_rate * h_cost + neon_escalation_rate * n_cost


def build_cost_report(pages: int = 10_000, escalation_pct: float = 10.0) -> dict:
    if isinstance(pages, bool) or not isinstance(pages, int) or pages <= 0:
        raise ValueError(f"pages must be a positive integer, got {pages!r}")
    if isinstance(escalation_pct, bool) or not math.isfinite(escalation_pct) or not (0.0 <= escalation_pct <= 100.0):
        raise ValueError(f"escalation_pct must be a finite number in [0, 100], got {escalation_pct!r}")

    nw = OBSERVED_WORKLOAD["neon_workers"]
    hw = OBSERVED_WORKLOAD["helium_workers"]
    co = OBSERVED_WORKLOAD["coordinator"]

    neon_obs = compute_cost("gemini-4-neon", nw["input"], nw["cache_read"], nw["output"], batch=False)
    helium_obs = compute_cost("gemini-helium", hw["input"], hw["cache_read"], hw["output"], batch=False)
    coord_obs = compute_cost("gemini-4-neon", co["input"], co["cache_read"], co["output"], batch=False)

    h_batch_low = stateless_page_cost("gemini-helium", 6_000, 6_000, batch=True)
    h_batch_mid = stateless_page_cost("gemini-helium", 6_000, 12_000, batch=True)
    n_batch_mid = stateless_page_cost("gemini-4-neon", 6_000, 12_000, batch=True)
    hyb_custom = hybrid_page_cost(helium_escalation_rate=escalation_pct / 100.0)
    hyb_10 = hybrid_page_cost(helium_escalation_rate=0.10)
    hyb_27 = hybrid_page_cost(helium_escalation_rate=0.27)
    ubsm_pages = OBSERVED_WORKLOAD["ubsm_2014_newspaper_pages"]

    return {
        "observed_agentic_run_usd": {
            "neon_workers_28_runs": round(neon_obs, 2),
            "helium_workers_45_runs": round(helium_obs, 2),
            "all_ocr_workers_328_pages": round(neon_obs + helium_obs, 2),
            "blended_per_page_328_incl_benchmark": round((neon_obs + helium_obs) / 328, 4),
            "blended_per_page_312_production": round((neon_obs + helium_obs) / 312, 4),
            "coordinator_session_non_production_mixed": round(coord_obs, 2),
            "combined_with_coordinator": round(neon_obs + helium_obs + coord_obs, 2),
        },
        "stateless_planning_estimates_per_page_usd": {
            "helium_batch_low_6k_in_6k_out": round(h_batch_low, 5),
            "helium_batch_mid_6k_in_12k_out": round(h_batch_mid, 5),
            "neon_batch_mid_6k_in_12k_out": round(n_batch_mid, 5),
            f"hybrid_triage_{escalation_pct:g}pct_helium_1pct_neon": round(hyb_custom, 5),
        },
        "ubsm_2014_392323_pages_planning_usd": {
            "hybrid_10pct_helium_1pct_neon": round(hyb_10 * ubsm_pages, 2),
            "hybrid_27pct_helium_1pct_neon": round(hyb_27 * ubsm_pages, 2),
            "helium_batch_mid_100pct": round(h_batch_mid * ubsm_pages, 2),
        },
        f"projection_for_{pages}_pages_usd": {
            "helium_batch_low": round(h_batch_low * pages, 2),
            "helium_batch_mid": round(h_batch_mid * pages, 2),
            "neon_batch_mid": round(n_batch_mid * pages, 2),
            "hybrid_triage": round(hyb_custom * pages, 2),
        },
    }


def _format_table(report: dict, pages: int, escalation_pct: float) -> str:
    obs = report["observed_agentic_run_usd"]
    est = report["stateless_planning_estimates_per_page_usd"]
    proj = report[f"projection_for_{pages}_pages_usd"]
    ubsm = report["ubsm_2014_392323_pages_planning_usd"]
    lines = [
        "=== Observed Agentic OCR Workload (73 workers, 328 pages incl. 16p benchmark) ===",
        f"  Neon workers (28 runs):      ${obs['neon_workers_28_runs']:,.2f}",
        f"  Helium workers (45 runs):    ${obs['helium_workers_45_runs']:,.2f}",
        f"  All OCR workers combined:    ${obs['all_ocr_workers_328_pages']:,.2f} "
        f"(${obs['blended_per_page_328_incl_benchmark']:.4f}/p incl. benchmark; "
        f"${obs['blended_per_page_312_production']:.4f}/p over 312 production pp)",
        f"  Coordinator (mixed non-OCR): ${obs['coordinator_session_non_production_mixed']:,.2f}",
        "",
        f"=== Stateless Batch Planning Estimates ({pages:,} pages, {escalation_pct:g}% Helium triage) ===",
        f"  Helium Batch (6k in / 6k out):   ${est['helium_batch_low_6k_in_6k_out']:.5f}/p  ->  ${proj['helium_batch_low']:,.2f}",
        f"  Helium Batch (6k in / 12k out):  ${est['helium_batch_mid_6k_in_12k_out']:.5f}/p  ->  ${proj['helium_batch_mid']:,.2f}",
        f"  Neon Batch (6k in / 12k out):    ${est['neon_batch_mid_6k_in_12k_out']:.5f}/p  ->  ${proj['neon_batch_mid']:,.2f}",
        f"  Hybrid triage ({escalation_pct:g}% H + 1% N): ${est[f'hybrid_triage_{escalation_pct:g}pct_helium_1pct_neon']:.5f}/p  ->  ${proj['hybrid_triage']:,.2f}",
        "",
        "=== UBSM 2014 Published Newspaper Count (392,323 pages, planning scenarios) ===",
        f"  Hybrid 10% escalation:           ${ubsm['hybrid_10pct_helium_1pct_neon']:,.2f}",
        f"  Hybrid 27% escalation (dlib.me): ${ubsm['hybrid_27pct_helium_1pct_neon']:,.2f}",
        f"  100% Helium Batch (mid):         ${ubsm['helium_batch_mid_100pct']:,.2f}",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute observed and projected Vision OCR API costs.")
    ap.add_argument("--pages", type=int, default=10_000, help="Positive target page count for library projection")
    ap.add_argument("--escalation-pct", type=float, default=10.0, help="Percent (0-100) routed to Helium Batch in hybrid mode")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    try:
        report = build_cost_report(pages=args.pages, escalation_pct=args.escalation_pct)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_table(report, args.pages, args.escalation_pct))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
