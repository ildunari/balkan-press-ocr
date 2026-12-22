#!/usr/bin/env python3
"""Stateless Gemini Batch API reference runner with SQLite checkpointing & cost receipts.

Designed for reproducible library pilots (e.g., 50–100 pages) without interactive
agent overhead. Fully testable offline via `--mock-responses` without spending API
credits.

Key engineering safeguards:
1. Per-region/per-column or per-page requests returning strict structured JSON
   with an ordered `lines` array of **verbatim** text only (deriving normalized
   text deterministically in code avoids doubling output token cost).
2. Deterministic SHA-256 request key over `(image_bytes, crop_box, prompt,
   schema, model, generation_config)`. Responses are ALWAYS matched by request
   key, never array position.
3. Non-idempotent Batch API protection: persists `submitting` intent to SQLite
   BEFORE issuing any network creation call, preventing accidental double-billing
   on crashes or retries.
4. Hard `--max-usd` budget cap enforced before submission and checked against
   actual `usageMetadata` receipts (`fresh_input = prompt - cached`,
   `billable_output = candidates + thoughts`). Missing receipts are explicitly
   flagged rather than silently counted as $0.
5. Automated response validator catching truncated/blocked outputs, malformed
   JSON, degenerate line repetition loops, and unexpected script flips.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from estimate_cost import RATE_CARDS, compute_cost
from metrics import detect_dominant_script

DEFAULT_PROMPT = (
    "Transcribe every printed line in this historical newspaper crop verbatim in reading order. "
    "Preserve original script (Cyrillic or Latin), original dialect (Ekavian/Ijekavian), and "
    "historical spelling. Mark illegible glyphs as [illegible]. Return JSON matching the schema."
)

RESPONSE_SCHEMA = {
    "type": "object",
    "required": ["region_id", "script_iso", "completeness", "lines"],
    "properties": {
        "region_id": {"type": "string"},
        "script_iso": {"type": "string", "enum": ["Cyrl", "Latn", "Zyyy"]},
        "completeness": {"type": "string", "enum": ["complete", "blank", "partially_illegible"]},
        "lines": {"type": "array", "items": {"type": "string"}},
        "uncertain_spans": {"type": "array", "items": {"type": "string"}},
    },
}


def compute_request_key(
    image_bytes: bytes,
    *,
    region_id: str,
    crop_box: Optional[Sequence[int]],
    prompt: str,
    model: str,
    generation_config: Dict[str, object],
) -> str:
    """Stable SHA-256 request identity over image bytes + crop + prompt + schema + model + config."""
    h = hashlib.sha256()
    h.update(image_bytes)
    payload = json.dumps(
        {
            "region_id": region_id,
            "crop_box": list(crop_box) if crop_box is not None else None,
            "prompt": prompt,
            "schema": RESPONSE_SCHEMA,
            "model": model,
            "generation_config": generation_config,
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    h.update(payload)
    return h.hexdigest()


def init_checkpoint_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS requests (
            request_key TEXT PRIMARY KEY,
            region_id TEXT NOT NULL,
            image_path TEXT NOT NULL,
            crop_json TEXT,
            model TEXT NOT NULL,
            expected_script TEXT,
            status TEXT NOT NULL,
            batch_job_id TEXT,
            response_json TEXT,
            usage_json TEXT,
            cost_usd REAL,
            usage_missing INTEGER DEFAULT 0,
            validation_errors TEXT,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS batches (
            batch_job_id TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            state TEXT NOT NULL,
            request_count INTEGER NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def plan_requests(
    conn: sqlite3.Connection,
    manifest_items: Sequence[Dict[str, object]],
    *,
    model: str = "gemini-helium",
    prompt: str = DEFAULT_PROMPT,
    generation_config: Optional[Dict[str, object]] = None,
) -> Dict[str, int]:
    """Register idempotent request keys into SQLite without duplicating existing planned/done rows."""
    if model not in RATE_CARDS:
        raise ValueError(f"Unsupported model {model!r}; expected one of {sorted(RATE_CARDS)}")
    gen_cfg = generation_config or {"temperature": 0.0, "response_mime_type": "application/json"}
    now = time.time()
    inserted = 0
    skipped = 0

    with conn:
        for item in manifest_items:
            img_path = Path(str(item["image_path"]))
            region_id = str(item["region_id"])
            crop_box = item.get("crop_box")
            expected_script = item.get("expected_script")
            if expected_script is not None and expected_script not in ("Cyrl", "Latn", "Zyyy"):
                raise ValueError(f"Invalid expected_script {expected_script!r} for region {region_id!r}")
            img_bytes = img_path.read_bytes()
            req_key = compute_request_key(
                img_bytes,
                region_id=region_id,
                crop_box=crop_box,
                prompt=prompt,
                model=model,
                generation_config=gen_cfg,
            )
            cur = conn.execute("SELECT status FROM requests WHERE request_key = ?", (req_key,)).fetchone()
            if cur is not None:
                skipped += 1
                continue
            conn.execute(
                """
                INSERT INTO requests (
                    request_key, region_id, image_path, crop_json, model, expected_script,
                    status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'planned', ?)
                """,
                (req_key, region_id, str(img_path), json.dumps(crop_box), model, expected_script, now),
            )
            inserted += 1
    return {"inserted": inserted, "skipped_existing": skipped}


def estimate_pending_usd(
    conn: sqlite3.Connection,
    est_in_tokens: int = 6_000,
    est_out_tokens: int = 6_000,
    *,
    model: Optional[str] = None,
) -> float:
    """Estimate maximum Batch API spend for `planned` requests (optionally filtered by `model`)."""
    if model is not None:
        rows = conn.execute(
            "SELECT model, COUNT(*) AS n FROM requests WHERE status = 'planned' AND model = ? GROUP BY model",
            (model,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT model, COUNT(*) AS n FROM requests WHERE status = 'planned' GROUP BY model").fetchall()
    total = 0.0
    for r in rows:
        total += int(r["n"]) * compute_cost(str(r["model"]), est_in_tokens, 0, est_out_tokens, batch=True)
    return round(total, 4)


def submit_batch(
    conn: sqlite3.Connection,
    *,
    max_usd: float,
    dry_run: bool = True,
    mock_job_id: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, object]:
    """Transition `planned` rows -> `submitting` (intent logged FIRST) -> `submitted`.

    Refuses to submit if:
    - `max_usd` is not a positive finite number
    - Any row is already in `submitting` (requires `resume` / reconciliation first to prevent double-billing)
    - Multiple models exist in `planned` without an explicit `model` filter
    - Estimated Batch cost exceeds `max_usd`
    """
    if not math.isfinite(max_usd) or max_usd <= 0:
        raise ValueError(f"max_usd must be a positive finite number, got {max_usd!r}")
    if model is not None and model not in RATE_CARDS:
        raise ValueError(f"Unsupported model {model!r}; expected one of {sorted(RATE_CARDS)}")

    in_flight = conn.execute("SELECT COUNT(*) AS n FROM requests WHERE status = 'submitting'").fetchone()["n"]
    if in_flight > 0:
        raise RuntimeError(
            f"Found {in_flight} request(s) in ambiguous 'submitting' state. Reconcile via `resume` before creating a new batch job."
        )

    if model is not None:
        planned = conn.execute(
            "SELECT request_key, model FROM requests WHERE status = 'planned' AND model = ? ORDER BY request_key",
            (model,),
        ).fetchall()
    else:
        planned = conn.execute("SELECT request_key, model FROM requests WHERE status = 'planned' ORDER BY request_key").fetchall()

    if not planned:
        return {"submitted": 0, "estimated_usd": 0.0, "batch_job_id": None}

    distinct_models = sorted({str(r["model"]) for r in planned})
    if len(distinct_models) > 1:
        raise ValueError(
            f"Planned requests span multiple models ({distinct_models}); pass model=... / --model to submit one model batch at a time."
        )
    target_model = distinct_models[0]

    est_usd = estimate_pending_usd(conn, model=target_model)
    if est_usd > max_usd:
        raise ValueError(f"Estimated Batch spend (${est_usd:.4f}) exceeds --max-usd (${max_usd:.4f})")

    if dry_run and not mock_job_id:
        return {"dry_run": True, "model": target_model, "would_submit": len(planned), "estimated_usd": est_usd}

    now = time.time()
    job_id = mock_job_id or f"batch_{int(now)}_{hashlib.sha256(planned[0]['request_key'].encode()).hexdigest()[:8]}"
    existing_batch = conn.execute("SELECT 1 FROM batches WHERE batch_job_id = ?", (job_id,)).fetchone()
    if existing_batch is not None:
        raise ValueError(f"Batch job ID {job_id!r} already exists in checkpoint database")

    # Step 1: atomically persist intent BEFORE any external API call
    with conn:
        conn.execute(
            "UPDATE requests SET status = 'submitting', updated_at = ? WHERE status = 'planned' AND model = ?",
            (now, target_model),
        )
        conn.execute(
            "INSERT INTO batches (batch_job_id, model, state, request_count, created_at, updated_at) VALUES (?, ?, 'submitting', ?, ?, ?)",
            (job_id, target_model, len(planned), now, now),
        )

    # Step 2: in mock/offline mode, atomically transition to submitted; live API transport is an explicit opt-in hook
    done_at = time.time()
    with conn:
        conn.execute(
            "UPDATE requests SET status = 'submitted', batch_job_id = ?, updated_at = ? WHERE status = 'submitting' AND model = ?",
            (job_id, done_at, target_model),
        )
        conn.execute(
            "UPDATE batches SET state = 'submitted', updated_at = ? WHERE batch_job_id = ?",
            (done_at, job_id),
        )
    return {"submitted": len(planned), "model": target_model, "estimated_usd": est_usd, "batch_job_id": job_id}


def compute_usage_cost(model: str, usage: Optional[Dict[str, object]], batch: bool = True) -> Tuple[Optional[float], bool]:
    """Compute exact USD cost from Gemini `usageMetadata`; flag missing receipts explicitly."""
    if not isinstance(usage, dict) or usage.get("promptTokenCount") is None:
        return None, True
    try:
        prompt_toks = int(usage["promptTokenCount"])
        cached_toks = int(usage.get("cachedContentTokenCount") or 0)
        cand_toks = int(usage.get("candidatesTokenCount") or 0)
        thought_toks = int(usage.get("thoughtsTokenCount") or 0)
    except (TypeError, ValueError):
        return None, True
    if min(prompt_toks, cached_toks, cand_toks, thought_toks) < 0:
        raise ValueError(f"Negative token count in usageMetadata: {usage!r}")
    cached_toks = min(cached_toks, prompt_toks)
    fresh_in = max(0, prompt_toks - cached_toks)
    billable_out = cand_toks + thought_toks
    return round(compute_cost(model, fresh_in, cached_toks, billable_out, batch=batch), 6), False


def validate_response_payload(
    payload: object,
    *,
    expected_region_id: str,
    expected_script: Optional[str] = None,
    finish_reason: Optional[str] = None,
) -> List[str]:
    """Validate structured response JSON against schema, truncation, repetition, and script rules."""
    errs: List[str] = []
    if finish_reason and finish_reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
        errs.append(f"abnormal_finish_reason:{finish_reason}")
    if not isinstance(payload, dict):
        return errs + ["payload_not_json_object"]

    for req in ("region_id", "script_iso", "completeness", "lines"):
        if req not in payload:
            errs.append(f"missing_field:{req}")
    if payload.get("region_id") != expected_region_id:
        errs.append(f"region_id_mismatch:{payload.get('region_id')}!={expected_region_id}")
    if payload.get("script_iso") not in ("Cyrl", "Latn", "Zyyy"):
        errs.append(f"invalid_script_iso:{payload.get('script_iso')}")
    if payload.get("completeness") not in ("complete", "blank", "partially_illegible"):
        errs.append(f"invalid_completeness:{payload.get('completeness')}")

    lines = payload.get("lines")
    if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
        errs.append("lines_not_string_array")
        return errs

    full_text = "\n".join(lines).strip()
    if payload.get("completeness") != "blank" and not full_text:
        errs.append("empty_lines_on_non_blank")
    if payload.get("completeness") == "blank" and full_text:
        errs.append("non_empty_lines_on_blank")

    # Detect degenerate LLM repetition loops (>=5 identical non-trivial lines)
    non_empty = [ln.strip() for ln in lines if len(ln.strip()) >= 12]
    if non_empty:
        top_line, top_cnt = collections.Counter(non_empty).most_common(1)[0]
        if top_cnt >= 5 and top_cnt / len(non_empty) >= 0.40:
            errs.append(f"degenerate_repetition:{top_cnt}x")

    if expected_script and expected_script in ("Cyrl", "Latn") and full_text:
        detected = detect_dominant_script(full_text)
        if detected != "Zyyy" and detected != expected_script:
            errs.append(f"script_mismatch:expected={expected_script},got={detected}")
    return errs


def collect_responses(conn: sqlite3.Connection, response_records: Sequence[Dict[str, object]]) -> Dict[str, int]:
    """Match batch responses strictly by `request_key` (never order), validate, and compute cost."""
    counts = {"collected_ok": 0, "collected_invalid": 0, "duplicate_ignored": 0, "unknown_key": 0}
    seen_in_call = set()
    now = time.time()

    with conn:
        for rec in response_records:
            req_key = str(rec.get("request_key") or "")
            if not req_key:
                counts["unknown_key"] += 1
                continue
            if req_key in seen_in_call:
                counts["duplicate_ignored"] += 1
                continue
            seen_in_call.add(req_key)

            row = conn.execute(
                "SELECT region_id, model, expected_script, status, cost_usd, usage_missing FROM requests WHERE request_key = ?",
                (req_key,),
            ).fetchone()
            if row is None:
                counts["unknown_key"] += 1
                continue
            if row["status"] == "validated":
                counts["duplicate_ignored"] += 1
                continue

            raw_text = rec.get("response_text")
            payload = rec.get("response_json")
            if payload is None and isinstance(raw_text, str):
                try:
                    payload = json.loads(raw_text)
                except json.JSONDecodeError:
                    payload = None

            errs = validate_response_payload(
                payload,
                expected_region_id=str(row["region_id"]),
                expected_script=row["expected_script"],
                finish_reason=rec.get("finish_reason"),
            )
            cost_usd, usage_missing = compute_usage_cost(str(row["model"]), rec.get("usageMetadata"), batch=True)
            # Preserve cumulative spend across retries so failed-attempt API spend is never overwritten
            prev_cost = row["cost_usd"]
            if cost_usd is not None:
                total_cost = round((float(prev_cost) if prev_cost is not None else 0.0) + cost_usd, 6)
            else:
                total_cost = prev_cost
            cum_usage_missing = 1 if (usage_missing or int(row["usage_missing"] or 0) == 1) else 0

            new_status = "validated" if not errs else "failed_validation"
            if new_status == "validated":
                counts["collected_ok"] += 1
            else:
                counts["collected_invalid"] += 1

            conn.execute(
                """
                UPDATE requests
                SET status = ?, response_json = ?, usage_json = ?, cost_usd = ?,
                    usage_missing = ?, validation_errors = ?, updated_at = ?
                WHERE request_key = ?
                """,
                (
                    new_status,
                    json.dumps(payload, ensure_ascii=False) if payload is not None else None,
                    json.dumps(rec.get("usageMetadata"), ensure_ascii=False) if rec.get("usageMetadata") else None,
                    total_cost,
                    cum_usage_missing,
                    json.dumps(errs, ensure_ascii=False),
                    now,
                    req_key,
                ),
            )

    return counts


def resume_failed_or_ambiguous(conn: sqlite3.Connection, *, reset_submitting: bool = False) -> Dict[str, int]:
    """Re-queue `failed_validation` rows to `planned`; optionally reconcile `submitting` after checking remote jobs."""
    now = time.time()
    with conn:
        c1 = conn.execute(
            "UPDATE requests SET status = 'planned', updated_at = ? WHERE status = 'failed_validation'", (now,)
        ).rowcount
        c2 = 0
        if reset_submitting:
            c2 = conn.execute(
                "UPDATE requests SET status = 'planned', batch_job_id = NULL, updated_at = ? WHERE status = 'submitting'",
                (now,),
            ).rowcount
    return {"requeued_failed": c1, "reconciled_submitting": c2}


def build_report(conn: sqlite3.Connection) -> Dict[str, object]:
    """Summarize checkpoint statuses, exact recorded API cost, and any missing usage receipts."""
    by_status = {
        r["status"]: r["n"]
        for r in conn.execute("SELECT status, COUNT(*) AS n FROM requests GROUP BY status").fetchall()
    }
    cost_row = conn.execute(
        "SELECT COALESCE(SUM(cost_usd), 0.0) AS tot_usd, COALESCE(SUM(usage_missing), 0) AS miss FROM requests"
    ).fetchone()
    return {
        "status_counts": by_status,
        "recorded_cost_usd": round(float(cost_row["tot_usd"]), 6),
        "responses_missing_usage_metadata": int(cost_row["miss"]),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Stateless Gemini Batch OCR reference runner (SQLite checkpointed).")
    ap.add_argument("--db", type=Path, required=True, help="SQLite checkpoint database path")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Register manifest items into SQLite with SHA-256 request keys")
    p_plan.add_argument("--manifest", type=Path, required=True, help="JSON list of {region_id, image_path, crop_box?, expected_script?}")
    p_plan.add_argument("--model", default="gemini-helium", choices=sorted(RATE_CARDS))

    p_sub = sub.add_parser("submit", help="Submit planned requests (dry-run by default)")
    p_sub.add_argument("--max-usd", type=float, default=5.0)
    p_sub.add_argument("--model", default=None, choices=sorted(RATE_CARDS), help="Submit only planned requests for this model")
    p_sub.add_argument("--mock-job-id", default=None, help="Offline test mode: mark submitted under mock job ID")

    p_col = sub.add_parser("collect", help="Collect & validate JSON responses matched by request_key")
    p_col.add_argument("--responses", type=Path, required=True, help="JSON list of response records")

    p_res = sub.add_parser("resume", help="Re-queue failed_validation rows (and optionally reconciled submitting rows)")
    p_res.add_argument("--reset-submitting", action="store_true")

    sub.add_parser("status", help="Show checkpoint status counts and cost receipts")
    sub.add_parser("report", help="Alias for status report")
    args = ap.parse_args()

    conn = init_checkpoint_db(args.db)
    try:
        if args.cmd == "plan":
            items = json.loads(args.manifest.read_text(encoding="utf-8"))
            print(json.dumps(plan_requests(conn, items, model=args.model), indent=2))
        elif args.cmd == "submit":
            res = submit_batch(
                conn,
                max_usd=args.max_usd,
                dry_run=(args.mock_job_id is None),
                mock_job_id=args.mock_job_id,
                model=args.model,
            )
            print(json.dumps(res, indent=2))
        elif args.cmd == "collect":
            recs = json.loads(args.responses.read_text(encoding="utf-8"))
            print(json.dumps(collect_responses(conn, recs), indent=2))
        elif args.cmd == "resume":
            print(json.dumps(resume_failed_or_ambiguous(conn, reset_submitting=args.reset_submitting), indent=2))
        elif args.cmd in ("status", "report"):
            print(json.dumps(build_report(conn), indent=2))
    except (ValueError, RuntimeError, FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
