"""Adversarial tampering tests ensuring `verify_corpus.py` rejects every corruption vector."""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from metrics import tokenize
from verify_corpus import verify_corpus


def _build_valid_mini_corpus(base: Path) -> Path:
    """Create a minimal valid 1-issue (2-page: 1 text + 1 blank verso) corpus for fast tamper testing."""
    slug = "test-1900-01-01"
    issue_dir = base / "corpus" / "dlib-me" / slug
    issue_dir.mkdir(parents=True)
    (base / "stats").mkdir()
    (base / "docs").mkdir()
    (base / "README.md").write_text("# Test Corpus\n", encoding="utf-8")
    (base / "LICENSE").write_text("CC0\n", encoding="utf-8")

    p1_text = (
        "Цетиње, 1. јануара 1900. године. Глас Црногорца објављује прокламацију "
        "грађанима Подгорице, Никшића, Бара и Котора поводом нове године и рада скупштине "
        "у присуству министара, судија, учитеља и представника општина широм Црне Горе."
    )
    w1 = len(tokenize(p1_text))
    c1 = len(p1_text)
    fix = {"old": "Цетињс", "fixed": "Цетиње", "note": "Fixed city name"}

    issue_doc = {
        "schema_version": "1.1",
        "slug": slug,
        "institution": "dlib.me",
        "title": "Test Paper (1900)",
        "models": ["Gemini Helium High"],
        "source_url": "https://www.dlib.me/fajlovi/test.pdf",
        "baseline_status": "available",
        "page_count": 2,
        "pages": [
            {
                "page": 1,
                "page_status": "text",
                "model": "Gemini Helium High",
                "script_iso": "Cyrl",
                "text_verbatim": p1_text,
                "text_normalized": p1_text,
                "full_text_cyrillic": p1_text,
                "normalized_cyrillic": p1_text,
                "notable_ocr_fixes": [fix],
            },
            {
                "page": 2,
                "page_status": "blank_verso",
                "model": "Gemini Helium High",
                "script_iso": "Zyyy",
                "text_verbatim": "",
                "text_normalized": "",
                "full_text_cyrillic": "",
                "normalized_cyrillic": "",
                "notable_ocr_fixes": [],
            },
        ],
        "stats": [
            {
                "page": 1,
                "new_words": w1,
                "new_chars": c1,
                "ref_chars": 200,
                "char_edits": 40,
                "char_disagreement": 0.20,
                "ref_words": w1,
                "word_edits": 5,
                "word_disagreement": round(5 / w1, 4),
                "matched_words": w1 - 5,
                "word_overlap_recall": round((w1 - 5) / w1, 4),
            },
            {"page": 2, "new_words": 0, "new_chars": 0},
        ],
    }
    (issue_dir / f"{slug}_ocr.json").write_text(json.dumps(issue_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_content = (
        f"# Test Paper\n\n"
        f"==================== PAGE 1 / 2 ====================\n{p1_text}\n\n"
        f"==================== PAGE 2 / 2 ====================\n[Blank verso page]\n"
    )
    (issue_dir / f"{slug}_full_text.txt").write_text(txt_content, encoding="utf-8")

    catalog = {
        "issues": [
            {
                "slug": slug,
                "institution": "dlib.me",
                "title": "Test Paper (1900)",
                "script_iso": "Cyrl",
                "baseline_status": "available",
                "page_count": 2,
                "total_new_words": w1,
                "total_new_chars": c1,
                "notable_fixes_count": 1,
                "txt_path": f"corpus/dlib-me/{slug}/{slug}_full_text.txt",
                "json_path": f"corpus/dlib-me/{slug}/{slug}_ocr.json",
            }
        ],
        "summary": {
            "total_issues": 1,
            "total_pages": 2,
            "total_text_pages": 1,
            "total_blank_pages": 1,
            "total_words": w1,
            "total_chars": c1,
            "total_notable_fixes": 1,
            "institutions": {
                "dlib.me": {
                    "issues": 1,
                    "pages": 2,
                    "words": w1,
                    "micro_char_disagreement_pct": 20.0,
                    "micro_word_disagreement_pct": round(100.0 * 5 / w1, 2),
                    "micro_word_overlap_recall_pct": round(100.0 * (w1 - 5) / w1, 2),
                }
            },
        },
    }
    (base / "stats" / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(base / "stats" / "catalog.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(catalog["issues"][0].keys()))
        w.writeheader()
        w.writerow(catalog["issues"][0])

    fixes_doc = {
        "total_fixes": 1,
        "fixes": [{"slug": slug, "institution": "dlib.me", "title": "Test Paper (1900)", "page": 1, **fix}],
    }
    (base / "stats" / "notable_fixes.json").write_text(json.dumps(fixes_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


def test_real_corpus_passes():
    ok, errors, totals = verify_corpus(ROOT)
    assert ok, f"Real corpus failed: {errors}"
    assert totals["issues"] == 40
    assert totals["pages"] == 312


def test_mini_corpus_baseline_valid(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    ok, errors, _ = verify_corpus(base)
    assert ok, errors


def test_catches_txt_tail_truncation(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    tp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_full_text.txt"
    s = tp.read_text(encoding="utf-8")
    parts = re.split(r"(={20} PAGE \d+ / \d+ ={20}\n)", s)
    parts[2] = parts[2][:130] + "\n"
    tp.write_text("".join(parts), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("exact TXT mismatch" in e for e in errors)


def test_catches_reversed_verbatim(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    jp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_ocr.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    rev = " ".join(reversed(d["pages"][0]["text_verbatim"].split()))
    d["pages"][0]["text_verbatim"] = d["pages"][0]["full_text_cyrillic"] = rev
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("scrambled" in e for e in errors)


def test_catches_invalid_schema_version_and_status_and_missing_model(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    jp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_ocr.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    d["schema_version"] = "77"
    d["pages"][0]["page_status"] = "failed"
    d["pages"][0]["model"] = ""
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("schema_version" in e for e in errors)
    assert any("page_status" in e for e in errors)
    assert any("model" in e for e in errors)


def test_catches_text_in_blank_verso(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    jp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_ocr.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    d["pages"][1]["text_verbatim"] = d["pages"][1]["full_text_cyrillic"] = "Injected"
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("blank_verso" in e for e in errors)


def test_catches_falsified_stats_and_headline_overlap(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    jp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_ocr.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    d["stats"][0]["char_disagreement"] = 0.0
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    cp = base / "stats/catalog.json"
    c = json.loads(cp.read_text(encoding="utf-8"))
    c["summary"]["institutions"]["dlib.me"]["micro_word_overlap_recall_pct"] = 99.9
    cp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("char_disagreement" in e for e in errors)
    assert any("micro_word_overlap_recall_pct" in e for e in errors)


def test_catches_annotation_multiset_swap_and_privacy_leak(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    fp = base / "stats/notable_fixes.json"
    fd = json.loads(fp.read_text(encoding="utf-8"))
    fd["fixes"][0]["note"] = "Verified surname hit: secret"
    fp.write_text(json.dumps(fd, ensure_ascii=False), encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("multiset mismatch" in e for e in errors)
    assert any("Privacy violation" in e for e in errors)


def test_catches_csv_field_tampering_and_unexpected_file(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    csv_p = base / "stats/catalog.csv"
    txt = csv_p.read_text(encoding="utf-8").replace("Cyrl", "Latn")
    csv_p.write_text(txt, encoding="utf-8")
    (base / "corpus/dlib-me/stray.txt").write_text("stray", encoding="utf-8")
    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("catalog.csv" in e for e in errors)
    assert any("Unexpected" in e for e in errors)


def test_catches_real_schema_stats_tampering_missing_edits_and_inst_chars(tmp_path: Path):
    """Real corpus JSONs omit ref_words/ref_chars/matched_words; verifier must still catch stats & institution char tampering."""
    base = _build_valid_mini_corpus(tmp_path)
    jp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_ocr.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    # Strip ref_chars / ref_words / matched_words to match real corpus schema
    for k in ("ref_chars", "ref_words", "matched_words"):
        d["stats"][0].pop(k, None)
    # Tamper char_disagreement without ref_chars present
    d["stats"][0]["char_disagreement"] = 0.01
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    cp = base / "stats/catalog.json"
    c = json.loads(cp.read_text(encoding="utf-8"))
    c["summary"]["institutions"]["dlib.me"]["chars"] = 999999
    cp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("char_disagreement" in e for e in errors)
    assert any("institutions[dlib.me].chars" in e for e in errors)

    # Deleting char_edits on an audited page must NOT bypass the check
    d["stats"][0]["char_edits"] = None
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok2, errors2, _ = verify_corpus(base)
    assert not ok2
    assert any("missing baseline stats" in e for e in errors2)


def test_catches_txt_header_denom_duplicate_header_csv_drop_and_readme_privacy(tmp_path: Path):
    base = _build_valid_mini_corpus(tmp_path)
    # Tamper TXT denominator 'PAGE 1 / 99'
    tp = base / "corpus/dlib-me/test-1900-01-01/test-1900-01-01_full_text.txt"
    tp.write_text(tp.read_text(encoding="utf-8").replace("PAGE 1 / 2", "PAGE 1 / 99"), encoding="utf-8")

    # Drop required column from catalog.csv
    csv_p = base / "stats/catalog.csv"
    csv_p.write_text("slug\ntest-1900-01-01\n", encoding="utf-8")

    # Tamper notable_fixes.json header count
    fp = base / "stats/notable_fixes.json"
    fd = json.loads(fp.read_text(encoding="utf-8"))
    fd["total_fixes"] = 999
    fp.write_text(json.dumps(fd, ensure_ascii=False), encoding="utf-8")

    # Inject privacy leak into corpus/dlib-me/README.md
    (base / "corpus/dlib-me/README.md").write_text("Leaked path /home/kosta/secret\n", encoding="utf-8")

    ok, errors, _ = verify_corpus(base)
    assert not ok
    assert any("header denominator" in e for e in errors)
    assert any("missing required columns" in e for e in errors)
    assert any("total_fixes" in e for e in errors)
    assert any("Privacy violation in corpus/dlib-me/README.md" in e for e in errors)
