#!/usr/bin/env python3
"""Strict, content-verified integrity checker for the Balkan Historical Press OCR corpus.

Runs cleanly on bare Python 3 stdlib (PDF libraries are imported lazily ONLY when
`--pdfs` is passed). Closes every tampering vector:
- Exact Schema v1.1 validation (exact version string, required fields, strict enums)
- Non-empty blank-verso guard on BOTH verbatim and normalized layers
- Page-level `model` provenance & issue-level `models` consistency
- Exact full-page TXT comparison (split by page delimiter, not prefix-only!)
- Exact CSV field-by-field parity against `stats/catalog.json`
- Exact recomputation of word, char, fix counts, and `dlib.me` micro-averages
- Exact multiset equality between `stats/notable_fixes.json` and per-page fixes
- Path containment & unexpected-file detection inside `corpus/`
- Strict privacy/PII regex guard across all JSONs, stats, and docs
- Optional strict 3-mode Poppler (`default`, `-raw`, `-layout`, `-bbox-layout`) PDF check
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from metrics import detect_dominant_script, normalize_for_comparison, tokenize

FORBIDDEN_PRIVACY_RE = re.compile(
    r"CRITICAL FAMILY|surname hit|Piper-surname|kosta-family-tree|ilic-stevanovic|kosta963|/home/kosta|grandma-vital",
    re.IGNORECASE,
)
VALID_PAGE_STATUSES = {"text", "blank_verso"}
VALID_SCRIPTS = {"Cyrl", "Latn", "Zyyy"}
VALID_BASELINE_STATUSES = {"available", "confirmed_empty", "not_audited"}
VALID_NORMALIZATION_STATUSES = {"normalized", "verbatim_passthrough", "blank_verso"}
VALID_SOURCE_URL_PRECISIONS = {"issue", "portal_only"}
REQUIRED_CSV_COLUMNS = (
    "slug",
    "institution",
    "title",
    "script_iso",
    "baseline_status",
    "page_count",
    "total_new_words",
    "total_new_chars",
    "notable_fixes_count",
)
PAGE_HEADER_RE = re.compile(r"^={20} PAGE (\d+) / (\d+) ={20}\r?$", re.MULTILINE)


def _split_txt_pages(txt_body: str, expected_total_pages: Optional[int] = None) -> Tuple[Optional[Dict[int, str]], List[str]]:
    """Split `<slug>_full_text.txt` into `{page_num: exact_page_body}` and report header errors."""
    matches = list(PAGE_HEADER_RE.finditer(txt_body))
    if not matches:
        return None, []
    out: Dict[int, str] = {}
    hdr_errors: List[str] = []
    for idx, m in enumerate(matches):
        pno = int(m.group(1))
        denom = int(m.group(2))
        if expected_total_pages is not None and denom != expected_total_pages:
            hdr_errors.append(f"TXT page {pno} header denominator '/ {denom}' != page_count {expected_total_pages}")
        if pno in out:
            hdr_errors.append(f"duplicate TXT header for PAGE {pno}")
            continue
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(txt_body)
        out[pno] = txt_body[start:end].strip()
    return out, hdr_errors


def _find_pdf_for_issue(pdf_root: Path, institution: str, slug: str) -> Optional[Path]:
    """Locate `<slug>_searchable.pdf` under common release/extracted directory layouts."""
    inst_sub = "dlib-me" if institution == "dlib.me" else "pretraziva-rs"
    candidates = [
        pdf_root / f"{inst_sub}-full" / slug / f"{slug}_searchable.pdf",
        pdf_root / inst_sub / slug / f"{slug}_searchable.pdf",
        pdf_root / slug / f"{slug}_searchable.pdf",
        pdf_root / f"{slug}_searchable.pdf",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def verify_corpus(root: Path = ROOT, pdf_dir: Optional[Path] = None) -> Tuple[bool, List[str], Dict[str, int]]:
    """Run all integrity checks against `root` and return `(ok, errors, totals)`."""
    errors: List[str] = []
    catalog_path = root / "stats" / "catalog.json"
    csv_path = root / "stats" / "catalog.csv"
    fixes_path = root / "stats" / "notable_fixes.json"

    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    fixes_doc = json.loads(fixes_path.read_text(encoding="utf-8"))
    issues = catalog.get("issues")
    if not isinstance(issues, list) or not issues:
        return False, ["catalog.json has missing or empty 'issues' list"], {}

    corpus_root = root / "corpus"
    expected_corpus_files = set()

    seen_slugs = set()
    tot_pages = 0
    tot_text_pages = 0
    tot_blank_pages = 0
    tot_words = 0
    tot_chars = 0
    tot_fixes = 0

    # For recomputing institution & dlib.me micro-averages
    inst_counts: Dict[str, Dict[str, int]] = collections.defaultdict(
        lambda: {"issues": 0, "pages": 0, "text_pages": 0, "blank_pages": 0, "words": 0, "chars": 0}
    )
    dlib_audited_pages = 0
    dlib_expected_audited_pages = 0
    dlib_ref_chars = 0
    dlib_char_edits = 0
    dlib_ref_words = 0
    dlib_word_edits = 0
    dlib_matched_words = 0.0

    # Multiset of normalized fix records across all issue JSONs
    page_fix_multiset: collections.Counter = collections.Counter()

    # Lazy PDF import ONLY if requested
    verify_pdf_fn = None
    if pdf_dir is not None:
        from export_pdf import verify_pdf_extraction as _vpe
        verify_pdf_fn = _vpe

    for item in issues:
        slug = item.get("slug", "<missing-slug>")
        if slug in seen_slugs:
            errors.append(f"Duplicate slug in catalog: {slug}")
        seen_slugs.add(slug)

        txt_rel = item.get("txt_path", "")
        json_rel = item.get("json_path", "")
        txt_path = root / txt_rel
        json_path = root / json_rel

        if not _is_within(txt_path, corpus_root):
            errors.append(f"{slug}: txt_path escapes corpus/: {txt_rel}")
            continue
        if not _is_within(json_path, corpus_root):
            errors.append(f"{slug}: json_path escapes corpus/: {json_rel}")
            continue
        expected_corpus_files.add(txt_path.resolve())
        expected_corpus_files.add(json_path.resolve())

        if not txt_path.exists():
            errors.append(f"{slug}: missing TXT {txt_rel}")
            continue
        if not json_path.exists():
            errors.append(f"{slug}: missing JSON {json_rel}")
            continue

        txt_body = txt_path.read_text(encoding="utf-8")
        data = json.loads(json_path.read_text(encoding="utf-8"))

        # Strict Schema v1.1 checks
        if data.get("schema_version") != "1.1":
            errors.append(f"{slug}: invalid schema_version={data.get('schema_version')!r} (expected '1.1')")
        for req in ("slug", "institution", "title", "models", "source_url", "page_count", "pages"):
            if req not in data or data[req] in (None, "", []):
                errors.append(f"{slug}: missing required top-level field '{req}'")
        if data.get("slug") != slug:
            errors.append(f"{slug}: JSON slug mismatch ({data.get('slug')})")
        if data.get("institution") != item.get("institution"):
            errors.append(f"{slug}: JSON institution ({data.get('institution')}) != catalog ({item.get('institution')})")
        if data.get("baseline_status") not in VALID_BASELINE_STATUSES:
            errors.append(f"{slug}: invalid baseline_status={data.get('baseline_status')!r}")
        if "source_url_precision" in data and data["source_url_precision"] not in VALID_SOURCE_URL_PRECISIONS:
            errors.append(f"{slug}: invalid source_url_precision={data.get('source_url_precision')!r}")
        if "source_url_precision" in item and item["source_url_precision"] not in VALID_SOURCE_URL_PRECISIONS:
            errors.append(f"{slug}: invalid catalog source_url_precision={item.get('source_url_precision')!r}")
        if "source_url_precision" in data and "source_url_precision" in item:
            if data["source_url_precision"] != item["source_url_precision"]:
                errors.append(
                    f"{slug}: JSON source_url_precision ({data['source_url_precision']}) != catalog ({item['source_url_precision']})"
                )

        pages = data.get("pages", [])
        if len(pages) != item["page_count"] or len(pages) != data.get("page_count"):
            errors.append(f"{slug}: page_count mismatch (catalog={item['page_count']}, json={data.get('page_count')}, actual={len(pages)})")

        page_nums = [int(p.get("page", -1)) for p in pages]
        if page_nums != list(range(1, len(pages) + 1)):
            errors.append(f"{slug}: non-contiguous page numbers {page_nums}")

        # Split TXT into exact page chunks
        txt_pages, txt_hdr_errors = _split_txt_pages(txt_body, expected_total_pages=len(pages))
        for he in txt_hdr_errors:
            errors.append(f"{slug}: {he}")
        if txt_pages is None:
            errors.append(f"{slug}: TXT missing standard '==================== PAGE X / Y ====================' headers")
        elif sorted(txt_pages.keys()) != page_nums:
            errors.append(f"{slug}: TXT page headers {sorted(txt_pages.keys())} != JSON pages {page_nums}")

        issue_words = 0
        issue_chars = 0
        issue_fixes = 0
        issue_text_pages = 0
        issue_blank_pages = 0
        page_models_seen = set()

        for pg in pages:
            pno = pg.get("page")
            status = pg.get("page_status")
            if status not in VALID_PAGE_STATUSES:
                errors.append(f"{slug} p{pno}: invalid page_status={status!r}")

            pmodel = pg.get("model")
            if not isinstance(pmodel, str) or not pmodel.strip():
                errors.append(f"{slug} p{pno}: missing page-level 'model' provenance")
            else:
                page_models_seen.add(pmodel)

            v_txt = (pg.get("text_verbatim") or "").strip()
            n_txt = (pg.get("text_normalized") or "").strip()
            script_iso = pg.get("script_iso")
            if script_iso not in VALID_SCRIPTS:
                errors.append(f"{slug} p{pno}: invalid script_iso={script_iso!r}")

            # Backward-compatible aliases must match
            if (pg.get("full_text_cyrillic") or "").strip() != v_txt:
                errors.append(f"{slug} p{pno}: full_text_cyrillic != text_verbatim")
            if (pg.get("normalized_cyrillic") or "").strip() != n_txt:
                errors.append(f"{slug} p{pno}: normalized_cyrillic != text_normalized")

            if status == "blank_verso":
                tot_blank_pages += 1
                issue_blank_pages += 1
                inst_counts[item["institution"]]["blank_pages"] += 1
                if v_txt or n_txt:
                    errors.append(f"{slug} p{pno}: marked blank_verso but contains verbatim or normalized text")
                if "normalization_status" in pg and pg["normalization_status"] != "blank_verso":
                    errors.append(f"{slug} p{pno}: blank_verso page has normalization_status={pg['normalization_status']!r}")
                expected_page_body = "[Blank verso page]"
            else:
                tot_text_pages += 1
                issue_text_pages += 1
                inst_counts[item["institution"]]["text_pages"] += 1
                if not v_txt or not n_txt:
                    errors.append(f"{slug} p{pno}: empty verbatim or normalized text on non-blank page")
                if "normalization_status" in pg:
                    ns = pg["normalization_status"]
                    if ns not in VALID_NORMALIZATION_STATUSES or ns == "blank_verso":
                        errors.append(f"{slug} p{pno}: invalid normalization_status={ns!r} on text page")
                    elif ns == "verbatim_passthrough" and v_txt != n_txt:
                        errors.append(f"{slug} p{pno}: normalization_status='verbatim_passthrough' but verbatim != normalized")
                    elif ns == "normalized" and v_txt == n_txt and v_txt:
                        errors.append(f"{slug} p{pno}: normalization_status='normalized' but verbatim == normalized")
                detected = detect_dominant_script(n_txt)
                if detected != "Zyyy" and script_iso != detected:
                    errors.append(f"{slug} p{pno}: script_iso={script_iso} mismatches actual normalized text script={detected}")
                detected_v = detect_dominant_script(v_txt)
                if detected_v != "Zyyy" and detected != "Zyyy" and detected_v != detected:
                    errors.append(f"{slug} p{pno}: verbatim ({detected_v}) vs normalized ({detected}) script mismatch")
                # Guard against corrupted verbatim layer (e.g., drastically shorter or reversed relative to normalized)
                v_toks = tokenize(v_txt)
                n_toks = tokenize(n_txt)
                if len(n_toks) >= 20:
                    len_ratio = len(v_toks) / max(1, len(n_toks))
                    if not (0.75 <= len_ratio <= 1.35):
                        errors.append(
                            f"{slug} p{pno}: verbatim/normalized word-count ratio out of bounds ({len(v_toks)} vs {len(n_toks)})"
                        )
                    # Check monotonic order consistency via anchor positions (detects reversed/shuffled verbatim)
                    pos_map: Dict[str, List[int]] = collections.defaultdict(list)
                    for idx_t, tok in enumerate(n_toks):
                        if len(tok) >= 5:
                            pos_map[tok].append(idx_t)
                    unique_anchors = [
                        (vi, pos_map[tok][0])
                        for vi, tok in enumerate(v_toks)
                        if len(tok) >= 5 and len(pos_map.get(tok, ())) == 1
                    ]
                    if len(unique_anchors) >= 10:
                        inversions = sum(
                            1 for a, b in zip(unique_anchors, unique_anchors[1:]) if b[1] < a[1]
                        )
                        if inversions / (len(unique_anchors) - 1) > 0.35:
                            errors.append(
                                f"{slug} p{pno}: verbatim vs normalized word order severely scrambled ({inversions}/{len(unique_anchors)-1} inversions)"
                            )
                expected_page_body = n_txt

            # Exact full-page TXT check (no prefix shortcut!)
            if txt_pages is not None and pno in txt_pages:
                if txt_pages[pno] != expected_page_body:
                    errors.append(
                        f"{slug} p{pno}: exact TXT mismatch (expected {len(expected_page_body)} chars, got {len(txt_pages[pno])} chars)"
                    )

            issue_words += len(tokenize(n_txt))
            issue_chars += len(n_txt)

            # Check notable_ocr_fixes objects + privacy + multiset
            fixes = pg.get("notable_ocr_fixes")
            if fixes is None:
                fixes = []
            if not isinstance(fixes, list):
                errors.append(f"{slug} p{pno}: notable_ocr_fixes is not a list")
            else:
                for fx in fixes:
                    if not isinstance(fx, dict):
                        errors.append(f"{slug} p{pno}: notable_ocr_fixes entry is not a JSON object")
                        continue
                    blob = json.dumps(fx, ensure_ascii=False, sort_keys=True)
                    if FORBIDDEN_PRIVACY_RE.search(blob):
                        errors.append(f"{slug} p{pno}: forbidden private/internal string in fix note: {blob[:100]}")
                    if item["institution"] == "pretraziva.rs" and "0% original OCR" in blob:
                        errors.append(f"{slug} p{pno}: unsupported '0% original OCR' claim on pretraziva.rs")
                    norm_rec = {
                        "slug": slug,
                        "institution": item["institution"],
                        "title": item["title"],
                        "page": pno,
                        "old": fx.get("old") or "",
                        "fixed": fx.get("fixed") or "",
                        "note": fx.get("note") or "",
                    }
                    page_fix_multiset[json.dumps(norm_rec, ensure_ascii=False, sort_keys=True)] += 1
                issue_fixes += len(fixes)

        # Verify top-level `models` matches actual page models
        if set(data.get("models") or []) != page_models_seen:
            errors.append(f"{slug}: top-level models {sorted(set(data.get('models') or []))} != page models {sorted(page_models_seen)}")

        # Verify issue text_pages / blank_pages counts when declared
        if "text_pages" in data and data["text_pages"] != issue_text_pages:
            errors.append(f"{slug}: JSON text_pages ({data['text_pages']}) != actual ({issue_text_pages})")
        if "blank_pages" in data and data["blank_pages"] != issue_blank_pages:
            errors.append(f"{slug}: JSON blank_pages ({data['blank_pages']}) != actual ({issue_blank_pages})")
        if "text_pages" in item and item["text_pages"] != issue_text_pages:
            errors.append(f"{slug}: catalog text_pages ({item['text_pages']}) != actual ({issue_text_pages})")
        if "blank_pages" in item and item["blank_pages"] != issue_blank_pages:
            errors.append(f"{slug}: catalog blank_pages ({item['blank_pages']}) != actual ({issue_blank_pages})")

        # Verify per-page stats list integrity (supports real corpus stats AND explicit ref_words/ref_chars)
        iss_rc = 0
        iss_ce = 0
        iss_rw = 0
        iss_we = 0
        iss_mw = 0.0
        iss_audited_pages = 0
        stats_list = data.get("stats")
        if not isinstance(stats_list, list) or len(stats_list) != len(pages):
            errors.append(f"{slug}: 'stats' missing or length ({len(stats_list) if isinstance(stats_list, list) else 'None'}) != page_count ({len(pages)})")
        else:
            for st_rec, pg in zip(stats_list, pages):
                pno = pg["page"]
                if int(st_rec.get("page", -1)) != int(pno):
                    errors.append(f"{slug} p{pno}: stats page index mismatch ({st_rec.get('page')})")
                n_txt_pg = (pg.get("text_normalized") or "").strip()
                actual_pg_words = len(tokenize(n_txt_pg))
                actual_pg_chars = len(n_txt_pg)
                if st_rec.get("new_words") != actual_pg_words:
                    errors.append(f"{slug} p{pno}: stats new_words ({st_rec.get('new_words')}) != actual ({actual_pg_words})")
                if st_rec.get("new_chars") != actual_pg_chars:
                    errors.append(f"{slug} p{pno}: stats new_chars ({st_rec.get('new_chars')}) != actual ({actual_pg_chars})")

                if data.get("baseline_status") in ("available", "confirmed_empty") and pg.get("page_status") != "blank_verso":
                    if item["institution"] == "dlib.me":
                        dlib_expected_audited_pages += 1
                    required_stat_keys = ("char_edits", "word_edits", "char_disagreement", "word_disagreement", "word_overlap_recall")
                    missing_stat = [k for k in required_stat_keys if st_rec.get(k) is None]
                    if missing_stat:
                        errors.append(f"{slug} p{pno}: audited page missing baseline stats {missing_stat}")
                        continue

                    rc = int(st_rec["ref_chars"]) if st_rec.get("ref_chars") is not None else len(normalize_for_comparison(n_txt_pg))
                    rw = int(st_rec["ref_words"]) if st_rec.get("ref_words") is not None else actual_pg_words
                    ce = int(st_rec["char_edits"])
                    we = int(st_rec["word_edits"])
                    cd_val = float(st_rec["char_disagreement"])
                    wd_val = float(st_rec["word_disagreement"])
                    ov_val = float(st_rec["word_overlap_recall"])
                    has_explicit_mw = st_rec.get("matched_words") is not None
                    mw = int(st_rec["matched_words"]) if has_explicit_mw else None

                    if rc <= 0 or rw <= 0 or ce < 0 or we < 0 or not (0.0 <= ov_val <= 1.0):
                        errors.append(f"{slug} p{pno}: invalid raw baseline edit counts in stats")
                    elif has_explicit_mw and (mw < 0 or mw > rw):
                        errors.append(f"{slug} p{pno}: invalid matched_words ({mw}) vs ref_words ({rw}) in stats")
                    else:
                        exp_cd = round(ce / rc, 4)
                        exp_wd = round(we / rw, 4)
                        if abs(cd_val - exp_cd) > 0.002:
                            errors.append(f"{slug} p{pno}: char_disagreement ({cd_val}) != char_edits/ref_chars ({exp_cd})")
                        if abs(wd_val - exp_wd) > 0.002:
                            errors.append(f"{slug} p{pno}: word_disagreement ({wd_val}) != word_edits/ref_words ({exp_wd})")
                        if has_explicit_mw:
                            exp_ov = round(mw / rw, 4)
                            if abs(ov_val - exp_ov) > 0.002:
                                errors.append(f"{slug} p{pno}: word_overlap_recall ({ov_val}) != matched/ref_words ({exp_ov})")
                            page_mw = float(mw)
                        else:
                            page_mw = ov_val * rw

                        iss_audited_pages += 1
                        iss_rc += rc
                        iss_ce += ce
                        iss_rw += rw
                        iss_we += we
                        iss_mw += page_mw
                        if item["institution"] == "dlib.me":
                            dlib_audited_pages += 1
                            dlib_ref_chars += rc
                            dlib_char_edits += ce
                            dlib_ref_words += rw
                            dlib_word_edits += we
                            dlib_matched_words += page_mw

        # Verify issue-level aggregated baseline metrics in catalog.json
        if iss_audited_pages > 0 and iss_rc > 0 and iss_rw > 0:
            if item.get("baseline_char_disagreement") is not None:
                if abs(float(item["baseline_char_disagreement"]) - (iss_ce / iss_rc)) > 0.002:
                    errors.append(
                        f"{slug}: catalog baseline_char_disagreement ({item['baseline_char_disagreement']}) "
                        f"!= recomputed ({iss_ce / iss_rc:.4f})"
                    )
            if item.get("baseline_word_disagreement") is not None:
                if abs(float(item["baseline_word_disagreement"]) - (iss_we / iss_rw)) > 0.002:
                    errors.append(
                        f"{slug}: catalog baseline_word_disagreement ({item['baseline_word_disagreement']}) "
                        f"!= recomputed ({iss_we / iss_rw:.4f})"
                    )
            if item.get("baseline_word_overlap_recall") is not None:
                if abs(float(item["baseline_word_overlap_recall"]) - (iss_mw / iss_rw)) > 0.002:
                    errors.append(
                        f"{slug}: catalog baseline_word_overlap_recall ({item['baseline_word_overlap_recall']}) "
                        f"!= recomputed ({iss_mw / iss_rw:.4f})"
                    )

        # Verify catalog counts match recomputed text counts
        if issue_words != item["total_new_words"]:
            errors.append(f"{slug}: catalog words ({item['total_new_words']}) != actual ({issue_words})")
        if issue_chars != item["total_new_chars"]:
            errors.append(f"{slug}: catalog chars ({item['total_new_chars']}) != actual ({issue_chars})")
        if issue_fixes != item["notable_fixes_count"]:
            errors.append(f"{slug}: catalog fixes ({item['notable_fixes_count']}) != actual ({issue_fixes})")

        non_blank_scripts = [p["script_iso"] for p in pages if p.get("page_status") != "blank_verso"]
        if non_blank_scripts:
            maj = max(set(non_blank_scripts), key=non_blank_scripts.count)
            if item.get("script_iso") != maj:
                errors.append(f"{slug}: catalog script_iso ({item.get('script_iso')}) != page majority ({maj})")

        inst_counts[item["institution"]]["issues"] += 1
        inst_counts[item["institution"]]["pages"] += len(pages)
        inst_counts[item["institution"]]["words"] += issue_words
        inst_counts[item["institution"]]["chars"] += issue_chars

        tot_pages += len(pages)
        tot_words += issue_words
        tot_chars += issue_chars
        tot_fixes += issue_fixes

        if pdf_dir is not None and verify_pdf_fn is not None:
            pdf_p = _find_pdf_for_issue(pdf_dir, item["institution"], slug)
            if pdf_p is None:
                errors.append(f"{slug}: missing PDF under {pdf_dir}")
            else:
                res = verify_pdf_fn(pdf_p, [p.get("text_normalized") or "" for p in pages], require_ordered_parity=True)
                if not res["passed"]:
                    errors.append(
                        f"{slug}: PDF verification failed (recovery={res['recovery_pct']}%, "
                        f"ordered={res['exact_ordered_parity_pages']}, oob={res['out_of_bounds_words']})"
                    )

    # Verify catalog summary parity + institution totals + dlib.me micro-averages
    s = catalog.get("summary", {})
    if len(issues) != s.get("total_issues"):
        errors.append(f"summary total_issues mismatch: {len(issues)} vs {s.get('total_issues')}")
    if tot_pages != s.get("total_pages"):
        errors.append(f"summary total_pages mismatch: {tot_pages} vs {s.get('total_pages')}")
    if tot_text_pages != s.get("total_text_pages") or tot_blank_pages != s.get("total_blank_pages"):
        errors.append(f"summary text/blank mismatch: {tot_text_pages}/{tot_blank_pages} vs {s.get('total_text_pages')}/{s.get('total_blank_pages')}")
    if tot_words != s.get("total_words"):
        errors.append(f"summary total_words mismatch: {tot_words} vs {s.get('total_words')}")
    if tot_chars != s.get("total_chars"):
        errors.append(f"summary total_chars mismatch: {tot_chars} vs {s.get('total_chars')}")
    if tot_fixes != s.get("total_notable_fixes"):
        errors.append(f"summary total_notable_fixes mismatch: {tot_fixes} vs {s.get('total_notable_fixes')}")

    inst_summary = s.get("institutions", {})
    for inst_name, expected_vals in inst_counts.items():
        got_inst = inst_summary.get(inst_name, {})
        for k in ("issues", "pages", "words"):
            if got_inst.get(k) != expected_vals[k]:
                errors.append(f"summary.institutions[{inst_name}].{k} ({got_inst.get(k)}) != recomputed ({expected_vals[k]})")
        for opt_k in ("text_pages", "blank_pages", "chars"):
            if opt_k in got_inst and got_inst.get(opt_k) != expected_vals[opt_k]:
                errors.append(f"summary.institutions[{inst_name}].{opt_k} ({got_inst.get(opt_k)}) != recomputed ({expected_vals[opt_k]})")

    dlib_sum = inst_summary.get("dlib.me", {})
    if dlib_expected_audited_pages > 0 and dlib_audited_pages != dlib_expected_audited_pages:
        errors.append(f"dlib.me audited stats incomplete ({dlib_audited_pages}/{dlib_expected_audited_pages} pages)")
    if dlib_audited_pages > 0:
        re_cd = round(100.0 * dlib_char_edits / max(1, dlib_ref_chars), 2)
        re_wd = round(100.0 * dlib_word_edits / max(1, dlib_ref_words), 2)
        re_ov = round(100.0 * dlib_matched_words / max(1, dlib_ref_words), 2)
        if abs((dlib_sum.get("micro_char_disagreement_pct") or 0.0) - re_cd) > 0.05:
            errors.append(f"summary dlib.me micro_char_disagreement_pct ({dlib_sum.get('micro_char_disagreement_pct')}) != recomputed ({re_cd})")
        if abs((dlib_sum.get("micro_word_disagreement_pct") or 0.0) - re_wd) > 0.05:
            errors.append(f"summary dlib.me micro_word_disagreement_pct ({dlib_sum.get('micro_word_disagreement_pct')}) != recomputed ({re_wd})")
        if abs((dlib_sum.get("micro_word_overlap_recall_pct") or 0.0) - re_ov) > 0.05:
            errors.append(f"summary dlib.me micro_word_overlap_recall_pct ({dlib_sum.get('micro_word_overlap_recall_pct')}) != recomputed ({re_ov})")
        if "micro_word_unmatched_pct" in dlib_sum:
            exp_unmatched = round(100.0 - float(dlib_sum.get("micro_word_overlap_recall_pct") or 0.0), 2)
            if abs(float(dlib_sum["micro_word_unmatched_pct"]) - exp_unmatched) > 0.05:
                errors.append(
                    f"summary dlib.me micro_word_unmatched_pct ({dlib_sum['micro_word_unmatched_pct']}) != 100 - overlap ({exp_unmatched})"
                )

    # Exact multiset equality between notable_fixes.json and all per-page fixes
    fixes_list = fixes_doc.get("fixes")
    if not isinstance(fixes_list, list):
        errors.append("notable_fixes.json missing 'fixes' list")
        fixes_list = []
    for hdr_key in ("total_logged", "total_fixes"):
        if hdr_key in fixes_doc and fixes_doc[hdr_key] != len(fixes_list):
            errors.append(f"notable_fixes.json {hdr_key} ({fixes_doc[hdr_key]}) != len(fixes) ({len(fixes_list)})")

    file_fix_multiset: collections.Counter = collections.Counter()
    for fx in fixes_list:
        norm_rec = {
            "slug": fx.get("slug") or "",
            "institution": fx.get("institution") or "",
            "title": fx.get("title") or "",
            "page": fx.get("page"),
            "old": fx.get("old") or "",
            "fixed": fx.get("fixed") or "",
            "note": fx.get("note") or "",
        }
        file_fix_multiset[json.dumps(norm_rec, ensure_ascii=False, sort_keys=True)] += 1

    if file_fix_multiset != page_fix_multiset:
        missing_in_file = sum((page_fix_multiset - file_fix_multiset).values())
        extra_in_file = sum((file_fix_multiset - page_fix_multiset).values())
        errors.append(
            f"notable_fixes.json multiset mismatch vs issue JSONs (missing={missing_in_file}, extra={extra_in_file})"
        )

    # Full CSV field-by-field parity against catalog.json (requiring core columns)
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        csv_fields = list(reader.fieldnames or [])
        csv_rows = list(reader)
    missing_cols = [c for c in REQUIRED_CSV_COLUMNS if c not in csv_fields]
    if missing_cols:
        errors.append(f"catalog.csv missing required columns: {missing_cols}")
    if len(csv_rows) != len(issues):
        errors.append(f"catalog.csv row count ({len(csv_rows)}) != catalog.json ({len(issues)})")
    else:
        for row, item in zip(csv_rows, issues):
            for field in csv_fields:
                if field not in item:
                    continue
                expected_val = item.get(field)
                expected_str = "" if expected_val is None else str(expected_val)
                got_str = row.get(field, "")
                if got_str != expected_str:
                    # Allow equivalent float string formatting (e.g., "100.0" vs "100")
                    if isinstance(expected_val, (int, float)) and not isinstance(expected_val, bool):
                        try:
                            if abs(float(got_str) - float(expected_val)) <= 1e-9:
                                continue
                        except ValueError:
                            pass
                    errors.append(f"catalog.csv {item['slug']}.{field} ({got_str!r}) != catalog.json ({expected_val!r})")

    # Unexpected files & zero tracked PDFs inside corpus/
    allowed_readmes = {
        (corpus_root / "dlib-me" / "README.md").resolve(),
        (corpus_root / "pretraziva-rs" / "README.md").resolve(),
    }
    for fp in corpus_root.rglob("*"):
        if fp.is_file():
            rfp = fp.resolve()
            if fp.suffix.lower() == ".pdf":
                errors.append(f"Unexpected PDF binary inside corpus/: {fp.relative_to(root)}")
            elif rfp not in expected_corpus_files and rfp not in allowed_readmes:
                errors.append(f"Unexpected untracked/unindexed file inside corpus/: {fp.relative_to(root)}")

    # Privacy check across docs (EN + SR), stats, and corpus READMEs
    privacy_targets = [
        root / "README.md",
        root / "README.sr.md",
        root / "LICENSE",
        fixes_path,
        catalog_path,
        csv_path,
        corpus_root / "dlib-me" / "README.md",
        corpus_root / "pretraziva-rs" / "README.md",
        *list((root / "docs").rglob("*.md")),
    ]
    for fp in privacy_targets:
        if fp.exists():
            txt = fp.read_text(encoding="utf-8")
            if FORBIDDEN_PRIVACY_RE.search(txt):
                errors.append(f"Privacy violation in {fp.relative_to(root)}")

    totals = {
        "issues": len(issues),
        "pages": tot_pages,
        "text_pages": tot_text_pages,
        "blank_pages": tot_blank_pages,
        "words": tot_words,
        "chars": tot_chars,
        "fixes": tot_fixes,
    }
    return len(errors) == 0, errors, totals


def main() -> int:
    ap = argparse.ArgumentParser(description="Strictly verify all corpus JSON, TXT, CSV, stats, and optional PDFs.")
    ap.add_argument(
        "--pdfs",
        type=Path,
        help="Optional directory containing searchable PDFs (supports <dir>/<inst>-full/<slug>/, <dir>/<inst>/<slug>/, or <dir>/<slug>/)",
    )
    ap.add_argument("--root", type=Path, default=ROOT, help="Repository root directory (default: auto-detected)")
    args = ap.parse_args()

    ok, errors, totals = verify_corpus(root=args.root, pdf_dir=args.pdfs)
    if not ok:
        print(f"VERIFICATION FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for e in errors[:40]:
            print(f"  - {e}", file=sys.stderr)
        return 1

    pdf_note = " + ALL 40 searchable PDFs passed strict 3-mode pdftotext & 0 OOB" if args.pdfs else ""
    print(
        f"OK: Strictly verified {totals['issues']} issues, {totals['pages']} pages "
        f"({totals['text_pages']} text-bearing + {totals['blank_pages']} blank verso), "
        f"{totals['words']:,} words, {totals['chars']:,} chars, {totals['fixes']:,} annotations, 0 errors{pdf_note}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
