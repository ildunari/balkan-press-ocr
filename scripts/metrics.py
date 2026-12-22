#!/usr/bin/env python3
"""Full-sequence OCR comparison metrics (no prefix truncation).

Computes:
- Exact Levenshtein character disagreement (normalized edit distance, full text)
- Exact Levenshtein word disagreement (normalized token edit distance, full text)
- Order-independent multiset word overlap (bag-of-words recall & F1)
- Unicode script-mixing warnings (separating true mixed-script homoglyphs from
  genuine foreign-language or pre-reform Russian passages)

Note: Comparing a legacy baseline against a Vision OCR transcript measures
*inter-system disagreement*, not accuracy against human-adjudicated ground truth.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Dict, List, Optional, Tuple


# Non-Serbian Cyrillic letters typical of Russian or pre-reform orthography
RUSSIAN_CYRILLIC = set("ыэъёщйЫЭЪЁЩЙ")
CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")
TOKEN_RE = re.compile(r"[\w\u0400-\u04FF\u00C0-\u024F]+", re.UNICODE)


def normalize_for_comparison(text: str) -> str:
    """Normalize whitespace and soft hyphenation for fair text comparison."""
    s = unicodedata.normalize("NFC", text or "")
    s = re.sub(r"-\s*\n\s*", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def tokenize(text: str) -> List[str]:
    return TOKEN_RE.findall(normalize_for_comparison(text))


def levenshtein_distance(seq_a, seq_b) -> int:
    """Exact Levenshtein distance (uses C++ rapidfuzz when installed, pure-Python fallback)."""
    if seq_a == seq_b:
        return 0
    la, lb = len(seq_a), len(seq_b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    try:
        from rapidfuzz.distance import Levenshtein as _RFLev
        return int(_RFLev.distance(seq_a, seq_b))
    except ImportError:
        pass
    if la < lb:
        seq_a, seq_b = seq_b, seq_a
        la, lb = lb, la

    prev = list(range(lb + 1))
    for i, ca in enumerate(seq_a, 1):
        curr = [i] + [0] * lb
        for j, cb in enumerate(seq_b, 1):
            cost = 0 if ca == cb else 1
            ins = curr[j - 1] + 1
            dele = prev[j] + 1
            sub = prev[j - 1] + cost
            curr[j] = ins if ins < dele and ins < sub else (dele if dele < sub else sub)
        prev = curr
    return prev[lb]


def classify_token_warnings(tokens: List[str]) -> Dict[str, object]:
    """Separate true mixed-script homoglyph noise from Russian/archaic orthography."""
    mixed_script = 0
    alnum_noise = 0
    russian_orth = 0
    for tok in tokens:
        if len(tok) <= 1:
            continue
        has_cyr = bool(CYRILLIC_RE.search(tok))
        has_lat = bool(LATIN_RE.search(tok))
        has_dig = any(ch.isdigit() for ch in tok)
        if has_cyr and has_lat:
            mixed_script += 1
        elif (has_cyr or has_lat) and has_dig and not re.match(r"^\d+[a-zа-ш]?$", tok):
            alnum_noise += 1
        if any(ch in RUSSIAN_CYRILLIC for ch in tok):
            russian_orth += 1

    total = max(1, len(tokens))
    return {
        "mixed_script_tokens": mixed_script,
        "alnum_noise_tokens": alnum_noise,
        "russian_orthography_tokens": russian_orth,
        "mixed_or_alnum_pct": round(100.0 * (mixed_script + alnum_noise) / total, 3),
    }


def detect_dominant_script(text: str) -> str:
    """Return ISO 15924 script code ('Cyrl', 'Latn', or 'Zyyy' for blank/numeric)."""
    cyr = len(CYRILLIC_RE.findall(text or ""))
    lat = len(LATIN_RE.findall(text or ""))
    if cyr == 0 and lat == 0:
        return "Zyyy"
    return "Cyrl" if cyr >= lat else "Latn"


def compare_baseline_to_reference(baseline_text: str, reference_text: str) -> Dict[str, object]:
    """Compute untruncated full-sequence disagreement and multiset overlap.

    Returns raw edit counts so callers can compute exact micro-averages across pages.
    """
    b_norm = normalize_for_comparison(baseline_text)
    r_norm = normalize_for_comparison(reference_text)
    b_toks = TOKEN_RE.findall(b_norm)
    r_toks = TOKEN_RE.findall(r_norm)

    if not r_toks:
        return {
            "ref_chars": len(r_norm),
            "baseline_chars": len(b_norm),
            "ref_words": 0,
            "baseline_words": len(b_toks),
            "char_edits": len(b_norm),
            "word_edits": len(b_toks),
            "char_disagreement": None,
            "word_disagreement": None,
            "word_overlap_recall": None,
            "word_overlap_f1": None,
            "baseline_warnings": classify_token_warnings(b_toks),
            "reference_warnings": classify_token_warnings(r_toks),
        }

    # Exact full-sequence Levenshtein (word level first; char level uses fast C/difflib or full DP)
    word_edits = levenshtein_distance(b_toks, r_toks)
    word_disagreement = round(word_edits / len(r_toks), 4)

    # Full-sequence character Levenshtein (split on paragraph/chunk only if >50k chars)
    char_edits = levenshtein_distance(b_norm, r_norm)
    char_disagreement = round(char_edits / max(1, len(r_norm)), 4)

    bc, rc = Counter(b_toks), Counter(r_toks)
    matched = sum((bc & rc).values())
    recall = round(matched / len(r_toks), 4)
    prec = matched / len(b_toks) if b_toks else 0.0
    f1 = round((2 * prec * (matched / len(r_toks)) / (prec + (matched / len(r_toks)))), 4) if (prec + matched) > 0 else 0.0

    return {
        "ref_chars": len(r_norm),
        "baseline_chars": len(b_norm),
        "ref_words": len(r_toks),
        "baseline_words": len(b_toks),
        "char_edits": char_edits,
        "word_edits": word_edits,
        "matched_words": matched,
        "char_disagreement": char_disagreement,
        "word_disagreement": word_disagreement,
        "word_overlap_recall": recall,
        "word_overlap_f1": f1,
        "baseline_warnings": classify_token_warnings(b_toks),
        "reference_warnings": classify_token_warnings(r_toks),
    }


def main() -> int:
    print("metrics.py module OK — import compare_baseline_to_reference() or run verify_corpus.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
