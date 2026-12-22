#!/usr/bin/env python3
"""Deterministic page & region triage router for hybrid classical+Vision OCR pipelines.

Combines empirically validated baseline-only text signals (tested on 94 dlib.me pages):
- Unknown-word (OOV) share against a domain lexicon (AUC 0.95)
- Character trigram cross-entropy (AUC 0.96)
- Stray single-letter token share (AUC 0.88)
- Odd punctuation/symbol density (AUC 0.82)
- Mixed-script / alphanumeric homoglyph share (AUC 0.76)

with optional ALTO geometry signals when XML files are supplied:
- Low legacy OCR word confidence (`WC < 0.60`) share
- Cross-column reading-order jumps inside blocks
- Empty or severely sparse text blocks

Outputs per-page JSONL decisions with score (0–100), route (`keep_classical`,
`retry_local`, `helium_batch`, `helium_plus_review`), reason codes, raw signals,
estimated Batch API cost, optional `--budget-pages N` prioritization, and a
deterministic 2% quality-audit sample of accepted low-risk pages.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from estimate_cost import stateless_page_cost
from geometry import PageGeometry, load_alto_geometry
from metrics import classify_token_warnings, tokenize

VOWELS = set("аеиоурaeiour")
VALID_SINGLE_LETTERS = set("иуоаксвзјаuoks")
ODD_SYMBOL_RE = re.compile(r'[^\w\s.,;:!?„“”"\'()»«—–\-/]')


def build_lexicon_and_trigrams(texts: Iterable[str]) -> Tuple[set, collections.Counter, int]:
    """Build lowercase word lexicon + character trigram counts from clean reference texts."""
    lex: set = set()
    tri: collections.Counter = collections.Counter()
    for txt in texts:
        for w in tokenize(txt):
            lex.add(w)
            padded = f"^^{w}$"
            for i in range(len(w) + 1):
                tri[padded[i : i + 3]] += 1
    return lex, tri, sum(tri.values())


def load_corpus_lexicon(corpus_root: Path, exclude_slug: Optional[str] = None) -> Tuple[set, collections.Counter, int]:
    """Build lexicon + trigrams from `corpus/*/*/*_ocr.json` (leave-one-issue-out optional)."""
    texts: List[str] = []
    for jp in sorted(corpus_root.glob("*/*/*_ocr.json")):
        doc = json.loads(jp.read_text(encoding="utf-8"))
        if exclude_slug and doc.get("slug") == exclude_slug:
            continue
        for pg in doc.get("pages", []):
            txt = pg.get("text_verbatim") or ""
            if txt.strip():
                texts.append(txt)
    return build_lexicon_and_trigrams(texts)


def score_page(
    page_id: str,
    raw_text: str,
    *,
    lexicon: Optional[set] = None,
    trigrams: Optional[collections.Counter] = None,
    trigram_total: int = 0,
    geometry: Optional[PageGeometry] = None,
    audit_sample_rate: float = 0.02,
    helium_cost_per_page: Optional[float] = None,
) -> Dict[str, object]:
    """Score a single page (0–100) using deterministic text + optional ALTO layout signals."""
    if not math.isfinite(audit_sample_rate) or not (0.0 <= audit_sample_rate <= 1.0):
        raise ValueError(f"audit_sample_rate must be finite in [0.0, 1.0], got {audit_sample_rate!r}")
    if helium_cost_per_page is not None and (not math.isfinite(helium_cost_per_page) or helium_cost_per_page < 0.0):
        raise ValueError(f"helium_cost_per_page must be finite and non-negative, got {helium_cost_per_page!r}")

    stripped_raw = (raw_text or "").strip()
    toks = tokenize(raw_text)
    n_toks = len(toks)
    reasons: List[str] = []
    score = 0.0

    # Handle blank, near-empty, or symbol-only garbled OCR text
    if n_toks == 0:
        if stripped_raw:
            score = 60.0
            reasons.append("symbol_only_ocr_output")
        elif geometry is not None and len(geometry.blocks) > 0:
            score = 60.0
            reasons.append("empty_ocr_with_detected_blocks")
        else:
            return {
                "page_id": page_id,
                "score": 0.0,
                "route": "skip_blank_or_empty",
                "audit_sample": False,
                "reasons": ["zero_tokens"],
                "signals": {"word_count": 0},
                "estimated_helium_batch_usd": 0.0,
            }

    # Text signals
    long_words = [w for w in toks if len(w) >= 4 and not w.isdigit()]
    oov_rate: Optional[float] = None
    if lexicon and long_words:
        oov_rate = round(1.0 - sum(1 for w in long_words if w in lexicon) / len(long_words), 4)
        if oov_rate > 0.40:
            score += 35.0
            reasons.append(f"high_oov({oov_rate:.2f}>0.40)")
        elif oov_rate > 0.30:
            score += 18.0
            reasons.append(f"moderate_oov({oov_rate:.2f}>0.30)")

    char_ce: Optional[float] = None
    if trigrams and trigram_total > 0 and n_toks > 0:
        vocab_size = len(trigrams) + 1
        ll = 0.0
        steps = 0
        for w in toks:
            padded = f"^^{w}$"
            for i in range(len(w) + 1):
                cnt = trigrams.get(padded[i : i + 3], 0)
                ll += -math.log((cnt + 0.1) / (trigram_total + 0.1 * vocab_size))
                steps += 1
        char_ce = round(ll / max(1, steps), 4)
        if char_ce > 5.8:
            score += 20.0
            reasons.append(f"high_char_entropy({char_ce:.2f}>5.8)")
        elif char_ce > 5.2:
            score += 10.0
            reasons.append(f"elevated_char_entropy({char_ce:.2f}>5.2)")

    single_rate = round(
        sum(1 for w in toks if len(w) == 1 and not w.isdigit() and w not in VALID_SINGLE_LETTERS) / max(1, n_toks), 4
    )
    if single_rate > 0.06:
        score += 15.0
        reasons.append(f"stray_single_letters({single_rate:.3f}>0.06)")
    elif single_rate > 0.03:
        score += 7.0
        reasons.append(f"elevated_single_letters({single_rate:.3f}>0.03)")

    novowel_rate = round(sum(1 for w in toks if len(w) > 2 and not (set(w) & VOWELS)) / max(1, n_toks), 4)
    if novowel_rate > 0.05:
        score += 10.0
        reasons.append(f"vowelless_tokens({novowel_rate:.3f}>0.05)")

    junk_rate = round(len(ODD_SYMBOL_RE.findall(raw_text or "")) / max(1, len(raw_text or "")), 4)
    if junk_rate > 0.015:
        score += 10.0
        reasons.append(f"odd_symbol_density({junk_rate:.3f}>0.015)")

    warn = classify_token_warnings(toks)
    mixed_cnt = int(warn["mixed_script_tokens"]) + int(warn["alnum_noise_tokens"])
    mixed_pct = float(warn["mixed_or_alnum_pct"])
    if mixed_pct > 0.5 and mixed_cnt >= 5:
        score += 15.0
        reasons.append(f"mixed_script_or_alnum({mixed_pct:.2f}%,n={mixed_cnt})")

    # Optional ALTO geometry signals
    low_wc_rate: Optional[float] = None
    col_jump_rate: Optional[float] = None
    if geometry is not None:
        wc_vals = [w.wc for w in geometry.words if w.wc is not None]
        if wc_vals:
            low_wc_rate = round(sum(1 for v in wc_vals if v < 0.60) / len(wc_vals), 4)
            if low_wc_rate > 0.25:
                score += 20.0
                reasons.append(f"low_alto_wc({low_wc_rate:.2f}>0.25)")

        # Detect cross-column reading-order jumps (lines jumping back up significantly inside one block)
        transitions = 0
        jumps = 0
        for blk in geometry.blocks:
            for la, lb in zip(blk.lines, blk.lines[1:]):
                transitions += 1
                if lb.bbox.y + max(1.0, la.bbox.h) < la.bbox.y and abs(lb.bbox.x - la.bbox.x) > max(10.0, blk.bbox.w * 0.25):
                    jumps += 1
        if transitions >= 5:
            col_jump_rate = round(jumps / transitions, 4)
            if col_jump_rate > 0.05:
                score += 20.0
                reasons.append(f"cross_column_jumps({col_jump_rate:.2f}>0.05)")

    final_score = round(min(100.0, score), 2)
    if final_score < 20.0:
        route = "keep_classical"
    elif final_score < 40.0:
        route = "retry_local_or_review"
    elif final_score < 70.0:
        route = "helium_batch"
    else:
        route = "helium_plus_review"

    # Deterministic 2% quality-audit sampling on accepted classical pages
    h_val = int(hashlib.sha256(page_id.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF
    audit_sample = (route == "keep_classical") and (h_val < audit_sample_rate)

    est_unit = helium_cost_per_page if helium_cost_per_page is not None else stateless_page_cost("gemini-helium", 6_000, 12_000, batch=True)
    est_cost = round(est_unit if route in ("helium_batch", "helium_plus_review") else 0.0, 5)

    return {
        "page_id": page_id,
        "score": final_score,
        "route": route,
        "audit_sample": audit_sample,
        "reasons": reasons,
        "signals": {
            "word_count": n_toks,
            "oov_rate": oov_rate,
            "char_trigram_ce": char_ce,
            "stray_single_rate": single_rate,
            "novowel_rate": novowel_rate,
            "odd_symbol_rate": junk_rate,
            "mixed_or_alnum_pct": mixed_pct,
            "low_alto_wc_rate": low_wc_rate,
            "cross_column_jump_rate": col_jump_rate,
        },
        "estimated_helium_batch_usd": est_cost,
    }


def apply_budget(records: List[Dict[str, object]], budget_pages: Optional[int]) -> List[Dict[str, object]]:
    """Mark top-scoring pages for escalation within a fixed `--budget-pages N` cap."""
    if budget_pages is None:
        return records
    if budget_pages < 0:
        raise ValueError(f"budget_pages must be non-negative, got {budget_pages}")
    ranked = sorted(range(len(records)), key=lambda i: (-float(records[i]["score"]), str(records[i]["page_id"])))
    selected = set(ranked[:budget_pages])
    out = []
    for i, rec in enumerate(records):
        copy_rec = dict(rec)
        copy_rec["selected_in_budget"] = (i in selected) and (float(rec["score"]) >= 20.0)
        out.append(copy_rec)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic hybrid OCR triage scorer (JSONL output).")
    ap.add_argument("--input-dir", type=Path, required=True, help="Directory of baseline .txt or ALTO .xml files")
    ap.add_argument("--corpus-lexicon", type=Path, help="Optional corpus/ dir to build reference lexicon + trigrams")
    ap.add_argument("--budget-pages", type=int, default=None, help="Optional max pages to select for Vision escalation")
    ap.add_argument("--out-jsonl", type=Path, help="Optional path to write JSONL output (else stdout)")
    args = ap.parse_args()

    if not args.input_dir.exists() or not args.input_dir.is_dir():
        print(f"ERROR: --input-dir does not exist or is not a directory: {args.input_dir}", file=sys.stderr)
        return 2
    if args.budget_pages is not None and args.budget_pages < 0:
        print(f"ERROR: --budget-pages must be non-negative, got {args.budget_pages}", file=sys.stderr)
        return 2

    lex, tri, tri_tot = (None, None, 0)
    if args.corpus_lexicon is not None:
        if not args.corpus_lexicon.exists():
            print(f"ERROR: --corpus-lexicon path does not exist: {args.corpus_lexicon}", file=sys.stderr)
            return 2
        lex, tri, tri_tot = load_corpus_lexicon(args.corpus_lexicon)

    records: List[Dict[str, object]] = []
    for fp in sorted(args.input_dir.rglob("*")):
        if not fp.is_file():
            continue
        suf = fp.suffix.lower()
        if suf == ".xml":
            try:
                geom = load_alto_geometry(fp)
            except Exception as exc:
                print(f"WARN: skipping non-ALTO or unreadable XML {fp.relative_to(args.input_dir)}: {exc}", file=sys.stderr)
                continue
            text = "\n".join(" ".join(w.text for w in ln.words) for ln in geom.lines)
            records.append(score_page(str(fp.relative_to(args.input_dir)), text, lexicon=lex, trigrams=tri, trigram_total=tri_tot, geometry=geom))
        elif suf == ".txt":
            text = fp.read_text(encoding="utf-8", errors="replace")
            records.append(score_page(str(fp.relative_to(args.input_dir)), text, lexicon=lex, trigrams=tri, trigram_total=tri_tot))

    records = apply_budget(records, args.budget_pages)
    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    if args.out_jsonl:
        args.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
        args.out_jsonl.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    else:
        for ln in lines:
            print(ln)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
