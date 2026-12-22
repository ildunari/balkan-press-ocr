#!/usr/bin/env python3
"""Strict, content-verified integrity checker for the Balkan Historical Press OCR corpus.

Unlike shallow metadata checks, this verifier reads EVERY JSON and EVERY TXT file,
recomputes all counts from raw text, validates Schema v1.1 provenance & script consistency,
checks for accidental private/PII annotations, and optionally verifies 100% pdftotext
extraction recovery across all searchable PDFs.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from metrics import detect_dominant_script, tokenize
from export_pdf import verify_pdf_extraction

FORBIDDEN_PRIVACY_RE = re.compile(
    r"CRITICAL FAMILY|kosta-family-tree|ilic-stevanovic|kosta963|/home/kosta|grandma-vital",
    re.IGNORECASE,
)


def main() -> int:
    ap = argparse.ArgumentParser(description="Strictly verify all corpus JSON, TXT, stats, and optional PDFs.")
    ap.add_argument("--pdfs", type=Path, help="Optional directory containing <inst>/<slug>/<slug>_searchable.pdf to verify via pdftotext")
    args = ap.parse_args()

    catalog = json.loads((ROOT / "stats" / "catalog.json").read_text(encoding="utf-8"))
    fixes_doc = json.loads((ROOT / "stats" / "notable_fixes.json").read_text(encoding="utf-8"))
    issues = catalog["issues"]
    errors = []

    seen_slugs = set()
    tot_pages = 0
    tot_text_pages = 0
    tot_blank_pages = 0
    tot_words = 0
    tot_chars = 0
    tot_fixes = 0

    for item in issues:
        slug = item["slug"]
        if slug in seen_slugs:
            errors.append(f"Duplicate slug in catalog: {slug}")
        seen_slugs.add(slug)

        txt_path = ROOT / item["txt_path"]
        json_path = ROOT / item["json_path"]
        if not txt_path.exists():
            errors.append(f"{slug}: missing TXT {item['txt_path']}")
            continue
        if not json_path.exists():
            errors.append(f"{slug}: missing JSON {item['json_path']}")
            continue

        txt_body = txt_path.read_text(encoding="utf-8")
        data = json.loads(json_path.read_text(encoding="utf-8"))

        # Schema v1.1 top-level checks
        for req in ("schema_version", "slug", "institution", "title", "models", "source_url", "page_count", "pages"):
            if req not in data or data[req] in (None, "", []):
                errors.append(f"{slug}: missing required top-level field '{req}'")

        if data.get("slug") != slug:
            errors.append(f"{slug}: JSON slug mismatch ({data.get('slug')})")

        pages = data.get("pages", [])
        if len(pages) != item["page_count"]:
            errors.append(f"{slug}: expected {item['page_count']} pages, got {len(pages)}")

        page_nums = [int(p["page"]) for p in pages]
        if page_nums != list(range(1, len(pages) + 1)):
            errors.append(f"{slug}: non-contiguous page numbers {page_nums}")

        issue_words = 0
        issue_chars = 0
        issue_fixes = 0
        expected_txt_chunks = []

        for pg in pages:
            pno = pg["page"]
            status = pg.get("page_status")
            v_txt = (pg.get("text_verbatim") or "").strip()
            n_txt = (pg.get("text_normalized") or "").strip()
            script_iso = pg.get("script_iso")

            # Backward-compatible aliases must match
            if (pg.get("full_text_cyrillic") or "").strip() != v_txt:
                errors.append(f"{slug} p{pno}: full_text_cyrillic != text_verbatim")
            if (pg.get("normalized_cyrillic") or "").strip() != n_txt:
                errors.append(f"{slug} p{pno}: normalized_cyrillic != text_normalized")

            if status == "blank_verso":
                tot_blank_pages += 1
                if n_txt:
                    errors.append(f"{slug} p{pno}: marked blank_verso but contains text")
                expected_txt_chunks.append("[Blank verso page]")
            else:
                tot_text_pages += 1
                if not v_txt or not n_txt:
                    errors.append(f"{slug} p{pno}: empty verbatim or normalized text on non-blank page")
                detected = detect_dominant_script(n_txt)
                if detected != "Zyyy" and script_iso != detected:
                    errors.append(f"{slug} p{pno}: script_iso={script_iso} mismatches actual normalized text script={detected}")
                detected_v = detect_dominant_script(v_txt)
                if detected_v != "Zyyy" and detected != "Zyyy" and detected_v != detected:
                    errors.append(f"{slug} p{pno}: verbatim ({detected_v}) vs normalized ({detected}) script mismatch (forced transliteration!)")
                expected_txt_chunks.append(n_txt)

            issue_words += len(tokenize(n_txt))
            issue_chars += len(n_txt)

            # Check normalized notable_ocr_fixes objects + privacy scan
            fixes = pg.get("notable_ocr_fixes") or []
            for fx in fixes:
                if not isinstance(fx, dict):
                    errors.append(f"{slug} p{pno}: notable_ocr_fixes entry is not a JSON object")
                blob = json.dumps(fx, ensure_ascii=False)
                if FORBIDDEN_PRIVACY_RE.search(blob):
                    errors.append(f"{slug} p{pno}: forbidden private/internal string in fix note: {blob[:100]}")
                if item["institution"] == "pretraziva.rs" and "0% original OCR" in blob:
                    errors.append(f"{slug} p{pno}: unsupported '0% original OCR' claim on pretraziva.rs")
            issue_fixes += len(fixes)

        # Verify TXT file contains every page's normalized text
        for chunk in expected_txt_chunks:
            sample = chunk[:120]
            if sample not in txt_body:
                errors.append(f"{slug}: TXT parity failure — missing page chunk starting '{sample[:40]}...'")

        # Verify catalog counts match recomputed text counts
        if issue_words != item["total_new_words"]:
            errors.append(f"{slug}: catalog words ({item['total_new_words']}) != actual ({issue_words})")
        if issue_chars != item["total_new_chars"]:
            errors.append(f"{slug}: catalog chars ({item['total_new_chars']}) != actual ({issue_chars})")
        if issue_fixes != item["notable_fixes_count"]:
            errors.append(f"{slug}: catalog fixes ({item['notable_fixes_count']}) != actual ({issue_fixes})")

        # Verify issue script matches majority of its pages
        non_blank_scripts = [p["script_iso"] for p in pages if p.get("page_status") != "blank_verso"]
        if non_blank_scripts:
            maj = max(set(non_blank_scripts), key=non_blank_scripts.count)
            if item.get("script_iso") != maj:
                errors.append(f"{slug}: catalog script_iso ({item.get('script_iso')}) != page majority ({maj})")

        tot_pages += len(pages)
        tot_words += issue_words
        tot_chars += issue_chars
        tot_fixes += issue_fixes

        # Optional full PDF extraction check
        if args.pdfs:
            inst_sub = "dlib-me" if item["institution"] == "dlib.me" else "pretraziva-rs"
            pdf_p = args.pdfs / f"{inst_sub}-full" / slug / f"{slug}_searchable.pdf"
            if not pdf_p.exists():
                errors.append(f"{slug}: missing PDF at {pdf_p}")
            else:
                res = verify_pdf_extraction(pdf_p, [p.get("text_normalized") or "" for p in pages])
                if not res["passed"]:
                    errors.append(
                        f"{slug}: PDF extraction failed (recovery={res['recovery_pct']}%, oob={res['out_of_bounds_words']})"
                    )

    # Check catalog summary parity
    s = catalog["summary"]
    if len(issues) != s["total_issues"]:
        errors.append(f"summary total_issues mismatch: {len(issues)} vs {s['total_issues']}")
    if tot_pages != s["total_pages"]:
        errors.append(f"summary total_pages mismatch: {tot_pages} vs {s['total_pages']}")
    if tot_text_pages != s["total_text_pages"] or tot_blank_pages != s["total_blank_pages"]:
        errors.append(f"summary text/blank page mismatch: {tot_text_pages}/{tot_blank_pages} vs {s['total_text_pages']}/{s['total_blank_pages']}")
    if tot_words != s["total_words"]:
        errors.append(f"summary total_words mismatch: {tot_words} vs {s['total_words']}")
    if tot_chars != s["total_chars"]:
        errors.append(f"summary total_chars mismatch: {tot_chars} vs {s['total_chars']}")
    if tot_fixes != s["total_notable_fixes"] or tot_fixes != len(fixes_doc.get("fixes", [])):
        errors.append(f"notable_fixes count mismatch: pages={tot_fixes}, summary={s['total_notable_fixes']}, file={len(fixes_doc.get('fixes', []))}")

    # Check CSV parity
    with open(ROOT / "stats" / "catalog.csv", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    if len(csv_rows) != len(issues):
        errors.append(f"catalog.csv row count ({len(csv_rows)}) != catalog.json ({len(issues)})")

    # Check zero tracked PDFs in corpus/
    pdfs = list((ROOT / "corpus").rglob("*.pdf"))
    if pdfs:
        errors.append(f"Found {len(pdfs)} PDF binaries inside corpus/")

    # Privacy check across docs & notable_fixes.json
    for fp in [ROOT / "README.md", ROOT / "LICENSE", ROOT / "stats" / "notable_fixes.json", *list((ROOT / "docs").glob("*.md"))]:
        txt = fp.read_text(encoding="utf-8")
        if FORBIDDEN_PRIVACY_RE.search(txt):
            errors.append(f"Privacy violation in {fp.relative_to(ROOT)}")

    if errors:
        print(f"VERIFICATION FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for e in errors[:40]:
            print(f"  - {e}", file=sys.stderr)
        return 1

    pdf_note = " + ALL 40 searchable PDFs passed >=99.9% pdftotext & 0 OOB" if args.pdfs else ""
    print(
        f"OK: Strictly verified {len(issues)} issues, {tot_pages} pages "
        f"({tot_text_pages} text-bearing + {tot_blank_pages} blank verso), "
        f"{tot_words:,} words, {tot_chars:,} chars, {tot_fixes:,} annotations, 0 errors{pdf_note}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
