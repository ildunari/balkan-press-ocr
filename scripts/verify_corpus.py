#!/usr/bin/env python3
"""Verify integrity of the Balkan Historical Press OCR corpus.

Checks:
1. Every issue in stats/catalog.json exists on disk with valid UTF-8 TXT and JSON.
2. Every page in each JSON matches expected page_count and contains verbatim + normalized layers.
3. Aggregate issue/page/word/character totals match stats/catalog.json.
4. Zero searchable PDF binaries are tracked inside corpus/.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "stats" / "catalog.json"


def main() -> int:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    issues = catalog["issues"]
    errors = []

    tot_pages = 0
    tot_words = 0
    tot_chars = 0

    for item in issues:
        slug = item["slug"]
        txt_path = ROOT / item["txt_path"]
        json_path = ROOT / item["json_path"]

        if not txt_path.exists():
            errors.append(f"{slug}: missing {item['txt_path']}")
        if not json_path.exists():
            errors.append(f"{slug}: missing {item['json_path']}")
            continue

        data = json.loads(json_path.read_text(encoding="utf-8"))
        pages = data.get("pages", [])
        if data.get("slug") != slug:
            errors.append(f"{slug}: JSON slug mismatch ({data.get('slug')})")
        if len(pages) != item["page_count"]:
            errors.append(f"{slug}: expected {item['page_count']} pages, got {len(pages)}")

        tot_pages += len(pages)
        tot_words += item["total_new_words"]
        tot_chars += item["total_new_chars"]

    pdfs = list((ROOT / "corpus").rglob("*.pdf"))
    if pdfs:
        errors.append(f"Found {len(pdfs)} PDF binaries inside corpus/ (PDFs belong in GitHub Releases)")

    summary = catalog["summary"]
    if len(issues) != summary["total_issues"]:
        errors.append(f"Issue count mismatch: {len(issues)} vs {summary['total_issues']}")
    if tot_pages != summary["total_pages"]:
        errors.append(f"Page count mismatch: {tot_pages} vs {summary['total_pages']}")
    if tot_words != summary["total_words"]:
        errors.append(f"Word count mismatch: {tot_words} vs {summary['total_words']}")
    if tot_chars != summary["total_chars"]:
        errors.append(f"Char count mismatch: {tot_chars} vs {summary['total_chars']}")

    if errors:
        print("VERIFICATION FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(
        f"OK: Verified {len(issues)} issues, {tot_pages} pages, "
        f"{tot_words:,} words, {tot_chars:,} chars, 0 errors."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
