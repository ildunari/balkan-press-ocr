"""Regression tests for metrics, triage, QA evaluation, batch OCR runner, and cost model."""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from estimate_cost import build_cost_report, compute_cost, hybrid_page_cost
from geometry import load_alto_geometry
from metrics import (
    compare_baseline_to_reference,
    compute_search_gain,
    extract_proper_name_candidates,
    normalize_for_comparison,
)
from qa_eval import create_stratified_sample, evaluate_ground_truth
from run_batch_ocr import (
    build_report,
    collect_responses,
    compute_usage_cost,
    init_checkpoint_db,
    plan_requests,
    resume_failed_or_ambiguous,
    submit_batch,
    validate_response_payload,
)
from triage_pages import apply_budget, build_lexicon_and_trigrams, score_page


# --- metrics.py ---

def test_metrics_punctuation_only_zero_error():
    res = compare_baseline_to_reference("!", "!")
    assert res["char_edits"] == 0
    assert res["char_disagreement"] == 0.0
    assert res["ref_words"] == 0
    assert res["word_disagreement"] is None


def test_metrics_preserves_hyphen_across_paragraph_boundary():
    # Within-line hyphen is joined; across blank line (paragraph boundary) is NOT stripped
    assert normalize_for_comparison("Бео-\nград") == "београд"
    assert "-" in normalize_for_comparison("Чланак-\n\nДруги пасус")


def test_search_gain_proper_name_recall():
    base = ["У граду је боравио књаз Пикола и министар."]
    ref = ["У граду је боравио књаз Никола и министар Вукотић."]
    sg = compute_search_gain(base, ref)
    assert sg["reference_name_occurrences"] == 2
    assert sg["baseline_findable_occurrences"] == 0
    assert sg["missed_in_baseline_occurrences"] == 2


# --- triage_pages.py ---

def test_triage_separates_clean_and_garbled_and_respects_budget():
    clean_corpus = [
        "Цетиње Глас Црногорца објављује указ министарства унутрашњих дјела грађанима Подгорице и Никшића.",
        "Београдске новине доносе вијести из Србије, Црне Горе и Европе за јануар и фебруар.",
    ]
    lex, tri, tot = build_lexicon_and_trigrams(clean_corpus)

    good = score_page("good_p1", clean_corpus[0], lexicon=lex, trigrams=tri, trigram_total=tot)
    bad = score_page(
        "bad_p2",
        "x9z q1w #@$% ф3к ш8ж b7n р р р т г х %^&*! zzzqvx kqwmnp",
        lexicon=lex,
        trigrams=tri,
        trigram_total=tot,
    )
    assert good["score"] < 20.0
    assert good["route"] == "keep_classical"
    assert bad["score"] >= 40.0
    assert bad["route"] in ("helium_batch", "helium_plus_review")

    budgeted = apply_budget([good, bad], budget_pages=1)
    selected = [r["page_id"] for r in budgeted if r["selected_in_budget"]]
    assert selected == ["bad_p2"]


def test_triage_uses_alto_wc_signal():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="100" HEIGHT="35" CONTENT="Београд" WC="0.20"/>
    <String ID="S2" HPOS="120" VPOS="10" WIDTH="100" HEIGHT="35" CONTENT="новине" WC="0.30"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    geom = load_alto_geometry(xml)
    rec = score_page("alto_p1", "Београд новине", geometry=geom)
    assert rec["signals"]["low_alto_wc_rate"] == 1.0
    assert any("low_alto_wc" in r for r in rec["reasons"])


# --- qa_eval.py ---

def test_qa_sampler_deterministic_and_blind():
    m1, w1 = create_stratified_sample(ROOT / "stats" / "catalog.json", segments_per_issue=2, seed=42)
    m2, w2 = create_stratified_sample(ROOT / "stats" / "catalog.json", segments_per_issue=2, seed=42)
    assert m1 == m2
    assert m1["total_segments"] == 80
    assert m1["double_key_segments"] == 20
    # Strictly blind: no OCR transcript text in keyer worksheet
    blob = json.dumps(w1, ensure_ascii=False)
    assert "text_verbatim" not in blob and "text_normalized" not in blob


def test_qa_evaluator_paired_bootstrap_cis():
    recs = [
        {
            "segment_id": f"iss{i}_s1",
            "slug": f"iss{i}",
            "ground_truth": "Књаз Никола у Цетињу 1903. године",
            "hypothesis": "Књаз Никола у Цетињу 1903. године",
            "baseline": "Књаз Пикола у Цстнњу 1908. г0дине",
            "ground_truth_entities": ["Никола", "Цетињу", "1903"],
        }
        for i in range(6)
    ]
    rep = evaluate_ground_truth(recs, bootstrap_resamples=500, seed=7)
    assert rep["hypothesis"]["micro_cer"] == 0.0
    assert rep["hypothesis"]["entity_recall"] == 1.0
    assert rep["baseline"]["micro_cer"] > 0.1
    assert rep["paired_reduction_ci95"]["cer_reduction_baseline_minus_hyp"][0] > 0.0


# --- run_batch_ocr.py ---

def test_batch_ocr_state_machine_offline(tmp_path: Path):
    img1 = tmp_path / "c1.bin"
    img2 = tmp_path / "c2.bin"
    img1.write_bytes(b"fake-image-1")
    img2.write_bytes(b"fake-image-2")

    conn = init_checkpoint_db(tmp_path / "state.db")
    manifest = [
        {"region_id": "P1_B1", "image_path": str(img1), "expected_script": "Cyrl"},
        {"region_id": "P1_B2", "image_path": str(img2), "expected_script": "Cyrl"},
    ]
    p1 = plan_requests(conn, manifest, model="gemini-helium")
    assert p1 == {"inserted": 2, "skipped_existing": 0}
    # Idempotent re-plan inserts 0
    assert plan_requests(conn, manifest, model="gemini-helium") == {"inserted": 0, "skipped_existing": 2}

    # Budget cap prevents accidental overspend
    with pytest.raises(ValueError, match="exceeds --max-usd"):
        submit_batch(conn, max_usd=0.0001, dry_run=False, mock_job_id="job_tiny")

    sub = submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="job_1")
    assert sub["submitted"] == 2

    rows = conn.execute("SELECT request_key, region_id FROM requests ORDER BY region_id").fetchall()
    k1, k2 = rows[0]["request_key"], rows[1]["request_key"]

    # Collect OUT OF ORDER, with 1 valid + 1 invalid (script mismatch) + 1 duplicate
    col = collect_responses(
        conn,
        [
            {
                "request_key": k2,
                "finish_reason": "STOP",
                "response_json": {
                    "region_id": "P1_B2",
                    "script_iso": "Cyrl",
                    "completeness": "complete",
                    "lines": ["Wrong Latin text here instead of Cyrillic"],
                },
                "usageMetadata": None,  # missing usage must be flagged!
            },
            {
                "request_key": k1,
                "finish_reason": "STOP",
                "response_json": {
                    "region_id": "P1_B1",
                    "script_iso": "Cyrl",
                    "completeness": "complete",
                    "lines": ["Глас Црногорца, Цетиње"],
                },
                "usageMetadata": {
                    "promptTokenCount": 5000,
                    "cachedContentTokenCount": 1000,
                    "candidatesTokenCount": 1500,
                    "thoughtsTokenCount": 500,
                },
            },
            {"request_key": k1, "response_json": {}},  # duplicate ignored
        ],
    )
    assert col == {"collected_ok": 1, "collected_invalid": 1, "duplicate_ignored": 1, "unknown_key": 0}

    rep = build_report(conn)
    assert rep["status_counts"] == {"validated": 1, "failed_validation": 1}
    assert rep["responses_missing_usage_metadata"] == 1
    assert rep["recorded_cost_usd"] > 0.0

    # Resume requeues only failed_validation
    res = resume_failed_or_ambiguous(conn)
    assert res["requeued_failed"] == 1

    # Guard against double-billing if a crash leaves rows in 'submitting'
    conn.execute("UPDATE requests SET status = 'submitting' WHERE request_key = ?", (k2,))
    conn.commit()
    with pytest.raises(RuntimeError, match="ambiguous 'submitting' state"):
        submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="job_dup")
    conn.close()


# --- estimate_cost.py ---

def test_estimate_cost_validation_and_receipts():
    rep = build_cost_report(pages=10_000, escalation_pct=10.0)
    assert rep["observed_agentic_run_usd"]["all_ocr_workers_328_pages"] == 98.86
    assert rep["ubsm_2014_392323_pages_planning_usd"]["hybrid_10pct_helium_1pct_neon"] > 2000.0

    with pytest.raises(ValueError):
        build_cost_report(pages=-100)
    with pytest.raises(ValueError):
        build_cost_report(pages=100, escalation_pct=math.nan)
    with pytest.raises(ValueError):
        hybrid_page_cost(helium_escalation_rate=1.5)
    with pytest.raises(ValueError):
        compute_cost("gemini-helium", math.nan, 0, 0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_cost("gemini-helium", math.inf, 0, 0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        build_cost_report(pages=True)  # type: ignore[arg-type]


def test_metrics_crlf_hyphen_indented_sentence_and_search_gain_validation():
    assert normalize_for_comparison("Бео-\r\nград") == "београд"
    assert "-" in normalize_for_comparison("Чланак-\r\n\r\nДруги пасус")
    # Indented line-start capitalized token is excluded as sentence-initial
    cands = extract_proper_name_candidates("Прва реченица.\n    Наслов у граду Београд.")
    assert "наслов" not in cands
    assert cands["београд"] == 1
    with pytest.raises(ValueError, match="length mismatch"):
        compute_search_gain(["a"], ["a", "b"])
    empty_sg = compute_search_gain(["само мала слова"], ["само мала слова"])
    assert empty_sg["baseline_findability_pct"] is None


def test_triage_symbol_only_garbage_param_validation_and_cli_skips_mets(tmp_path: Path):
    sym = score_page("sym_p1", "###@@@$$$%%%^^^&&&***!!!")
    assert sym["route"] in ("helium_batch", "helium_plus_review")
    assert "symbol_only_ocr_output" in sym["reasons"]

    with pytest.raises(ValueError):
        score_page("p", "текст", audit_sample_rate=math.nan)
    with pytest.raises(ValueError):
        score_page("p", "текст", helium_cost_per_page=-0.01)

    # CLI skips non-ALTO mets.xml cleanly while scoring valid .txt
    (tmp_path / "mets.xml").write_text('<?xml version="1.0"?><mets/>', encoding="utf-8")
    (tmp_path / "p1.txt").write_text("Београдске новине излазе сваког дана.", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "triage_pages.py"), "--input-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines() if ln.strip()]
    assert [r["page_id"] for r in lines] == ["p1.txt"]

    bad_proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "triage_pages.py"), "--input-dir", str(tmp_path / "nonexistent")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_proc.returncode == 2


def test_qa_eval_entity_word_boundary_empty_gt_partial_baseline_and_bad_resamples():
    recs = [
        {
            "segment_id": "s1",
            "slug": "iss1",
            "ground_truth": "Град Бар је добар",
            "hypothesis": "Град је добар",
            "baseline": "Град је д0бар",
            "ground_truth_entities": ["Бар"],
        },
        {
            "segment_id": "s2",
            "slug": "iss2",
            "ground_truth": "",
            "hypothesis": "халуцинација",
            "baseline": None,
            "ground_truth_entities": [],
        },
    ]
    rep = evaluate_ground_truth(recs, bootstrap_resamples=100, seed=5)
    # "Бар" must NOT falsely match inside "добар"!
    assert rep["hypothesis"]["entities_found"] == 0
    assert rep["hypothesis"]["entity_recall"] == 0.0
    # Empty ground truth + hallucinated hypothesis must not report 0.0 CER
    assert rep["hypothesis"]["p95_cer"] >= 0.9
    # Partial baseline subset is still evaluated honestly
    assert rep["paired_segments"] == 1
    assert rep["paired_issues_clustered"] == 1

    with pytest.raises(ValueError, match="bootstrap_resamples"):
        evaluate_ground_truth(recs, bootstrap_resamples=0)


def test_batch_ocr_mixed_models_nan_budget_cumulative_retry_cost_and_usage_edge_cases(tmp_path: Path):
    img1 = tmp_path / "a.bin"
    img2 = tmp_path / "b.bin"
    img1.write_bytes(b"img-a")
    img2.write_bytes(b"img-b")

    conn = init_checkpoint_db(tmp_path / "state.db")
    plan_requests(conn, [{"region_id": "R1", "image_path": str(img1), "expected_script": "Cyrl"}], model="gemini-helium")
    plan_requests(conn, [{"region_id": "R2", "image_path": str(img2), "expected_script": "Cyrl"}], model="gemini-4-neon")

    # Reject non-finite max_usd
    with pytest.raises(ValueError, match="positive finite"):
        submit_batch(conn, max_usd=math.nan, dry_run=False, mock_job_id="bad")
    with pytest.raises(ValueError, match="positive finite"):
        submit_batch(conn, max_usd=math.inf, dry_run=False, mock_job_id="bad")

    # Reject submitting mixed models without model filter
    with pytest.raises(ValueError, match="multiple models"):
        submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="mixed")

    # Submit helium batch cleanly; neon stays planned
    sub = submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="job_h1", model="gemini-helium")
    assert sub["submitted"] == 1 and sub["model"] == "gemini-helium"

    # Duplicate batch job ID rejected
    with pytest.raises(ValueError, match="already exists"):
        submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="job_h1", model="gemini-4-neon")

    k1 = conn.execute("SELECT request_key FROM requests WHERE region_id = 'R1'").fetchone()["request_key"]
    usage_1 = {"promptTokenCount": 4000, "candidatesTokenCount": 1000}
    c_single, miss = compute_usage_cost("gemini-helium", usage_1, batch=True)
    assert not miss and c_single and c_single > 0
    assert compute_usage_cost("gemini-helium", {"promptTokenCount": None}, batch=True) == (None, True)

    # Attempt 1 fails validation (non-empty lines on blank) but incurs API cost
    errs_blank = validate_response_payload(
        {"region_id": "R1", "script_iso": "Cyrl", "completeness": "blank", "lines": ["unexpected text"]},
        expected_region_id="R1",
    )
    assert "non_empty_lines_on_blank" in errs_blank

    col1 = collect_responses(
        conn,
        [
            {"request_key": "", "response_json": {}},  # empty key -> unknown_key
            {
                "request_key": k1,
                "finish_reason": "STOP",
                "response_json": {"region_id": "R1", "script_iso": "Cyrl", "completeness": "blank", "lines": ["текст"]},
                "usageMetadata": usage_1,
            },
        ],
    )
    assert col1["unknown_key"] == 1 and col1["collected_invalid"] == 1

    # Resume and succeed on attempt 2 -> cumulative cost MUST equal 2 * c_single!
    resume_failed_or_ambiguous(conn)
    submit_batch(conn, max_usd=5.0, dry_run=False, mock_job_id="job_h2", model="gemini-helium")
    col2 = collect_responses(
        conn,
        [
            {
                "request_key": k1,
                "finish_reason": "STOP",
                "response_json": {"region_id": "R1", "script_iso": "Cyrl", "completeness": "complete", "lines": ["Цетиње"]},
                "usageMetadata": usage_1,
            }
        ],
    )
    assert col2["collected_ok"] == 1
    rep = build_report(conn)
    assert abs(rep["recorded_cost_usd"] - round(2 * c_single, 6)) <= 1e-6
    conn.close()
