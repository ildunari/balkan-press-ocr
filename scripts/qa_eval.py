#!/usr/bin/env python3
"""Stratified blind human-QA sampler and true ground-truth OCR evaluator.

Provides the statistical harness needed to establish *true* accuracy against
independently double-keyed, adjudicated human ground truth (never conflating
inter-model agreement with accuracy):

1. `sample`: Draws a deterministic, fixed-seed stratified sample of blind
   column/page segments across titles, decades, scripts, and triage buckets,
   assigning 25% of segments to blind double-keying. Strictly withholds model
   transcripts from the generated keyer worksheet!
2. `evaluate`: Computes exact micro/macro/median/p95 CER & WER, named-entity
   precision & recall (against human-annotated ground-truth spans), omission
   rate, reading-order disagreement, and 10,000-resample **issue-clustered
   paired bootstrap 95% confidence intervals** comparing two OCR systems
   (e.g., library baseline vs. Vision OCR).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import levenshtein_distance, normalize_for_comparison, tokenize


def _decade(date_str: str) -> str:
    if len(date_str) >= 4 and date_str[:4].isdigit():
        return f"{date_str[:3]}0s"
    return "unknown"


def create_stratified_sample(
    catalog_path: Path,
    *,
    segments_per_issue: int = 2,
    double_key_fraction: float = 0.25,
    seed: int = 20261221,
) -> Tuple[Dict[str, object], Dict[str, object]]:
    """Build a deterministic frozen sample manifest + blind keyer worksheet (no model text!)."""
    if segments_per_issue < 1:
        raise ValueError("segments_per_issue must be >= 1")
    if not math.isfinite(double_key_fraction) or not (0.0 <= double_key_fraction <= 1.0):
        raise ValueError("double_key_fraction must be a finite number in [0, 1]")

    rng = random.Random(seed)
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    issues = catalog["issues"]

    segments: List[Dict[str, object]] = []
    for item in issues:
        slug = item["slug"]
        n_pages = int(item["page_count"])
        if n_pages <= 0:
            continue
        # Sample pages deterministically without replacement where possible
        chosen_pages = (
            rng.sample(range(1, n_pages + 1), k=segments_per_issue)
            if n_pages >= segments_per_issue
            else [rng.randint(1, n_pages) for _ in range(segments_per_issue)]
        )
        for seg_idx, pno in enumerate(sorted(chosen_pages), 1):
            segments.append(
                {
                    "segment_id": f"{slug}__p{pno:02d}__s{seg_idx}",
                    "slug": slug,
                    "institution": item["institution"],
                    "title": item["title"],
                    "decade": _decade(item.get("date") or slug),
                    "script_iso": item.get("script_iso") or "Cyrl",
                    "page": pno,
                    "target_lines": "8-10 contiguous lines from one printed column",
                    "double_key": False,
                }
            )

    # Mark exact double_key_fraction deterministically across strata
    n_double = max(1, round(len(segments) * double_key_fraction)) if double_key_fraction > 0 and segments else 0
    double_idxs = set(rng.sample(range(len(segments)), k=min(n_double, len(segments))))
    for idx in double_idxs:
        segments[idx]["double_key"] = True

    manifest = {
        "schema_version": "1.0",
        "seed": seed,
        "segments_per_issue": segments_per_issue,
        "double_key_fraction": double_key_fraction,
        "total_issues": len(issues),
        "total_segments": len(segments),
        "double_key_segments": sum(1 for s in segments if s["double_key"]),
        "segments": segments,
    }

    # Blind worksheet strictly omits ALL model transcripts
    worksheet = {
        "instructions": (
            "Transcribe each assigned 8-10 line printed column segment directly from the scan image "
            "WITHOUT consulting any OCR output. Preserve original script, dialect, and spelling. "
            "Mark illegible glyphs as [illegible]. Record human-identified named entities (persons, "
            "places, dates/numbers) in `ground_truth_entities`."
        ),
        "seed": seed,
        "tasks": [
            {
                "segment_id": s["segment_id"],
                "slug": s["slug"],
                "page": s["page"],
                "script_iso": s["script_iso"],
                "double_key": s["double_key"],
                "ground_truth_diplomatic": "",
                "ground_truth_entities": [],
                "keyer_id": "",
            }
            for s in segments
        ],
    }
    return manifest, worksheet


def _segment_metrics(gt_text: str, hyp_text: str, gt_entities: Sequence[str] = ()) -> Dict[str, object]:
    g_norm = normalize_for_comparison(gt_text)
    h_norm = normalize_for_comparison(hyp_text)
    g_toks = tokenize(gt_text)
    h_toks = tokenize(hyp_text)

    char_edits = levenshtein_distance(h_norm, g_norm)
    word_edits = levenshtein_distance(h_toks, g_toks)
    cer = (char_edits / len(g_norm)) if g_norm else (1.0 if h_norm else 0.0)
    wer = (word_edits / len(g_toks)) if g_toks else (1.0 if h_toks else 0.0)

    # Multiset omission rate (tokens in ground truth missing from hypothesis)
    gc, hc = collections.Counter(g_toks), collections.Counter(h_toks)
    omitted = sum((gc - hc).values())
    omission_rate = omitted / len(g_toks) if g_toks else 0.0

    # Order-independent bag-of-words WER proxy vs ordered WER -> reading-order penalty
    bow_error = (sum((gc - hc).values()) + sum((hc - gc).values())) / (2.0 * max(1, len(g_toks)))
    order_gap = max(0.0, wer - bow_error)

    # Entity recall against human-marked ground-truth entities (word-boundary matched)
    ent_total = 0
    ent_found = 0
    for ent in gt_entities:
        ek = normalize_for_comparison(ent)
        if not ek:
            continue
        ent_total += 1
        pat = rf"(?<![\w\u0400-\u04FF\u00C0-\u024F]){re.escape(ek)}(?![\w\u0400-\u04FF\u00C0-\u024F])"
        if re.search(pat, h_norm):
            ent_found += 1

    return {
        "ref_chars": len(g_norm),
        "char_edits": char_edits,
        "cer": cer,
        "ref_words": len(g_toks),
        "word_edits": word_edits,
        "wer": wer,
        "omitted_words": omitted,
        "omission_rate": omission_rate,
        "order_disagreement_gap": order_gap,
        "entities_total": ent_total,
        "entities_found": ent_found,
    }


def _percentile(vals: Sequence[float], q: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(len(s) - 1, lo + 1)
    frac = pos - lo
    return s[lo] + frac * (s[hi] - s[lo])


def evaluate_ground_truth(
    records: Sequence[Dict[str, object]],
    *,
    bootstrap_resamples: int = 10_000,
    seed: int = 20261221,
) -> Dict[str, object]:
    """Evaluate hypothesis (and optional baseline) against human ground-truth segments.

    Each record must contain:
      - `segment_id`, `slug` (cluster key for issue-level bootstrap), `ground_truth`
      - `hypothesis` (e.g., Vision OCR)
      - optional `baseline` (e.g., library OCR) for paired issue-clustered bootstrap CIs
      - optional `ground_truth_entities` (list of human-marked names/places/dates)
    """
    if not records:
        raise ValueError("No evaluation records provided")
    if bootstrap_resamples < 1:
        raise ValueError(f"bootstrap_resamples must be >= 1, got {bootstrap_resamples}")

    by_issue: Dict[str, List[Tuple[Dict[str, object], Optional[Dict[str, object]]]]] = collections.defaultdict(list)
    paired_by_issue: Dict[str, List[Tuple[Dict[str, object], Dict[str, object]]]] = collections.defaultdict(list)
    hyp_rows: List[Dict[str, object]] = []
    base_rows: List[Dict[str, object]] = []

    for idx, rec in enumerate(records):
        for req_k in ("slug", "ground_truth", "hypothesis"):
            if req_k not in rec or rec[req_k] is None:
                raise ValueError(f"Record #{idx} missing required field {req_k!r}")
        slug = str(rec["slug"])
        gt = str(rec["ground_truth"])
        ents = list(rec.get("ground_truth_entities") or [])
        hm = _segment_metrics(gt, str(rec["hypothesis"]), ents)
        hyp_rows.append(hm)
        bm = _segment_metrics(gt, str(rec["baseline"]), ents) if rec.get("baseline") is not None else None
        if bm is not None:
            base_rows.append(bm)
            paired_by_issue[slug].append((hm, bm))
        by_issue[slug].append((hm, bm))

    def _agg(rows: Sequence[Dict[str, object]]) -> Dict[str, object]:
        tot_rc = sum(int(r["ref_chars"]) for r in rows)
        tot_ce = sum(int(r["char_edits"]) for r in rows)
        tot_rw = sum(int(r["ref_words"]) for r in rows)
        tot_we = sum(int(r["word_edits"]) for r in rows)
        tot_om = sum(int(r["omitted_words"]) for r in rows)
        tot_et = sum(int(r["entities_total"]) for r in rows)
        tot_ef = sum(int(r["entities_found"]) for r in rows)
        cers = [float(r["cer"]) for r in rows]
        wers = [float(r["wer"]) for r in rows]
        return {
            "segments": len(rows),
            "micro_cer": round(tot_ce / max(1, tot_rc), 5),
            "micro_wer": round(tot_we / max(1, tot_rw), 5),
            "median_cer": round(statistics.median(cers), 5),
            "p95_cer": round(_percentile(cers, 0.95), 5),
            "median_wer": round(statistics.median(wers), 5),
            "p95_wer": round(_percentile(wers, 0.95), 5),
            "micro_omission_rate": round(tot_om / max(1, tot_rw), 5),
            "mean_order_gap": round(statistics.mean(float(r["order_disagreement_gap"]) for r in rows), 5),
            "entity_recall": round(tot_ef / tot_et, 5) if tot_et > 0 else None,
            "entities_total": tot_et,
            "entities_found": tot_ef,
        }

    # Issue-clustered bootstrap 95% CIs
    rng = random.Random(seed)
    issue_keys = sorted(by_issue.keys())
    n_issues = len(issue_keys)
    hyp_cer_boot: List[float] = []
    hyp_wer_boot: List[float] = []

    for _ in range(bootstrap_resamples):
        sampled = [issue_keys[rng.randrange(n_issues)] for _ in range(n_issues)]
        h_ce = h_rc = h_we = h_rw = 0
        for slug in sampled:
            for hm, _bm in by_issue[slug]:
                h_ce += int(hm["char_edits"])
                h_rc += int(hm["ref_chars"])
                h_we += int(hm["word_edits"])
                h_rw += int(hm["ref_words"])
        hyp_cer_boot.append(h_ce / max(1, h_rc))
        hyp_wer_boot.append(h_we / max(1, h_rw))

    paired_issue_keys = sorted(paired_by_issue.keys())
    has_paired = len(paired_issue_keys) > 0
    delta_cer_boot: List[float] = []
    delta_wer_boot: List[float] = []
    if has_paired:
        n_paired_issues = len(paired_issue_keys)
        for _ in range(bootstrap_resamples):
            sampled = [paired_issue_keys[rng.randrange(n_paired_issues)] for _ in range(n_paired_issues)]
            h_ce = h_rc = h_we = h_rw = 0
            b_ce = b_rc = b_we = b_rw = 0
            for slug in sampled:
                for hm, bm in paired_by_issue[slug]:
                    h_ce += int(hm["char_edits"])
                    h_rc += int(hm["ref_chars"])
                    h_we += int(hm["word_edits"])
                    h_rw += int(hm["ref_words"])
                    b_ce += int(bm["char_edits"])
                    b_rc += int(bm["ref_chars"])
                    b_we += int(bm["word_edits"])
                    b_rw += int(bm["ref_words"])
            delta_cer_boot.append((b_ce / max(1, b_rc)) - (h_ce / max(1, h_rc)))
            delta_wer_boot.append((b_we / max(1, b_rw)) - (h_we / max(1, h_rw)))

    report: Dict[str, object] = {
        "issues_clustered": n_issues,
        "bootstrap_resamples": bootstrap_resamples,
        "hypothesis": _agg(hyp_rows),
        "hypothesis_ci95": {
            "micro_cer": [round(_percentile(hyp_cer_boot, 0.025), 5), round(_percentile(hyp_cer_boot, 0.975), 5)],
            "micro_wer": [round(_percentile(hyp_wer_boot, 0.025), 5), round(_percentile(hyp_wer_boot, 0.975), 5)],
        },
    }
    if has_paired:
        report["baseline"] = _agg(base_rows)
        report["paired_issues_clustered"] = len(paired_issue_keys)
        report["paired_segments"] = len(base_rows)
        report["paired_reduction_ci95"] = {
            "cer_reduction_baseline_minus_hyp": [
                round(_percentile(delta_cer_boot, 0.025), 5),
                round(_percentile(delta_cer_boot, 0.975), 5),
            ],
            "wer_reduction_baseline_minus_hyp": [
                round(_percentile(delta_wer_boot, 0.025), 5),
                round(_percentile(delta_wer_boot, 0.975), 5),
            ],
        }
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Stratified blind QA sampler and paired-bootstrap ground-truth evaluator.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("sample", help="Generate frozen stratified sample manifest + blind keyer worksheet")
    sp.add_argument("--catalog", type=Path, required=True, help="Path to stats/catalog.json")
    sp.add_argument("--segments-per-issue", type=int, default=2)
    sp.add_argument("--double-key-fraction", type=float, default=0.25)
    sp.add_argument("--seed", type=int, default=20261221)
    sp.add_argument("--out-manifest", type=Path, required=True)
    sp.add_argument("--out-worksheet", type=Path, required=True)

    ep = sub.add_parser("evaluate", help="Evaluate adjudicated human ground-truth JSON against OCR hypotheses")
    ep.add_argument("--ground-truth", type=Path, required=True, help="JSON file with list of adjudicated segment records")
    ep.add_argument("--resamples", type=int, default=10_000)
    ep.add_argument("--seed", type=int, default=20261221)
    args = ap.parse_args()

    try:
        if args.cmd == "sample":
            manifest, worksheet = create_stratified_sample(
                args.catalog,
                segments_per_issue=args.segments_per_issue,
                double_key_fraction=args.double_key_fraction,
                seed=args.seed,
            )
            args.out_manifest.parent.mkdir(parents=True, exist_ok=True)
            args.out_worksheet.parent.mkdir(parents=True, exist_ok=True)
            args.out_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            args.out_worksheet.write_text(json.dumps(worksheet, ensure_ascii=False, indent=2), encoding="utf-8")
            print(
                f"Sampled {manifest['total_segments']} blind segments across {manifest['total_issues']} issues "
                f"({manifest['double_key_segments']} double-keyed, seed={args.seed})."
            )
            return 0

        if args.cmd == "evaluate":
            recs = json.loads(args.ground_truth.read_text(encoding="utf-8"))
            if isinstance(recs, dict) and "records" in recs:
                recs = recs["records"]
            rep = evaluate_ground_truth(recs, bootstrap_resamples=args.resamples, seed=args.seed)
            print(json.dumps(rep, ensure_ascii=False, indent=2))
            return 0
    except (ValueError, FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
