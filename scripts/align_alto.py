#!/usr/bin/env python3
"""Coordinate-preserving ALTO 4.4 XML alignment prototype.

Demonstrates how digital libraries (such as UBSM's Bnl Viewer / METS+ALTO / Apache
Solr pipeline) can preserve their existing master-scan word coordinates while upgrading
recognized text (`String/@CONTENT`) using Vision OCR output.

Key principles:
- NEVER fabricates synthetic word coordinates by evenly dividing text across a page.
- Anchors existing geometry (from an input ALTO XML file or `pdftotext -bbox-layout`)
  to Vision OCR tokens via n-gram voting + monotonic sequence matching.
- Explicitly marks unmatched spans and records per-word match confidence so librarians
  can audit coverage before ingesting into Solr.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import html
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

ALTO_NS = "http://www.loc.gov/standards/alto/ns-v4#"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"


def clean_key(tok: str) -> str:
    return re.sub(r"[\W_]+", "", (tok or "").lower())


def load_words_from_bbox_pdf(pdf_path: Path, page_no: int) -> Tuple[float, float, List[List[Tuple[str, float, float, float, float]]]]:
    """Extract existing word boxes grouped into lines from a legacy PDF via pdftotext -bbox-layout."""
    xml_out = subprocess.check_output(
        ["pdftotext", "-bbox-layout", "-f", str(page_no), "-l", str(page_no), str(pdf_path), "-"],
        stderr=subprocess.DEVNULL,
    ).decode("utf-8", errors="replace")
    pm = re.search(r'<page width="([\d.]+)" height="([\d.]+)">', xml_out)
    pw, ph = (float(pm.group(1)), float(pm.group(2))) if pm else (1000.0, 1500.0)

    raw_lines = []
    for line_blob in re.findall(r"(?s)<line .*?</line>", xml_out):
        words = [
            (html.unescape(w[4]), float(w[0]), float(w[1]), float(w[2]), float(w[3]))
            for w in re.findall(
                r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',
                line_blob,
            )
        ]
        if words:
            # Split horizontally spliced multi-column lines when gap exceeds 1.2x line height
            cur = []
            for w in words:
                h = max(4.0, w[4] - w[2])
                if cur and (w[1] - cur[-1][3]) > 1.2 * h:
                    raw_lines.append(cur)
                    cur = []
                cur.append(w)
            if cur:
                raw_lines.append(cur)
    return pw, ph, raw_lines


def align_vision_to_lines(
    vision_text: str,
    baseline_lines: List[List[Tuple[str, float, float, float, float]]],
    min_line_sim: float = 0.55,
) -> Tuple[List[Dict], Dict[str, object]]:
    """Align Vision OCR tokens onto existing line/word boxes without fabricating geometry."""
    v_tokens = re.findall(r"\S+", vision_text or "")
    v_keys = [clean_key(t) for t in v_tokens]

    # Build character stream + index map over Vision tokens for fast 4-gram anchoring
    stream_chars: List[str] = []
    char_to_tok: List[int] = []
    for idx, k in enumerate(v_keys):
        if k:
            stream_chars.append(k)
            char_to_tok.extend([idx] * len(k))
    stream = "".join(stream_chars)

    ngrams: Dict[str, List[int]] = collections.defaultdict(list)
    for i in range(max(0, len(stream) - 3)):
        ngrams[stream[i : i + 4]].append(i)

    aligned_lines = []
    matched_tok_indices = set()
    replaced_boxes = 0
    total_boxes = 0

    for line_idx, line in enumerate(baseline_lines):
        total_boxes += len(line)
        l_keys = [clean_key(w[0]) for w in line]
        l_stream = "".join(l_keys)
        box_entries = []

        if len(l_stream) >= 6:
            votes = collections.Counter()
            for i in range(len(l_stream) - 3):
                for pos in ngrams.get(l_stream[i : i + 4], ()):
                    bucket = (pos - i) // 8
                    votes[bucket] += 1
                    votes[bucket + 1] += 1
            best = votes.most_common(1)
        else:
            best = []

        box_to_vtoks: Dict[int, List[int]] = collections.defaultdict(list)
        line_conf = 0.0
        if best and best[0][1] >= 3:
            start = max(0, best[0][0] * 8 - 10)
            seg = stream[start : start + len(l_stream) + 24]
            sm = difflib.SequenceMatcher(None, l_stream, seg, autojunk=False)
            line_conf = round(sm.ratio(), 3)
            if line_conf >= min_line_sim:
                char_owner = []
                for wi, lk in enumerate(l_keys):
                    char_owner.extend([wi] * len(lk))
                for bl in sm.get_matching_blocks():
                    for z in range(bl.size):
                        wi = char_owner[bl.a + z]
                        ti = char_to_tok[start + bl.b + z]
                        box_to_vtoks[wi].append(ti)

        for wi, (orig_txt, x0, y0, x1, y1) in enumerate(line):
            cands = box_to_vtoks.get(wi)
            if cands:
                top_ti = collections.Counter(cands).most_common(1)[0][0]
                new_txt = v_tokens[top_ti]
                matched_tok_indices.add(top_ti)
                replaced_boxes += 1
                box_entries.append({
                    "content": new_txt,
                    "baseline": orig_txt,
                    "x": round(x0, 2), "y": round(y0, 2),
                    "w": round(max(1.0, x1 - x0), 2), "h": round(max(1.0, y1 - y0), 2),
                    "wc": line_conf, "aligned": True,
                })
            else:
                box_entries.append({
                    "content": orig_txt,
                    "baseline": orig_txt,
                    "x": round(x0, 2), "y": round(y0, 2),
                    "w": round(max(1.0, x1 - x0), 2), "h": round(max(1.0, y1 - y0), 2),
                    "wc": 0.0, "aligned": False,
                })

        aligned_lines.append({"line_id": f"L{line_idx+1}", "words": box_entries})

    real_v_tokens = [i for i, k in enumerate(v_keys) if k]
    stats = {
        "vision_tokens": len(real_v_tokens),
        "baseline_boxes": total_boxes,
        "aligned_boxes": replaced_boxes,
        "vision_tokens_anchored": len(matched_tok_indices),
        "vision_anchor_pct": round(100.0 * len(matched_tok_indices) / max(1, len(real_v_tokens)), 2),
        "unmatched_vision_tokens": len(real_v_tokens) - len(matched_tok_indices),
    }
    return aligned_lines, stats


def export_alto_xml(
    page_w: float, page_h: float, page_no: int, aligned_lines: List[Dict], out_xml: Path
) -> None:
    """Write a valid ALTO 4.4 XML file preserving original box coordinates."""
    ET.register_namespace("", ALTO_NS)
    ET.register_namespace("xsi", XSI_NS)
    alto = ET.Element(
        f"{{{ALTO_NS}}}alto",
        {f"{{{XSI_NS}}}schemaLocation": f"{ALTO_NS} https://www.loc.gov/standards/alto/v4/alto-4-4.xsd"},
    )
    desc = ET.SubElement(alto, f"{{{ALTO_NS}}}Description")
    ET.SubElement(desc, f"{{{ALTO_NS}}}MeasurementUnit").text = "pixel"
    layout = ET.SubElement(alto, f"{{{ALTO_NS}}}Layout")
    page = ET.SubElement(
        layout,
        f"{{{ALTO_NS}}}Page",
        {"ID": f"P{page_no}", "PHYSICAL_IMG_NR": str(page_no), "WIDTH": str(int(round(page_w))), "HEIGHT": str(int(round(page_h)))},
    )
    ps = ET.SubElement(page, f"{{{ALTO_NS}}}PrintSpace", {"HPOS": "0", "VPOS": "0", "WIDTH": str(int(round(page_w))), "HEIGHT": str(int(round(page_h)))})
    tb = ET.SubElement(ps, f"{{{ALTO_NS}}}TextBlock", {"ID": f"P{page_no}_TB1", "HPOS": "0", "VPOS": "0", "WIDTH": str(int(round(page_w))), "HEIGHT": str(int(round(page_h)))})

    s_idx = 0
    for li, line in enumerate(aligned_lines, 1):
        ws = line["words"]
        if not ws:
            continue
        lx0 = min(w["x"] for w in ws)
        ly0 = min(w["y"] for w in ws)
        lx1 = max(w["x"] + w["w"] for w in ws)
        ly1 = max(w["y"] + w["h"] for w in ws)
        tl = ET.SubElement(
            tb,
            f"{{{ALTO_NS}}}TextLine",
            {"ID": f"P{page_no}_TL{li}", "HPOS": str(int(round(lx0))), "VPOS": str(int(round(ly0))), "WIDTH": str(int(round(max(1.0, lx1 - lx0)))), "HEIGHT": str(int(round(max(1.0, ly1 - ly0))))},
        )
        for wi, w in enumerate(ws):
            s_idx += 1
            ET.SubElement(
                tl,
                f"{{{ALTO_NS}}}String",
                {
                    "ID": f"P{page_no}_S{s_idx}",
                    "CONTENT": w["content"],
                    "HPOS": str(int(round(w["x"]))),
                    "VPOS": str(int(round(w["y"]))),
                    "WIDTH": str(int(round(w["w"]))),
                    "HEIGHT": str(int(round(w["h"]))),
                    "WC": f"{w['wc']:.2f}",
                },
            )
            if wi < len(ws) - 1:
                ET.SubElement(tl, f"{{{ALTO_NS}}}SP", {"HPOS": str(int(round(w["x"] + w["w"]))), "VPOS": str(int(round(w["y"]))), "WIDTH": "2"})

    tree = ET.ElementTree(alto)
    ET.indent(tree, space="  ")
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out_xml, encoding="utf-8", xml_declaration=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Align Vision OCR text to existing legacy PDF word boxes and export ALTO 4.4 XML.")
    ap.add_argument("--legacy-pdf", type=Path, required=True)
    ap.add_argument("--ocr-json", type=Path, required=True)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--out-xml", type=Path, required=True)
    args = ap.parse_args()

    data = json.loads(args.ocr_json.read_text(encoding="utf-8"))
    pg = next(p for p in data["pages"] if int(p["page"]) == args.page)
    vtext = pg.get("text_verbatim") or pg.get("full_text_cyrillic") or ""
    pw, ph, lines = load_words_from_bbox_pdf(args.legacy_pdf, args.page)
    aligned, stats = align_vision_to_lines(vtext, lines)
    export_alto_xml(pw, ph, args.page, aligned, args.out_xml)
    print(json.dumps({"page": args.page, "out_xml": str(args.out_xml), **stats}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
