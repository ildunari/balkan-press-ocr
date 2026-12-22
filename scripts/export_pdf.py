#!/usr/bin/env python3
"""Build searchable Unicode PDFs in `flow`, `spatial`, or `auto` mode with strict verification.

Modes:
- `flow`: Synthetic page-level reading-order invisible text layer (`TextRenderMode 3`).
  Reflows text as a single whitespace-token stream, keeps hyphen-ending tokens
  attached to their following token during line wrapping (preventing Poppler
  hyphen-dropping and accidental cross-heading joins), and runs a true floorless
  binary search (rejecting impossible fits cleanly instead of overflowing).
- `spatial`: Places invisible text directly onto measured word (or line) bounding
  boxes from ALTO XML, hOCR, or Poppler geometry, using font ascender/descender
  sizing and horizontal scaling (`Tz`) so every word lands inside its scan box.
  Never mixes spatial and flowing text on the same page; emits an unplaced-word
  report.
- `auto`: Uses `spatial` when page geometry covers >=90% of expected words,
  otherwise falls back cleanly to `flow` for that page and labels the mode used.

Mandatory verification gate (`verify_pdf_extraction`):
- Validates exact page count and empty extraction on blank pages.
- In `flow` mode, runs ALL THREE Poppler modes (`default`, `-raw`, `-layout`)
  plus `-bbox-layout` and checks exact ordered whitespace-token parity and 0
  out-of-bounds word boxes.
- Publishes output atomically (temp file -> verify -> rename).
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geometry import BBox, PageGeometry, load_alto_geometry, load_hocr_geometry, load_poppler_bbox_xml
from metrics import tokenize

FONT_NAME = "DejaVuSans"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]
_FONT_REGISTERED = False


def _register_font() -> str:
    global _FONT_REGISTERED
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            if not _FONT_REGISTERED:
                pdfmetrics.registerFont(TTFont(FONT_NAME, fp))
                _FONT_REGISTERED = True
            return fp
    raise FileNotFoundError(f"No Unicode Cyrillic/Latin TTF font found in {FONT_CANDIDATES}")


def _group_hyphen_tokens(tokens: Sequence[str]) -> List[str]:
    """Attach any token ending in a hyphen to its successor so Poppler never drops the hyphen."""
    grouped: List[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        cur = tokens[i]
        while cur.endswith(("-", "\u00AD", "\u2010")) and i + 1 < n:
            i += 1
            cur = f"{cur} {tokens[i]}"
        grouped.append(cur)
        i += 1
    return grouped


def wrap_whole_words(text: str, font_size: float, max_width: float) -> Tuple[List[str], bool]:
    """Wrap whitespace-tokenized text into whole-word lines using DejaVuSans metrics.

    Keeps hyphen-ending tokens glued to their following token so default Poppler
    extraction preserves every hyphen and never merges unrelated lines.
    Returns `(lines, all_tokens_fit_unbroken)`.
    """
    raw_tokens = (text or "").split()
    if not raw_tokens:
        return [], True

    units = _group_hyphen_tokens(raw_tokens)
    space_w = pdfmetrics.stringWidth(" ", FONT_NAME, font_size)
    lines_out: List[str] = []
    cur_units: List[str] = []
    cur_w = 0.0
    all_fit = True

    for u in units:
        uw = pdfmetrics.stringWidth(u, FONT_NAME, font_size)
        if uw > max_width:
            all_fit = False
            if cur_units:
                lines_out.append(" ".join(cur_units))
                cur_units, cur_w = [], 0.0
            lines_out.append(u)
            continue

        added = uw if not cur_units else (space_w + uw)
        if cur_units and (cur_w + added > max_width):
            lines_out.append(" ".join(cur_units))
            cur_units = [u]
            cur_w = uw
        else:
            cur_units.append(u)
            cur_w += added

    if cur_units:
        lines_out.append(" ".join(cur_units))
    return lines_out, all_fit


def fit_text_to_page(
    text: str, page_w: float, page_h: float, margin: float = 24.0, leading_ratio: float = 1.3
) -> Tuple[float, List[str]]:
    """True floorless binary search for largest font size fitting strictly inside margins.

    Raises `ValueError` if even at 0.05 pt the text cannot fit inside the usable box
    (never silently overflows!).
    """
    _register_font()
    for name, val in (
        ("page_w", page_w),
        ("page_h", page_h),
        ("margin", margin),
        ("leading_ratio", leading_ratio),
    ):
        if not math.isfinite(val):
            raise ValueError(f"{name} must be finite, got {val!r}")
    if page_w <= 0 or page_h <= 0:
        raise ValueError(f"Page dimensions must be positive, got ({page_w}, {page_h})")
    if margin < 0:
        raise ValueError(f"margin must be non-negative, got {margin}")
    if leading_ratio <= 0:
        raise ValueError(f"leading_ratio must be positive, got {leading_ratio}")
    max_w = page_w - 2.0 * margin
    usable_h = page_h - 2.0 * margin
    if max_w <= 0 or usable_h <= 0:
        raise ValueError(f"Margins ({margin}pt) leave no usable area on ({page_w}x{page_h}pt)")
    if not (text or "").strip():
        return 6.0, []

    def _fits(fs: float) -> Tuple[bool, List[str]]:
        lines, unbroken = wrap_whole_words(text, fs, max_w)
        if not unbroken:
            return False, lines
        leading = fs * leading_ratio
        total_h = (len(lines) * leading) + fs
        max_lw = max((pdfmetrics.stringWidth(ln, FONT_NAME, fs) for ln in lines), default=0.0)
        return (total_h <= usable_h and max_lw <= max_w), lines

    lo = 0.05
    ok_lo, lines_lo = _fits(lo)
    if not ok_lo:
        raise ValueError(
            f"Text ({len(text)} chars) cannot fit inside usable box ({max_w:.1f}x{usable_h:.1f}pt) even at {lo}pt"
        )

    hi = 12.0
    best_fs, best_lines = lo, lines_lo
    for _ in range(28):
        mid = (lo + hi) / 2.0
        ok, wrapped = _fits(mid)
        if ok:
            best_fs, best_lines = mid, wrapped
            lo = mid
        else:
            hi = mid
    return best_fs, best_lines


def _resolve_dpi(img_path: Path, dpi: Optional[float]) -> float:
    if dpi is not None:
        if not math.isfinite(dpi) or dpi <= 0:
            raise ValueError(f"DPI must be a positive finite number, got {dpi}")
        return float(dpi)
    with Image.open(img_path) as im:
        info_dpi = im.info.get("dpi")
        if isinstance(info_dpi, tuple) and len(info_dpi) >= 1 and info_dpi[0]:
            val = float(info_dpi[0])
            if math.isfinite(val) and val > 0:
                return val
    return 150.0


def _draw_spatial_layer(
    c: canvas.Canvas,
    geom: PageGeometry,
    pt_w: float,
    pt_h: float,
    *,
    line_fallback: bool = False,
) -> Dict[str, object]:
    """Draw invisible Unicode text at exact measured bounding boxes using font height + horizontal scale."""
    if geom.width <= 0 or geom.height <= 0:
        raise ValueError(f"PageGeometry has invalid dimensions ({geom.width}x{geom.height})")

    sx = pt_w / geom.width
    sy = pt_h / geom.height
    asc, desc = pdfmetrics.getAscentDescent(FONT_NAME, 1.0)
    height_denom = max(0.2, asc - desc)

    placed = 0
    skipped: List[Dict[str, object]] = []
    granularity = "line" if line_fallback else "word"

    items: List[Tuple[str, BBox, str]] = []
    if line_fallback:
        for ln in geom.lines:
            ltxt = " ".join(w.text for w in ln.words if w.text.strip()).strip()
            if ltxt:
                items.append((ltxt, ln.bbox, ln.ref.source_id))
    else:
        for wb in geom.words:
            if wb.text.strip():
                items.append((wb.text.strip(), wb.bbox, wb.ref.source_id))

    for txt, bb, sid in items:
        x0 = bb.x0 * sx
        y0 = bb.y0 * sy
        x1 = bb.x1 * sx
        y1 = bb.y1 * sy
        bw = x1 - x0
        bh = y1 - y0
        if bw <= 0.5 or bh <= 0.5 or x0 < -1.0 or y0 < -1.0 or x1 > pt_w + 1.0 or y1 > pt_h + 1.0:
            skipped.append({"source_id": sid, "text": txt, "reason": "invalid_or_oob_box"})
            continue

        # Clamp strictly inside page mediabox
        x0 = max(0.0, x0)
        y0 = max(0.0, y0)
        x1 = min(pt_w, x1)
        y1 = min(pt_h, y1)
        bw = x1 - x0
        bh = y1 - y0
        fs = max(0.5, bh / height_denom)
        tw = pdfmetrics.stringWidth(txt, FONT_NAME, fs)
        if tw <= 0.0:
            skipped.append({"source_id": sid, "text": txt, "reason": "zero_advance_width"})
            continue

        raw_hscale = 100.0 * bw / tw
        if raw_hscale < 10.0:
            # Shrink font size instead of clamping hscale UP past the box / page boundary
            fs = max(0.25, fs * (raw_hscale / 10.0))
            tw = pdfmetrics.stringWidth(txt, FONT_NAME, fs)
            raw_hscale = 100.0 * bw / tw if tw > 0.0 else 10.0
        hscale = max(10.0, min(400.0, raw_hscale))
        max_avail_w = max(0.5, pt_w - x0)
        if tw * (hscale / 100.0) > max_avail_w:
            hscale = max(1.0, 100.0 * max_avail_w / tw)

        y_base = pt_h - y1 - desc * fs
        y_min = max(0.0, -desc * fs)
        y_max = max(y_min, pt_h - asc * fs)
        y_base = max(y_min, min(y_max, y_base))

        tx = c.beginText()
        tx.setTextRenderMode(3)
        tx.setFont(FONT_NAME, fs)
        tx.setHorizScale(hscale)
        tx.setTextOrigin(x0, y_base)
        tx.textOut(txt)
        c.drawText(tx)
        placed += 1

    return {
        "granularity": granularity,
        "placed_items": placed,
        "skipped_items": len(skipped),
        "skipped": skipped,
    }


def build_searchable_pdf(
    image_paths: Sequence[Path],
    page_texts: Sequence[str],
    out_pdf: Path,
    *,
    dpi: Optional[float] = 150.0,
    margin: float = 24.0,
    mode: str = "flow",
    page_geometries: Optional[Sequence[Optional[PageGeometry]]] = None,
) -> Dict[str, object]:
    """Assemble a verified searchable Unicode PDF and publish atomically.

    `mode`: `"flow"` | `"spatial"` | `"auto"`.
    Never mixes spatial and flowing text on the same page.
    """
    if mode not in ("flow", "spatial", "auto"):
        raise ValueError(f"Unsupported mode: {mode}")
    if not image_paths:
        raise ValueError("At least one page image is required")
    if len(image_paths) != len(page_texts):
        raise ValueError("image_paths and page_texts length mismatch")
    if page_geometries is not None and len(page_geometries) != len(image_paths):
        raise ValueError("page_geometries length mismatch")

    _register_font()
    writer = PdfWriter()
    min_fs = 12.0
    page_dims: List[Tuple[float, float]] = []
    page_modes: List[str] = []
    spatial_reports: List[Optional[Dict[str, object]]] = []
    expected_for_verify: List[str] = []

    for idx, (img_path, text) in enumerate(zip(image_paths, page_texts)):
        use_dpi = _resolve_dpi(img_path, dpi)
        with Image.open(img_path) as im:
            px_w, px_h = im.size
        if px_w <= 0 or px_h <= 0:
            raise ValueError(f"Invalid image dimensions for {img_path}: {px_w}x{px_h}")
        pt_w = px_w * 72.0 / use_dpi
        pt_h = px_h * 72.0 / use_dpi
        page_dims.append((pt_w, pt_h))

        geom = page_geometries[idx] if page_geometries is not None else None
        clean_text = (text or "").strip()
        page_mode = mode
        if mode == "auto":
            if geom is not None and len(geom.words) > 0:
                if not clean_text:
                    page_mode = "spatial"
                else:
                    exp_toks = tokenize(clean_text)
                    geom_toks = tokenize(" ".join(w.text for w in geom.words))
                    if not exp_toks:
                        page_mode = "spatial"
                    else:
                        matched = sum((collections.Counter(exp_toks) & collections.Counter(geom_toks)).values())
                        page_mode = "spatial" if (matched / len(exp_toks)) >= 0.90 else "flow"
            else:
                page_mode = "flow"
        if page_mode == "spatial" and (geom is None or not geom.words):
            if mode == "spatial" and clean_text:
                raise ValueError(f"Page {idx + 1}: spatial mode requested but no geometry provided")
            page_mode = "flow"

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(pt_w, pt_h))
        c.drawImage(str(img_path), 0, 0, width=pt_w, height=pt_h)

        if page_mode == "spatial" and geom is not None:
            rep = _draw_spatial_layer(c, geom, pt_w, pt_h)
            spatial_reports.append(rep)
            expected_for_verify.append(" ".join(w.text.strip() for w in geom.words if w.text.strip()))
            page_modes.append("spatial")
        else:
            spatial_reports.append(None)
            expected_for_verify.append(clean_text)
            page_modes.append("flow")
            if clean_text:
                fs, lines = fit_text_to_page(clean_text, pt_w, pt_h, margin=margin, leading_ratio=1.3)
                min_fs = min(min_fs, fs)
                tx = c.beginText(margin, pt_h - margin - fs)
                tx.setTextRenderMode(3)
                tx.setFont(FONT_NAME, fs)
                tx.setLeading(fs * 1.3)
                for ln in lines:
                    tx.textLine(ln)
                c.drawText(tx)

        c.showPage()
        c.save()
        buf.seek(0)
        writer.add_page(PdfReader(buf).pages[0])

    # Atomic build -> verify -> rename
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_pdf_", suffix=".pdf", dir=str(out_pdf.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with open(tmp_path, "wb") as f:
            writer.write(f)

        all_flow = all(m == "flow" for m in page_modes)
        spatial_geoms_used = (
            [
                (page_geometries[i] if page_geometries is not None and m == "spatial" else None)
                for i, m in enumerate(page_modes)
            ]
            if not all_flow
            else None
        )
        ver = verify_pdf_extraction(
            tmp_path,
            expected_for_verify,
            page_dims=page_dims,
            require_ordered_parity=all_flow,
            source_geometries=spatial_geoms_used,
        )
        ver["mode"] = mode
        ver["page_modes"] = page_modes
        ver["min_font_pt"] = round(min_fs, 3)
        if any(r is not None for r in spatial_reports):
            ver["spatial_reports"] = spatial_reports

        if not ver["passed"]:
            raise RuntimeError(f"PDF verification gate FAILED for {out_pdf}: {json.dumps(ver)}")

        os.replace(tmp_path, out_pdf)
        ver["pdf_mb"] = round(out_pdf.stat().st_size / 1e6, 2)
        return ver
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def verify_pdf_extraction(
    pdf_path: Path,
    expected_texts: Sequence[str],
    page_dims: Optional[Sequence[Tuple[float, float]]] = None,
    *,
    require_ordered_parity: bool = True,
    source_geometries: Optional[Sequence[Optional[PageGeometry]]] = None,
) -> Dict[str, object]:
    """Verify page count, blank pages, 3 Poppler modes (`default`, `-raw`, `-layout`), and bbox bounds."""
    rdr = PdfReader(str(pdf_path))
    actual_pages = len(rdr.pages)
    if page_dims is None:
        page_dims = [(float(pg.mediabox.width), float(pg.mediabox.height)) for pg in rdr.pages]

    page_count_ok = actual_pages == len(expected_texts)
    total_expected = 0
    total_missing = 0
    oob_words = 0
    blank_page_violations = 0
    mode_exact_matches = {"default": 0, "raw": 0, "layout": 0}
    spatial_ious: List[float] = []

    if page_count_ok:
        for idx, exp in enumerate(expected_texts, 1):
            exp_tokens = (exp or "").split()
            exp_clean = re.sub(r"\s+", "", exp or "")

            def _extract(extra_args: List[str]) -> str:
                return subprocess.check_output(
                    ["pdftotext", *extra_args, "-f", str(idx), "-l", str(idx), str(pdf_path), "-"],
                    stderr=subprocess.DEVNULL,
                ).decode("utf-8", errors="replace")

            out_def = _extract([])
            out_raw = _extract(["-raw"])
            out_lay = _extract(["-layout"])

            if not exp_clean:
                if out_def.strip() or out_raw.strip() or out_lay.strip():
                    blank_page_violations += 1
                mode_exact_matches["default"] += 1
                mode_exact_matches["raw"] += 1
                mode_exact_matches["layout"] += 1
                continue

            if out_def.split() == exp_tokens:
                mode_exact_matches["default"] += 1
            if out_raw.split() == exp_tokens:
                mode_exact_matches["raw"] += 1
            if out_lay.split() == exp_tokens:
                mode_exact_matches["layout"] += 1

            c_exp = collections.Counter(exp_clean.lower())
            c_got = collections.Counter(re.sub(r"\s+", "", out_def).lower())
            missing = sum((c_exp - c_got).values())
            total_expected += sum(c_exp.values())
            total_missing += missing

            bbox_xml = _extract(["-bbox-layout"])
            pw, ph = page_dims[idx - 1]
            for x0, y0, x1, y1 in re.findall(
                r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">', bbox_xml
            ):
                if float(x0) < -1.5 or float(y0) < -1.5 or float(x1) > pw + 1.5 or float(y1) > ph + 1.5:
                    oob_words += 1

            # Optional spatial IoU check when source_geometries supplied
            if source_geometries is not None and source_geometries[idx - 1] is not None:
                src_g = source_geometries[idx - 1]
                assert src_g is not None
                if src_g.width > 0.0 and src_g.height > 0.0:
                    got_g = load_poppler_bbox_xml(bbox_xml, page_num=idx)
                    sx, sy = pw / src_g.width, ph / src_g.height
                    by_txt: Dict[str, List[BBox]] = collections.defaultdict(list)
                    for gw in got_g.words:
                        by_txt[gw.text].append(gw.bbox)
                    for sw in src_g.words:
                        sb = BBox(sw.bbox.x * sx, sw.bbox.y * sy, sw.bbox.w * sx, sw.bbox.h * sy)
                        best = max((sb.iou(gb) for gb in by_txt.get(sw.text.strip(), ())), default=0.0)
                        spatial_ious.append(best)

    recovery_pct = round(100.0 * (1.0 - total_missing / max(1, total_expected)), 4)
    n_pages = len(expected_texts)
    ordered_ok = (
        mode_exact_matches["default"] == n_pages
        and mode_exact_matches["raw"] == n_pages
        and mode_exact_matches["layout"] == n_pages
    )
    passed = (
        page_count_ok
        and blank_page_violations == 0
        and oob_words == 0
        and recovery_pct >= 99.9
        and (ordered_ok if require_ordered_parity else True)
    )
    res: Dict[str, object] = {
        "pages": n_pages,
        "actual_pdf_pages": actual_pages,
        "page_count_ok": page_count_ok,
        "blank_page_violations": blank_page_violations,
        "expected_non_ws_chars": total_expected,
        "missing_non_ws_chars": total_missing,
        "recovery_pct": recovery_pct,
        "exact_ordered_parity_pages": mode_exact_matches,
        "out_of_bounds_words": oob_words,
        "passed": passed,
    }
    if spatial_ious:
        res["spatial_median_iou"] = round(statistics.median(spatial_ious), 4)
        res["spatial_iou_ge_0_8_pct"] = round(100.0 * sum(v >= 0.8 for v in spatial_ious) / len(spatial_ious), 2)
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="Export or strictly verify searchable Unicode PDFs.")
    ap.add_argument("--verify-pdf", type=Path, help="Verify an existing searchable PDF against its JSON")
    ap.add_argument("--json", type=Path, help="Path to <slug>_ocr.json")
    ap.add_argument(
        "--layer",
        default="text_normalized",
        choices=["text_normalized", "text_verbatim", "normalized_cyrillic", "full_text_cyrillic"],
    )
    ap.add_argument("--no-strict-order", action="store_true", help="Allow unordered check (for spatial PDFs)")
    ap.add_argument("--build-from-alto", type=Path, help="Single-page ALTO XML to build a spatial PDF")
    ap.add_argument("--image", type=Path, help="Scan image for single-page --build-from-alto")
    ap.add_argument("--out", type=Path, help="Output PDF path for --build-from-alto")
    ap.add_argument("--dpi", type=float, default=None, help="Explicit DPI (defaults to image DPI metadata or 150)")
    args = ap.parse_args()

    if args.verify_pdf or args.json:
        if not (args.verify_pdf and args.json):
            print("ERROR: --verify-pdf requires --json (and vice versa)", file=sys.stderr)
            return 2
        try:
            data = json.loads(args.json.read_text(encoding="utf-8"))
            texts = [(pg.get(args.layer) or "") for pg in data["pages"]]
            res = verify_pdf_extraction(args.verify_pdf, texts, require_ordered_parity=not args.no_strict_order)
        except (ValueError, FileNotFoundError, KeyError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    if args.build_from_alto or args.image or args.out:
        if not (args.build_from_alto and args.image and args.out):
            print("ERROR: --build-from-alto requires both --image and --out", file=sys.stderr)
            return 2
        try:
            geom = load_alto_geometry(args.build_from_alto)
            res = build_searchable_pdf(
                [args.image],
                [""],
                args.out,
                dpi=args.dpi,
                mode="spatial",
                page_geometries=[geom],
            )
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
