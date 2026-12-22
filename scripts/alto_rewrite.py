#!/usr/bin/env python3
"""Structure-preserving byte-level in-place ALTO XML rewriter.

Designed specifically for digital library archives (such as UBSM's `pretraziva.rs`
/ `Bnl Viewer` METS+ALTO pipeline) where altering XML structure, IDs, polygons,
namespaces, or coordinate units breaks viewer hit-highlighting and METS article
references.

Key guarantees:
1. Byte-level patching (`xml.parsers.expat` `CurrentByteIndex`): ONLY the
   `CONTENT`, `SUBS_CONTENT`, `WC`, and `CC` attributes of targeted `<String>`
   elements are edited. XML declaration, version (ALTO 1.4 / 2 / 3 / 4), bare
   or namespaced tags, `MeasurementUnit`, IDs, coordinates, `<HYP>`, `<SP>`,
   `<TextBlock>`, `<TextLine>`, and article links remain untouched.
2. Zero-change runs return byte-for-byte identical output.
3. Global monotonic alignment with unique token consumption: every Vision token
   is placed at most once (eliminating duplicate-token corruption on split
   boxes or repeated headings).
4. Reversible Serbian Cyrillic<->Latin folding for cross-script comparison keys,
   while writing back strictly in the Vision text's native script.
5. Built-in structural invariance verification (`verify_structure_unchanged`)
   plus `--min-coverage` safety gate: weak pages are left untouched rather than
   corrupted, and every decision is logged in a JSON audit sidecar.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import math
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geometry import PageGeometry, load_alto_geometry

# Reversible Serbian Cyrillic -> Latin folding table for comparison keys ONLY
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "dj", "е": "e",
    "ж": "z", "з": "z", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj",
    "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "ћ": "c", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "c",
    "џ": "dz", "ш": "s",
    # Archaic / pre-reform / Russian Cyrillic letters
    "й": "i", "ы": "i", "э": "e", "ъ": "", "ь": "", "ѣ": "e", "і": "i",
    "щ": "sc", "ё": "e", "ю": "ju", "я": "ja",
}
_LAT_FOLD = str.maketrans({
    "č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d",
    "ä": "a", "ö": "o", "ü": "u", "ß": "ss",
})


def fold_comparison_key(text: str) -> str:
    """Fold Cyrillic/Latin diacritics & case into an ASCII-ish key for alignment ONLY."""
    s = unicodedata.normalize("NFC", text or "").lower()
    out: List[str] = []
    for ch in s:
        if ch in _CYR_TO_LAT:
            out.append(_CYR_TO_LAT[ch])
        else:
            out.append(ch)
    joined = "".join(out).translate(_LAT_FOLD)
    joined = joined.replace("dj", "d").replace("gj", "d")
    return re.sub(r"[^a-z0-9]+", "", joined)


def _lev_opcodes(s: str, t: str) -> List[Tuple[str, int, int, int, int]]:
    """Return Levenshtein edit opcodes `(tag, s0, s1, t0, t1)`."""
    try:
        from rapidfuzz.distance import Levenshtein as _RFLev
        return [(op.tag, op.src_start, op.src_end, op.dest_start, op.dest_end) for op in _RFLev.opcodes(s, t)]
    except ImportError:
        from difflib import SequenceMatcher
        return SequenceMatcher(None, s, t, autojunk=False).get_opcodes()


def _partial_align(needle: str, haystack: str, score_cutoff: float = 62.0) -> Optional[Tuple[float, int, int]]:
    """Find best local substring match `(score_0_100, start, end)` of `needle` inside `haystack`."""
    if not needle or not haystack:
        return None
    try:
        from rapidfuzz import fuzz
        res = fuzz.partial_ratio_alignment(needle, haystack, score_cutoff=score_cutoff)
        if res is None or res.score < score_cutoff:
            return None
        return float(res.score), int(res.dest_start), int(res.dest_end)
    except ImportError:
        # Pure-Python anchor-based fallback when rapidfuzz is absent
        n = len(needle)
        if n > len(haystack):
            return None
        best_sc, best_a, best_b = 0.0, 0, 0
        step = max(1, n // 4)
        from difflib import SequenceMatcher
        for start in range(0, len(haystack) - n + 1, step):
            window = haystack[start : start + n]
            sc = SequenceMatcher(None, needle, window, autojunk=False).ratio() * 100.0
            if sc > best_sc:
                best_sc, best_a, best_b = sc, start, start + n
        # Refine +/- step around best_a
        lo = max(0, best_a - step)
        hi = min(len(haystack) - n, best_a + step)
        for start in range(lo, hi + 1):
            window = haystack[start : start + n]
            sc = SequenceMatcher(None, needle, window, autojunk=False).ratio() * 100.0
            if sc > best_sc:
                best_sc, best_a, best_b = sc, start, start + n
        if best_sc < score_cutoff:
            return None
        return best_sc, best_a, best_b


def _char_mapping(s: str, t: str) -> List[int]:
    """Monotone character index map from `s` indices [0..len(s)] -> `t` indices [0..len(t)]."""
    m = [0] * (len(s) + 1)
    for _tag, s0, s1, t0, t1 in _lev_opcodes(s, t):
        n = s1 - s0
        d = t1 - t0
        for z in range(n):
            m[s0 + z] = t0 + (z * d // n if n else 0)
    m[len(s)] = len(t)
    return m


def _tokenize_vision(vision_text: str) -> List[str]:
    """Split Vision transcript into whitespace-delimited tokens, joining intra-paragraph soft hyphens."""
    cleaned = re.sub(
        r"([A-Za-z\u00C0-\u024F\u0400-\u04FF])[\-\u00AD\u00AC][ \t]*\r?\n[ \t]*([A-Za-z\u00C0-\u024F\u0400-\u04FF])",
        r"\1\2",
        vision_text or "",
    )
    return [tok for tok in cleaned.split() if tok.strip()]


def align_geometry_to_vision(
    geom: PageGeometry,
    vision_text: str,
    *,
    line_cutoff: float = 62.0,
    min_anchor_chars: int = 8,
    short_line_min_chars: int = 4,
) -> Dict[str, object]:
    """Globally align PageGeometry lines/words against Vision tokens with unique token consumption.

    Returns a structured alignment plan containing:
    - `placed_tokens`: count of distinct Vision tokens placed (each placed at most once)
    - `total_vision_tokens`: total non-empty-key Vision tokens
    - `coverage`: `placed_tokens / total_vision_tokens`
    - `assignments`: dict mapping `String/@ID` -> proposed attributes & audit metadata
    - `skipped_cases`: list of multi-box-to-one-word (N:1) or ambiguous cases left untouched
    """
    vtoks = _tokenize_vision(vision_text)
    vk = [fold_comparison_key(t) for t in vtoks]
    v_stream = "".join(vk)
    own: List[int] = [ti for ti, k in enumerate(vk) for _ in k]

    lines_flat = geom.lines
    line_keys = ["".join(fold_comparison_key(w.text) for w in ln.words) for ln in lines_flat]
    spans: List[Optional[Tuple[int, int]]] = [None] * len(lines_flat)

    # Pass 1: anchor long/medium lines globally with unique character claims
    candidates: List[Tuple[float, int, int, int]] = []
    for i, lk in enumerate(line_keys):
        if len(lk) >= min_anchor_chars:
            m = _partial_align(lk, v_stream, score_cutoff=line_cutoff)
            if m is not None:
                sc, a, b = m
                candidates.append((sc * min(len(lk), 30), i, a, b))

    claimed = bytearray(len(v_stream) + 1)
    for _weight, i, a, b in sorted(candidates, reverse=True):
        if b <= a:
            continue
        if sum(claimed[a:b]) <= 0.15 * (b - a):
            spans[i] = (a, b)
            for z in range(a, b):
                claimed[z] = 1

    # Pass 2: anchor shorter headings/lines against unclaimed gaps only (high threshold)
    if short_line_min_chars < min_anchor_chars:
        short_cands: List[Tuple[float, int, int, int]] = []
        for i, lk in enumerate(line_keys):
            if spans[i] is None and short_line_min_chars <= len(lk) < min_anchor_chars:
                # Search unclaimed contiguous segments of v_stream
                pos = 0
                while pos < len(v_stream):
                    while pos < len(v_stream) and claimed[pos]:
                        pos += 1
                    end = pos
                    while end < len(v_stream) and not claimed[end]:
                        end += 1
                    if end - pos >= len(lk):
                        m = _partial_align(lk, v_stream[pos:end], score_cutoff=max(82.0, line_cutoff))
                        if m is not None:
                            sc, a, b = m
                            short_cands.append((sc * len(lk), i, pos + a, pos + b))
                    pos = end
        for _weight, i, a, b in sorted(short_cands, reverse=True):
            if spans[i] is None and b > a and sum(claimed[a:b]) == 0:
                spans[i] = (a, b)
                for z in range(a, b):
                    claimed[z] = 1

    # Pass 3: interpolate unlocated line runs bounded by located neighbours in the same TextBlock
    by_block: Dict[str, List[int]] = collections.defaultdict(list)
    for i, ln in enumerate(lines_flat):
        by_block[ln.block_id].append(i)

    for idxs in by_block.values():
        idxs.sort(key=lambda idx: (lines_flat[idx].bbox.y, lines_flat[idx].bbox.x))
        j = 0
        while j < len(idxs):
            if spans[idxs[j]] is None:
                k = j
                while k < len(idxs) and spans[idxs[k]] is None:
                    k += 1
                if j > 0 and k < len(idxs):
                    prev_span = spans[idxs[j - 1]]
                    next_span = spans[idxs[k]]
                    if prev_span and next_span:
                        a, b = prev_span[1], next_span[0]
                        n = sum(len(line_keys[idx]) for idx in idxs[j:k])
                        if 0 < (b - a) <= (1.6 * n + 20) and n > 0 and sum(claimed[a:b]) <= 0.15 * (b - a):
                            cat = "".join(line_keys[idx] for idx in idxs[j:k])
                            mp = _char_mapping(cat, v_stream[a:b])
                            q = 0
                            for idx in idxs[j:k]:
                                e = q + len(line_keys[idx])
                                spans[idx] = (a + mp[q], a + mp[e])
                                q = e
                            for z in range(a, b):
                                claimed[z] = 1
                j = k
            else:
                j += 1

        # Snap tiny unclaimed gaps (<=12 chars) between consecutive lines inside the same block
        for x, y in zip(idxs, idxs[1:]):
            sx, sy = spans[x], spans[y]
            if sx and sy and 0 < sy[0] - sx[1] <= 12 and sum(claimed[sx[1] : sy[0]]) == 0:
                spans[x] = (sx[0], sy[0])
                for z in range(sx[1], sy[0]):
                    claimed[z] = 1

    # Pass 4: character-level voting from each aligned line onto its WordBoxes
    votes: List[collections.Counter] = [collections.Counter() for _ in vk]
    for i, ln in enumerate(lines_flat):
        sp = spans[i]
        if not sp:
            continue
        a, b = sp
        lk = line_keys[i]
        if not lk or b <= a:
            continue
        mp = _char_mapping(lk, v_stream[a:b])
        q = 0
        for wi, wb in enumerate(ln.words):
            wk_len = len(fold_comparison_key(wb.text))
            if wk_len > 0:
                for z in range(a + mp[q], a + mp[q + wk_len]):
                    if 0 <= z < len(own):
                        votes[own[z]][(i, wi)] += 1
                q += wk_len

    # Pass 5: unique assignment of each Vision token -> 1 WordBox OR 1 hyphen pair (HypPart1 + HypPart2)
    block_line_rank: Dict[int, int] = {}
    for idxs in by_block.values():
        for rank, li in enumerate(idxs):
            block_line_rank[li] = rank

    box_tokens: Dict[Tuple[int, int], List[Tuple[int, str, int]]] = collections.defaultdict(list)
    skipped_cases: List[Dict[str, object]] = []
    placed_tokens = 0
    hyphen_pairs = 0

    for ti, vc in enumerate(votes):
        if not vk[ti] or not vc:
            continue

        by_line: collections.Counter = collections.Counter()
        for (li, _wi), cnt in vc.items():
            by_line[li] += cnt

        top2 = by_line.most_common(2)
        # Check for true cross-line hyphenation between consecutive lines inside the same block
        if (
            len(top2) == 2
            and min(cnt for _, cnt in top2) >= 2
            and lines_flat[top2[0][0]].block_id == lines_flat[top2[1][0]].block_id
        ):
            la, lb = sorted((li for li, _ in top2), key=lambda li: block_line_rank.get(li, li))
            if block_line_rank.get(lb, -999) == block_line_rank.get(la, -1) + 1:
                wa = max(wi for (li, wi) in vc if li == la)
                wb = min(wi for (li, wi) in vc if li == lb)
                if wa == len(lines_flat[la].words) - 1 and wb == 0:
                    # Split Vision token proportionally at the voted prefix length
                    raw_tok = vtoks[ti]
                    target_key_chars = by_line[la]
                    split_idx = 0
                    acc = 0
                    for ch_i, ch in enumerate(raw_tok):
                        acc += len(fold_comparison_key(ch))
                        split_idx = ch_i + 1
                        if acc >= target_key_chars:
                            break
                    split_idx = max(1, min(len(raw_tok) - 1, split_idx)) if len(raw_tok) > 1 else len(raw_tok)
                    box_tokens[(la, wa)].append((ti, "HypPart1", split_idx))
                    box_tokens[(lb, wb)].append((ti, "HypPart2", split_idx))
                    placed_tokens += 1
                    hyphen_pairs += 1
                    continue

        # Check for N:1 split-box case (same line, 2+ boxes sharing substantial votes of 1 Vision word)
        if len(vc) >= 2:
            best_line = by_line.most_common(1)[0][0]
            same_line_boxes = sorted(
                ((wi, cnt) for (li, wi), cnt in vc.items() if li == best_line),
                key=lambda x: x[0],
            )
            if len(same_line_boxes) >= 2:
                counts_desc = sorted((cnt for _, cnt in same_line_boxes), reverse=True)
                total_line_votes = sum(counts_desc)
                other_votes = total_line_votes - counts_desc[0]
                is_contiguous = all(
                    b_wi - a_wi <= 2 for (a_wi, _), (b_wi, _) in zip(same_line_boxes, same_line_boxes[1:])
                )
                if is_contiguous and counts_desc[1] >= 2 and other_votes >= 0.25 * total_line_votes:
                    # Conservative rule: never repeat or overwrite one box of an N:1 split!
                    b_ids = [lines_flat[best_line].words[wi].ref.source_id for wi, _ in same_line_boxes]
                    orig_txts = [lines_flat[best_line].words[wi].text for wi, _ in same_line_boxes]
                    skipped_cases.append(
                        {
                            "operation": "split_boxes_one_token_skipped",
                            "string_ids": b_ids,
                            "original_texts": orig_txts,
                            "vision_token": vtoks[ti],
                            "reason": "Conservative N:1 guard: avoided duplicating a single token across multiple boxes.",
                        }
                    )
                    continue

        (best_l, best_w), _ = vc.most_common(1)[0]
        box_tokens[(best_l, best_w)].append((ti, "word", 0))
        placed_tokens += 1

    # Build final per-String-ID attribute replacement map
    assignments: Dict[str, Dict[str, object]] = {}
    for (li, wi), entries in sorted(box_tokens.items()):
        wb = lines_flat[li].words[wi]
        sid = wb.ref.source_id
        entries.sort(key=lambda e: e[0])

        # Build proposed text + optional SUBS_CONTENT
        parts: List[str] = []
        subs_content: Optional[str] = None
        op_kind = "1:1"
        if len(entries) > 1:
            op_kind = f"1:{len(entries)}_merged_in_box"

        for ti, role, split_idx in entries:
            tok = vtoks[ti]
            if role == "HypPart1":
                parts.append(tok[:split_idx])
                subs_content = tok
                op_kind = "hyphen_part1"
            elif role == "HypPart2":
                parts.append(tok[split_idx:])
                subs_content = tok
                op_kind = "hyphen_part2"
            else:
                parts.append(tok)

        new_content = " ".join(parts).strip()
        if not new_content:
            continue

        should_write_subs = subs_content is not None and (
            wb.subs_content is not None or wb.subs_type in ("HypPart1", "HypPart2")
        )
        effective_subs = subs_content if should_write_subs else None
        changed = (new_content != wb.text) or (
            effective_subs is not None and effective_subs != wb.subs_content
        )
        assignments[sid] = {
            "string_id": sid,
            "line_id": lines_flat[li].ref.source_id,
            "block_id": lines_flat[li].block_id,
            "original_content": wb.text,
            "new_content": new_content,
            "original_subs_content": wb.subs_content,
            "new_subs_content": effective_subs,
            "operation": op_kind,
            "vision_token_indices": [e[0] for e in entries],
            "changed": changed,
        }

    total_vtoks = sum(1 for k in vk if k)
    coverage = round(placed_tokens / max(1, total_vtoks), 4)
    return {
        "total_vision_tokens": total_vtoks,
        "placed_tokens": placed_tokens,
        "coverage": coverage,
        "hyphen_pairs_restored": hyphen_pairs,
        "total_alto_strings": len(geom.words),
        "matched_alto_strings": len(assignments),
        "changed_alto_strings": sum(1 for a in assignments.values() if a["changed"]),
        "skipped_cases": skipped_cases,
        "assignments": assignments,
    }


def _xml_attr_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


_TAG_HEAD_RE = re.compile(r"^<([A-Za-z_][\w:.-]*)")
_TAG_ATTR_RE = re.compile(r'(\s+)([A-Za-z_][\w:.-]*)(\s*=\s*)(?:"([^"]*)"|\'([^\']*)\')')
_TAG_END_RE = re.compile(r"^(\s*/?>)$")


def _patch_start_tag(
    tag_str: str,
    new_content: Optional[str],
    new_subs: Optional[str],
) -> Tuple[str, bool]:
    """Tokenize an XML `<String ...>` start/empty tag and patch ONLY CONTENT/SUBS_CONTENT (dropping WC/CC if changed)."""
    hm = _TAG_HEAD_RE.match(tag_str)
    if not hm:
        raise ValueError(f"Malformed XML start tag: {tag_str[:80]!r}")

    head = hm.group(0)
    pos = hm.end()
    attrs: List[List[str]] = []  # [ws, name, eq, quote, raw_val]
    while pos < len(tag_str):
        am = _TAG_ATTR_RE.match(tag_str, pos)
        if not am:
            break
        ws, name, eq, dq_val, sq_val = am.groups()
        if dq_val is not None:
            attrs.append([ws, name, eq, '"', dq_val])
        else:
            attrs.append([ws, name, eq, "'", sq_val or ""])
        pos = am.end()

    tail = tag_str[pos:]
    if not _TAG_END_RE.match(tail):
        raise ValueError(f"Unparseable XML tag tail near {tail[:40]!r} in {tag_str[:80]!r}")

    changed = False
    has_content = False
    has_subs = False
    for entry in attrs:
        name = entry[1]
        if name == "CONTENT" and new_content is not None:
            has_content = True
            if html.unescape(entry[4]) != new_content:
                entry[4] = _xml_attr_escape(new_content)
                changed = True
        elif name == "SUBS_CONTENT" and new_subs is not None:
            has_subs = True
            if html.unescape(entry[4]) != new_subs:
                entry[4] = _xml_attr_escape(new_subs)
                changed = True

    if new_content is not None and not has_content:
        attrs.append([" ", "CONTENT", "=", '"', _xml_attr_escape(new_content)])
        changed = True
    if new_subs is not None and not has_subs:
        attrs.append([" ", "SUBS_CONTENT", "=", '"', _xml_attr_escape(new_subs)])
        changed = True

    if not changed:
        return tag_str, False

    # Strip stale legacy OCR confidence attributes ONLY by attribute name (never touching attribute values)
    filtered = [entry for entry in attrs if entry[1] not in ("WC", "CC")]
    rebuilt = head + "".join(f"{ws}{name}{eq}{q}{val}{q}" for ws, name, eq, q, val in filtered) + tail
    return rebuilt, True


def _detect_xml_encoding(raw_xml: bytes, declared_encoding: Optional[str]) -> Tuple[str, int]:
    """Return `(python_encoding, code_unit_bytes)` preserving BOM / XML declaration encoding."""
    if raw_xml.startswith(b"\xff\xfe"):
        return "utf-16-le", 2
    if raw_xml.startswith(b"\xfe\xff"):
        return "utf-16-be", 2
    if raw_xml.startswith(b"\xef\xbb\xbf"):
        return "utf-8", 1
    if declared_encoding:
        norm = declared_encoding.strip().lower()
        if norm in ("utf-16", "utf-16le", "utf-16-le"):
            return "utf-16-le", 2
        if norm in ("utf-16be", "utf-16-be"):
            return "utf-16-be", 2
        return declared_encoding.strip(), 1
    return "utf-8", 1


def _find_tag_end(raw_xml: bytes, start_idx: int, enc: str, unit_bytes: int) -> int:
    """Find byte index right after the closing `>` of the start tag at `start_idx`."""
    if unit_bytes == 1:
        i = start_idx
        in_quote: Optional[int] = None
        while i < len(raw_xml):
            b = raw_xml[i]
            if in_quote is not None:
                if b == in_quote:
                    in_quote = None
            else:
                if b in (ord('"'), ord("'")):
                    in_quote = b
                elif b == ord(">"):
                    return i + 1
            i += 1
        return -1

    dq = '"'.encode(enc)
    sq = "'".encode(enc)
    gt = ">".encode(enc)
    i = start_idx
    in_q: Optional[bytes] = None
    while i + unit_bytes <= len(raw_xml):
        unit = raw_xml[i : i + unit_bytes]
        if in_q is not None:
            if unit == in_q:
                in_q = None
        else:
            if unit == dq or unit == sq:
                in_q = unit
            elif unit == gt:
                return i + unit_bytes
        i += unit_bytes
    return -1


def patch_alto_bytes(raw_xml: bytes, replacements: Dict[str, Dict[str, Optional[str]]]) -> bytes:
    """Patch ONLY `CONTENT`, `SUBS_CONTENT`, `WC`, `CC` on targeted `<String>` elements in-place.

    Guarantees:
    - If `replacements` is empty (or contains no actual text changes), returns `raw_xml` byte-for-byte.
    - Preserves original XML declaration, encoding, BOM, indentation, attribute order, namespaces,
      ALTO version, measurement units, IDs, coordinates, `<HYP>`, `<SP>`, and article links.
    - Supports both explicit `String/@ID` and ID-less ALTO `<String>` elements (matched via the
      exact same positional fallback IDs generated by `load_alto_geometry`).
    """
    if not replacements:
        return raw_xml

    parser = expat.ParserCreate()
    targets: List[Tuple[int, str]] = []
    declared_enc: List[Optional[str]] = [None]

    # Mirror `load_alto_geometry`'s Page -> TextBlock -> TextLine -> String traversal for ID-less Strings
    state = {
        "page_seen": 0,
        "page_depth": 0,
        "block_idx": 0,
        "block_depth": 0,
        "block_id": "",
        "line_idx": 0,
        "line_depth": 0,
        "line_id": "",
        "word_idx": 0,
        "depth": 0,
    }

    def _xml_decl(_version: str, encoding: Optional[str], _standalone: int) -> None:
        declared_enc[0] = encoding

    def _start_elem(name: str, attrs: Dict[str, str]) -> None:
        state["depth"] += 1
        local = name.rsplit(":", 1)[-1]
        if local == "Page":
            state["page_seen"] += 1
            if state["page_seen"] == 1:
                state["page_depth"] = state["depth"]
        elif local == "TextBlock" and state["page_depth"] > 0 and state["block_depth"] == 0:
            state["block_idx"] += 1
            state["block_depth"] = state["depth"]
            state["block_id"] = attrs.get("ID") or f"TB_{state['block_idx']}"
            state["line_idx"] = 0
        elif local == "TextLine" and state["block_depth"] > 0 and state["depth"] == state["block_depth"] + 1:
            state["line_idx"] += 1
            state["line_depth"] = state["depth"]
            state["line_id"] = attrs.get("ID") or f"{state['block_id']}_L{state['line_idx']}"
            state["word_idx"] = 0
        elif local == "String":
            explicit_id = attrs.get("ID")
            sid = explicit_id
            if state["line_depth"] > 0 and state["depth"] == state["line_depth"] + 1:
                state["word_idx"] += 1
                if not sid:
                    sid = f"{state['line_id']}_S{state['word_idx']}"
            if sid and sid in replacements:
                targets.append((parser.CurrentByteIndex, sid))

    def _end_elem(_name: str) -> None:
        if state["depth"] == state["line_depth"]:
            state["line_depth"] = 0
            state["line_id"] = ""
        if state["depth"] == state["block_depth"]:
            state["block_depth"] = 0
            state["block_id"] = ""
        if state["depth"] == state["page_depth"]:
            state["page_depth"] = 0
        state["depth"] -= 1

    parser.XmlDeclHandler = _xml_decl
    parser.StartElementHandler = _start_elem
    parser.EndElementHandler = _end_elem
    parser.Parse(raw_xml, True)

    if not targets:
        return raw_xml

    enc, unit_bytes = _detect_xml_encoding(raw_xml, declared_enc[0])
    out: List[bytes] = []
    last = 0
    any_changed = False
    for start_idx, sid in targets:
        end_idx = _find_tag_end(raw_xml, start_idx, enc, unit_bytes)
        if end_idx == -1:
            raise ValueError(f"Malformed XML tag near byte offset {start_idx} for String ID={sid}")

        tag_bytes = raw_xml[start_idx:end_idx]
        tag_str = tag_bytes.decode(enc)
        spec = replacements[sid]
        patched, did_change = _patch_start_tag(tag_str, spec.get("CONTENT"), spec.get("SUBS_CONTENT"))

        out.append(raw_xml[last:start_idx])
        if did_change:
            out.append(patched.encode(enc, errors="xmlcharrefreplace"))
            any_changed = True
        else:
            out.append(tag_bytes)
        last = end_idx

    if not any_changed:
        return raw_xml
    out.append(raw_xml[last:])
    return b"".join(out)


def structural_skeleton_hash(raw_xml: bytes) -> str:
    """Compute canonical SHA-256 hash of ALTO structure ignoring ONLY String text & WC/CC."""
    root = ET.fromstring(raw_xml)
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "String":
            for attr in ("CONTENT", "SUBS_CONTENT", "WC", "CC"):
                elem.attrib.pop(attr, None)
    canonical = ET.canonicalize(ET.tostring(root, encoding="unicode"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_structure_unchanged(original_xml: bytes, rewritten_xml: bytes) -> Tuple[bool, str, str]:
    """Verify XML structure, IDs, coordinates, and non-text attributes are 100% invariant."""
    h_orig = structural_skeleton_hash(original_xml)
    h_new = structural_skeleton_hash(rewritten_xml)
    return h_orig == h_new, h_orig, h_new


def rewrite_alto_file(
    alto_in: Path,
    vision_text: str,
    alto_out: Path,
    *,
    sidecar_out: Optional[Path] = None,
    min_coverage: float = 0.85,
    force: bool = False,
) -> Dict[str, object]:
    """Align Vision text to an existing ALTO XML file and patch ONLY `<String>` text in-place."""
    if not math.isfinite(min_coverage) or not (0.0 <= min_coverage <= 1.0):
        raise ValueError(f"min_coverage must be a finite float in [0.0, 1.0], got {min_coverage!r}")

    raw_in = alto_in.read_bytes()
    geom = load_alto_geometry(raw_in)
    plan = align_geometry_to_vision(geom, vision_text)

    coverage = float(plan["coverage"])
    gate_passed = force or (coverage >= min_coverage)

    replacements: Dict[str, Dict[str, Optional[str]]] = {}
    if gate_passed:
        for sid, rec in plan["assignments"].items():
            if rec["changed"]:
                replacements[sid] = {
                    "CONTENT": str(rec["new_content"]),
                    "SUBS_CONTENT": str(rec["new_subs_content"]) if rec["new_subs_content"] is not None else None,
                }

    raw_out = patch_alto_bytes(raw_in, replacements) if gate_passed else raw_in
    struct_ok, h_orig, h_new = verify_structure_unchanged(raw_in, raw_out)
    if not struct_ok:
        raise RuntimeError(
            f"Structure invariance check FAILED for {alto_in}: {h_orig} != {h_new}. Refusing to write."
        )

    alto_out.parent.mkdir(parents=True, exist_ok=True)
    alto_out.write_bytes(raw_out)

    receipt = {
        "input_alto": str(alto_in),
        "output_alto": str(alto_out),
        "alto_version": geom.alto_version,
        "measurement_unit": geom.unit,
        "min_coverage_gate": min_coverage,
        "gate_passed": gate_passed,
        "byte_identical_noop": raw_out == raw_in,
        "structure_invariant": struct_ok,
        "structure_sha256": h_new,
        "total_vision_tokens": plan["total_vision_tokens"],
        "placed_tokens": plan["placed_tokens"],
        "coverage": coverage,
        "hyphen_pairs_restored": plan["hyphen_pairs_restored"],
        "total_alto_strings": plan["total_alto_strings"],
        "matched_alto_strings": plan["matched_alto_strings"],
        "changed_alto_strings": len(replacements) if gate_passed else 0,
        "skipped_n_to_1_cases": len(plan["skipped_cases"]),
        "skipped_cases": plan["skipped_cases"],
        "changes": [rec for rec in plan["assignments"].values() if rec["changed"]] if gate_passed else [],
    }
    if sidecar_out:
        sidecar_out.parent.mkdir(parents=True, exist_ok=True)
        sidecar_out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    return receipt


def main() -> int:
    ap = argparse.ArgumentParser(description="Structure-preserving byte-level ALTO XML rewriter.")
    ap.add_argument("--alto", type=Path, required=True, help="Existing library ALTO XML file (v1.4–v4.4)")
    ap.add_argument("--vision-json", type=Path, help="Corpus <slug>_ocr.json file")
    ap.add_argument("--vision-txt", type=Path, help="Plain text file containing Vision OCR for this page")
    ap.add_argument("--page", type=int, default=1, help="1-indexed page number in --vision-json")
    ap.add_argument(
        "--layer",
        default="text_verbatim",
        choices=["text_verbatim", "text_normalized"],
        help="Text layer from --vision-json (default: text_verbatim to preserve original dialect/script)",
    )
    ap.add_argument("--out", type=Path, required=True, help="Output patched ALTO XML path")
    ap.add_argument("--sidecar", type=Path, help="Optional JSON audit sidecar path")
    ap.add_argument(
        "--min-coverage",
        type=float,
        default=0.85,
        help="Minimum fraction of Vision tokens placed before patching (default: 0.85; weak pages left untouched)",
    )
    ap.add_argument("--force", action="store_true", help="Apply patches even if coverage < --min-coverage")
    args = ap.parse_args()

    if args.vision_txt:
        v_text = args.vision_txt.read_text(encoding="utf-8")
    elif args.vision_json:
        doc = json.loads(args.vision_json.read_text(encoding="utf-8"))
        pg = next((p for p in doc["pages"] if int(p["page"]) == args.page), None)
        if pg is None:
            print(f"ERROR: page {args.page} not found in {args.vision_json}", file=sys.stderr)
            return 2
        v_text = pg.get(args.layer) or pg.get("text_verbatim") or ""
    else:
        print("ERROR: provide either --vision-json or --vision-txt", file=sys.stderr)
        return 2

    try:
        receipt = rewrite_alto_file(
            args.alto,
            v_text,
            args.out,
            sidecar_out=args.sidecar,
            min_coverage=args.min_coverage,
            force=args.force,
        )
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    summary = {k: v for k, v in receipt.items() if k not in ("changes", "skipped_cases")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
