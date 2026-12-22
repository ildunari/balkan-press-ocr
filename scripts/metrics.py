#!/usr/bin/env python3
"""Full-sequence OCR comparison metrics and search-gain reporting (no prefix truncation).

Computes:
- Exact Levenshtein character disagreement (normalized edit distance, full text)
- Exact Levenshtein word disagreement (normalized token edit distance, full text)
- Order-independent multiset word overlap (bag-of-words recall & F1)
- Heuristic Unicode script-mixing / alphanumeric-noise / Russian-orthography flags
- UBSM-style proper-name / capitalized-entity search-gain comparison

Note: Comparing a legacy baseline against a Vision OCR transcript measures
*inter-system disagreement* (or proxy entity-search gain), not accuracy against
human-adjudicated ground truth. For true ground-truth CER/WER with issue-clustered
bootstrap confidence intervals, use `scripts/qa_eval.py`.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Dict, List, Sequence

# Non-Serbian Cyrillic letters typical of Russian or pre-reform orthography
RUSSIAN_CYRILLIC = set("ыэъёщйЫЭЪЁЩЙ")
CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")
TOKEN_RE = re.compile(r"[\w\u0400-\u04FF\u00C0-\u024F]+", re.UNICODE)
# Join soft line-end hyphens ONLY across a single newline between word letters (not blank lines / paragraphs)
_INTRALINE_HYPHEN_RE = re.compile(
    r"([A-Za-z\u00C0-\u024F\u0400-\u04FF])[\-\u00AD\u00AC][ \t]*\r?\n[ \t]*([A-Za-z\u00C0-\u024F\u0400-\u04FF])"
)
# Capitalized candidate proper names (length >= 4, sentence-internal or standalone Title Case)
_PROPER_NAME_RE = re.compile(r"\b([A-ZČĆŽŠĐА-ЯЂЈЉЊЋЏ][a-zčćžšđа-яђјљњћџ]{3,})\b")


def normalize_for_comparison(text: str) -> str:
    """Normalize NFC, within-line hyphenation, and whitespace for fair comparison.

    Does NOT strip hyphens across blank lines (paragraph/article boundaries).
    """
    s = unicodedata.normalize("NFC", text or "")
    s = _INTRALINE_HYPHEN_RE.sub(r"\1\2", s)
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
    """Heuristic token flags separating mixed-script homoglyphs from Russian orthography.

    Note: Heuristic flags can also catch legitimate superscript footnotes,
    advertisement codes, and historical accented spellings.
    """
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

    Computes character and word denominators independently so punctuation-only
    strings (e.g., '!' vs '!') report 0 character edits and 0.0 character
    disagreement instead of a false penalty.
    """
    b_norm = normalize_for_comparison(baseline_text)
    r_norm = normalize_for_comparison(reference_text)
    b_toks = TOKEN_RE.findall(b_norm)
    r_toks = TOKEN_RE.findall(r_norm)

    # Independent character metrics
    if r_norm:
        char_edits = levenshtein_distance(b_norm, r_norm)
        char_disagreement = round(char_edits / len(r_norm), 4)
    else:
        char_edits = len(b_norm)
        char_disagreement = None

    # Independent word metrics
    if r_toks:
        word_edits = levenshtein_distance(b_toks, r_toks)
        word_disagreement = round(word_edits / len(r_toks), 4)
        bc, rc = Counter(b_toks), Counter(r_toks)
        matched = sum((bc & rc).values())
        recall = round(matched / len(r_toks), 4)
        prec = matched / len(b_toks) if b_toks else 0.0
        rec_raw = matched / len(r_toks)
        f1 = round((2 * prec * rec_raw) / (prec + rec_raw), 4) if (prec + rec_raw) > 0 else 0.0
    else:
        word_edits = len(b_toks)
        word_disagreement = None
        matched = 0
        recall = None
        f1 = None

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


def extract_proper_name_candidates(text: str) -> Counter:
    """Extract capitalized non-sentence-initial candidate proper names (proxy for search queries)."""
    cleaned = _INTRALINE_HYPHEN_RE.sub(r"\1\2", unicodedata.normalize("NFC", text or ""))
    # Exclude tokens immediately following sentence-ending punctuation or line starts (past any horizontal spaces)
    counts: Counter = Counter()
    for m in _PROPER_NAME_RE.finditer(cleaned):
        j = m.start() - 1
        while j >= 0 and cleaned[j] in (" ", "\t"):
            j -= 1
        if j < 0 or cleaned[j] in (".", "!", "?", "\n", "\r"):
            continue
        counts[m.group(1).lower()] += 1
    return counts


def compute_search_gain(baseline_texts: Sequence[str], reference_texts: Sequence[str]) -> Dict[str, object]:
    """Measure how many proper-name occurrences in `reference_texts` are findable in `baseline_texts`.

    Mirrors UBSM's 2015 evaluation framing (additional searchable hits recovered
    after OCR correction). Note: Uses Vision OCR capitalized tokens as a proxy;
    true entity recall requires human-annotated ground truth (`scripts/qa_eval.py`).
    """
    if len(baseline_texts) != len(reference_texts):
        raise ValueError(
            f"baseline_texts ({len(baseline_texts)}) and reference_texts ({len(reference_texts)}) length mismatch"
        )
    total_ref_hits = 0
    baseline_found_hits = 0
    unique_ref_terms = set()
    unique_found_terms = set()

    for b_txt, r_txt in zip(baseline_texts, reference_texts):
        ref_names = extract_proper_name_candidates(r_txt)
        base_toks = Counter(tokenize(b_txt))
        for term, cnt in ref_names.items():
            total_ref_hits += cnt
            unique_ref_terms.add(term)
            found = min(cnt, base_toks.get(term, 0))
            baseline_found_hits += found
            if found > 0:
                unique_found_terms.add(term)

    recall_pct = round(100.0 * baseline_found_hits / total_ref_hits, 2) if total_ref_hits else None
    gain_pct = round(100.0 * (total_ref_hits - baseline_found_hits) / baseline_found_hits, 2) if baseline_found_hits else None
    return {
        "reference_name_occurrences": total_ref_hits,
        "baseline_findable_occurrences": baseline_found_hits,
        "missed_in_baseline_occurrences": total_ref_hits - baseline_found_hits,
        "baseline_findability_pct": recall_pct,
        "relative_search_hit_gain_pct": gain_pct,
        "unique_reference_names": len(unique_ref_terms),
        "unique_baseline_findable_names": len(unique_found_terms),
    }


def main() -> int:
    print("metrics.py module OK — import compare_baseline_to_reference() or compute_search_gain().")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
