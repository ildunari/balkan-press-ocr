#!/usr/bin/env python3
"""Shared immutable page/region/line/word geometry model and format adapters.

Supports reading word and line geometry from:
- ALTO XML v1.4 through v4.4 (both bare-tag unprefixed ALTO and namespaced ALTO)
- Poppler `pdftotext -bbox-layout` XML
- hOCR HTML/XHTML (`ocr_carea`, `ocr_line`, `ocrx_word`)

All records are immutable and carry stable source identifiers (`SourceRef`) so
downstream alignment, triage, and spatial PDF export never lose provenance or
invent coordinates.
"""
from __future__ import annotations

import html
from html.parser import HTMLParser
import math
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class SourceRef:
    """Stable identifier linking a geometry record back to its origin."""
    source_format: str  # "alto" | "poppler_bbox" | "hocr"
    source_id: str
    page_num: int = 1
    issue_id: str = ""


@dataclass(frozen=True)
class BBox:
    """Axis-aligned bounding box in top-left origin coordinates `(x, y, w, h)`."""
    x: float
    y: float
    w: float
    h: float

    @property
    def x0(self) -> float:
        return self.x

    @property
    def y0(self) -> float:
        return self.y

    @property
    def x1(self) -> float:
        return self.x + self.w

    @property
    def y1(self) -> float:
        return self.y + self.h

    def iou(self, other: "BBox") -> float:
        ix = max(0.0, min(self.x1, other.x1) - max(self.x0, other.x0))
        iy = max(0.0, min(self.y1, other.y1) - max(self.y0, other.y0))
        inter = ix * iy
        if inter <= 0.0:
            return 0.0
        union = (self.w * self.h) + (other.w * other.h) - inter
        return inter / union if union > 0.0 else 0.0


@dataclass(frozen=True)
class WordBox:
    """Single recognized word/string token with source geometry and metadata."""
    text: str
    bbox: BBox
    ref: SourceRef
    wc: Optional[float] = None
    cc: Optional[str] = None
    subs_type: Optional[str] = None
    subs_content: Optional[str] = None
    style_refs: Optional[str] = None


@dataclass(frozen=True)
class LineBox:
    """Single text line containing ordered WordBoxes."""
    bbox: BBox
    words: Tuple[WordBox, ...]
    ref: SourceRef
    block_id: str = ""
    baseline: Optional[float] = None
    has_trailing_hyp: bool = False


@dataclass(frozen=True)
class BlockBox:
    """Text block / region containing ordered LineBoxes."""
    bbox: BBox
    lines: Tuple[LineBox, ...]
    ref: SourceRef


@dataclass(frozen=True)
class PageGeometry:
    """Complete immutable geometry of one physical page."""
    width: float
    height: float
    unit: str  # "pixel" | "mm10" | "inch1200" | "pt"
    blocks: Tuple[BlockBox, ...]
    page_num: int = 1
    alto_version: Optional[str] = None
    namespace: str = ""
    dpi: Optional[float] = None
    metadata: Dict[str, str] = field(default_factory=dict)

    @property
    def lines(self) -> List[LineBox]:
        return [ln for blk in self.blocks for ln in blk.lines]

    @property
    def words(self) -> List[WordBox]:
        return [w for blk in self.blocks for ln in blk.lines for w in ln.words]


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _extract_ns(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag[1 : tag.index("}")]
    return ""


def _parse_float(val: Optional[str], default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        parsed = float(val)
    except ValueError:
        return default
    return parsed if math.isfinite(parsed) else default


def _union_bboxes(bboxes: Sequence[BBox]) -> Optional[BBox]:
    valid = [b for b in bboxes if b.w > 0.0 or b.h > 0.0]
    if not valid:
        return None
    x0 = min(b.x0 for b in valid)
    y0 = min(b.y0 for b in valid)
    x1 = max(b.x1 for b in valid)
    y1 = max(b.y1 for b in valid)
    return BBox(x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))


def load_alto_geometry(alto_path_or_bytes: Path | bytes, issue_id: str = "") -> PageGeometry:
    """Parse ALTO XML (v1.4–v4.4, namespaced or unprefixed) into PageGeometry."""
    raw = alto_path_or_bytes.read_bytes() if isinstance(alto_path_or_bytes, Path) else alto_path_or_bytes
    root = ET.fromstring(raw)
    ns = _extract_ns(root.tag)

    unit = "pixel"
    alto_version = None
    if "alto-4" in ns or "ns-v4" in ns or "v4" in ns:
        alto_version = "4"
    elif "alto-3" in ns or "ns-v3" in ns or "v3" in ns:
        alto_version = "3"
    elif "alto-2" in ns or "ns-v2" in ns or "v2" in ns:
        alto_version = "2"
    elif "ccs-gmbh.com/ALTO" in ns:
        alto_version = "1.4-ccs"
    elif not ns:
        alto_version = "1.4"
    else:
        alto_version = "unknown"

    for elem in root.iter():
        if _local_name(elem.tag) == "MeasurementUnit" and elem.text:
            unit = elem.text.strip()
            break

    page_el = None
    for elem in root.iter():
        if _local_name(elem.tag) == "Page":
            page_el = elem
            break
    if page_el is None:
        raise ValueError("ALTO XML contains no <Page> element")

    pw = _parse_float(page_el.get("WIDTH"), 0.0)
    ph = _parse_float(page_el.get("HEIGHT"), 0.0)
    pnum = int(_parse_float(page_el.get("PHYSICAL_IMG_NR"), 1.0))

    blocks: List[BlockBox] = []
    block_idx = 0
    for elem in page_el.iter():
        if _local_name(elem.tag) != "TextBlock":
            continue
        block_idx += 1
        bid = elem.get("ID") or f"TB_{block_idx}"
        bx = _parse_float(elem.get("HPOS"))
        by = _parse_float(elem.get("VPOS"))
        bw = _parse_float(elem.get("WIDTH"))
        bh = _parse_float(elem.get("HEIGHT"))

        lines: List[LineBox] = []
        line_idx = 0
        for child in elem:
            if _local_name(child.tag) != "TextLine":
                continue
            line_idx += 1
            lid = child.get("ID") or f"{bid}_L{line_idx}"
            lx = _parse_float(child.get("HPOS"))
            ly = _parse_float(child.get("VPOS"))
            lw = _parse_float(child.get("WIDTH"))
            lh = _parse_float(child.get("HEIGHT"))
            baseline = _parse_float(child.get("BASELINE")) if child.get("BASELINE") is not None else None

            words: List[WordBox] = []
            has_hyp = False
            w_idx = 0
            for item in child:
                lname = _local_name(item.tag)
                if lname == "HYP":
                    has_hyp = True
                elif lname == "String":
                    w_idx += 1
                    sid = item.get("ID") or f"{lid}_S{w_idx}"
                    wx = _parse_float(item.get("HPOS"))
                    wy = _parse_float(item.get("VPOS"))
                    ww = _parse_float(item.get("WIDTH"))
                    wh = _parse_float(item.get("HEIGHT"))
                    wc_str = item.get("WC")
                    wc_val = _parse_float(wc_str) if wc_str is not None else None
                    words.append(
                        WordBox(
                            text=item.get("CONTENT") or "",
                            bbox=BBox(wx, wy, ww, wh),
                            ref=SourceRef("alto", sid, page_num=pnum, issue_id=issue_id),
                            wc=wc_val,
                            cc=item.get("CC"),
                            subs_type=item.get("SUBS_TYPE"),
                            subs_content=item.get("SUBS_CONTENT"),
                            style_refs=item.get("STYLEREFS"),
                        )
                    )
            if words:
                lbbox = BBox(lx, ly, lw, lh)
                if lw <= 0.0 or lh <= 0.0:
                    lbbox = _union_bboxes([w.bbox for w in words]) or lbbox
                lines.append(
                    LineBox(
                        bbox=lbbox,
                        words=tuple(words),
                        ref=SourceRef("alto", lid, page_num=pnum, issue_id=issue_id),
                        block_id=bid,
                        baseline=baseline,
                        has_trailing_hyp=has_hyp,
                    )
                )
        if lines:
            bbbox = BBox(bx, by, bw, bh)
            if bw <= 0.0 or bh <= 0.0:
                bbbox = _union_bboxes([ln.bbox for ln in lines]) or bbbox
            blocks.append(
                BlockBox(
                    bbox=bbbox,
                    lines=tuple(lines),
                    ref=SourceRef("alto", bid, page_num=pnum, issue_id=issue_id),
                )
            )

    # Fall back to <PrintSpace> or content extents when <Page> omits WIDTH/HEIGHT
    if pw <= 0.0 or ph <= 0.0:
        for elem in page_el:
            if _local_name(elem.tag) == "PrintSpace":
                ps_w = _parse_float(elem.get("HPOS"), 0.0) + _parse_float(elem.get("WIDTH"), 0.0)
                ps_h = _parse_float(elem.get("VPOS"), 0.0) + _parse_float(elem.get("HEIGHT"), 0.0)
                if pw <= 0.0 and ps_w > 0.0:
                    pw = ps_w
                if ph <= 0.0 and ps_h > 0.0:
                    ph = ps_h
                break
    if pw <= 0.0 or ph <= 0.0:
        all_boxes = [blk.bbox for blk in blocks] + [w.bbox for blk in blocks for ln in blk.lines for w in ln.words]
        if all_boxes:
            if pw <= 0.0:
                pw = max(b.x1 for b in all_boxes)
            if ph <= 0.0:
                ph = max(b.y1 for b in all_boxes)

    return PageGeometry(
        width=pw,
        height=ph,
        unit=unit,
        blocks=tuple(blocks),
        page_num=pnum,
        alto_version=alto_version,
        namespace=ns,
    )


_ILLEGAL_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def load_poppler_bbox_xml(bbox_xml: str, page_num: int = 1, issue_id: str = "") -> PageGeometry:
    """Parse Poppler `pdftotext -bbox-layout` XML into PageGeometry (units='pt')."""
    cleaned = _ILLEGAL_XML_CTRL_RE.sub("", re.sub(r"<!DOCTYPE[^>]*>", "", bbox_xml or "", flags=re.IGNORECASE)).strip()
    if not cleaned:
        raise ValueError("No <page> element found in Poppler bbox XML")

    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed Poppler bbox XML: {exc}") from exc

    page_els = [el for el in root.iter() if _local_name(el.tag) == "page"]
    if not page_els:
        raise ValueError("No <page> element found in Poppler bbox XML")

    if len(page_els) == 1:
        page_el = page_els[0]
    elif 1 <= page_num <= len(page_els):
        page_el = page_els[page_num - 1]
    else:
        raise ValueError(f"Requested page {page_num} out of range (Poppler bbox XML has {len(page_els)} pages)")

    pw = _parse_float(page_el.get("width"), 0.0)
    ph = _parse_float(page_el.get("height"), 0.0)

    blocks: List[BlockBox] = []
    bi = 0
    for blk_el in page_el.iter():
        if _local_name(blk_el.tag) != "block":
            continue
        bi += 1
        bid = f"P{page_num}_B{bi}"
        bx0 = _parse_float(blk_el.get("xMin"))
        by0 = _parse_float(blk_el.get("yMin"))
        bx1 = _parse_float(blk_el.get("xMax"))
        by1 = _parse_float(blk_el.get("yMax"))

        lines: List[LineBox] = []
        li = 0
        for ln_el in blk_el:
            if _local_name(ln_el.tag) != "line":
                continue
            li += 1
            lid = f"{bid}_L{li}"
            lx0 = _parse_float(ln_el.get("xMin"))
            ly0 = _parse_float(ln_el.get("yMin"))
            lx1 = _parse_float(ln_el.get("xMax"))
            ly1 = _parse_float(ln_el.get("yMax"))

            words: List[WordBox] = []
            wi = 0
            for w_el in ln_el:
                if _local_name(w_el.tag) != "word":
                    continue
                wi += 1
                text = "".join(w_el.itertext()).strip()
                if not text:
                    continue
                wx0 = _parse_float(w_el.get("xMin"))
                wy0 = _parse_float(w_el.get("yMin"))
                wx1 = _parse_float(w_el.get("xMax"))
                wy1 = _parse_float(w_el.get("yMax"))
                words.append(
                    WordBox(
                        text=text,
                        bbox=BBox(wx0, wy0, max(0.0, wx1 - wx0), max(0.0, wy1 - wy0)),
                        ref=SourceRef("poppler_bbox", f"{lid}_W{wi}", page_num=page_num, issue_id=issue_id),
                    )
                )
            if words:
                lines.append(
                    LineBox(
                        bbox=BBox(lx0, ly0, max(0.0, lx1 - lx0), max(0.0, ly1 - ly0)),
                        words=tuple(words),
                        ref=SourceRef("poppler_bbox", lid, page_num=page_num, issue_id=issue_id),
                        block_id=bid,
                    )
                )
        if lines:
            blocks.append(
                BlockBox(
                    bbox=BBox(bx0, by0, max(0.0, bx1 - bx0), max(0.0, by1 - by0)),
                    lines=tuple(lines),
                    ref=SourceRef("poppler_bbox", bid, page_num=page_num, issue_id=issue_id),
                )
            )

    return PageGeometry(width=pw, height=ph, unit="pt", blocks=tuple(blocks), page_num=page_num, dpi=72.0)


def load_poppler_pdf_page(pdf_path: Path, page_num: int = 1, issue_id: str = "") -> PageGeometry:
    """Extract PageGeometry from one page of a PDF via `pdftotext -bbox-layout`."""
    xml_out = subprocess.check_output(
        ["pdftotext", "-bbox-layout", "-f", str(page_num), "-l", str(page_num), str(pdf_path), "-"],
        stderr=subprocess.DEVNULL,
    ).decode("utf-8", errors="replace")
    return load_poppler_bbox_xml(xml_out, page_num=page_num, issue_id=issue_id)


def _parse_hocr_bbox(title: str) -> Optional[BBox]:
    m = re.search(r"bbox\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)", title or "")
    if not m:
        return None
    x0, y0, x1, y1 = (float(g) for g in m.groups())
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        return None
    return BBox(x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))


def _parse_hocr_wconf(title: str) -> Optional[float]:
    m = re.search(r"x_wconf\s+(\d+(?:\.\d+)?)", title or "")
    if not m:
        return None
    raw = m.group(1)
    val = float(raw)
    if not math.isfinite(val):
        return None
    if "." in raw and val <= 1.0:
        return max(0.0, val)
    return max(0.0, min(1.0, round(val / 100.0, 4)))


_HTML_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)


class _HocrNode:
    __slots__ = ("tag", "attrs", "children", "text_parts")

    def __init__(self, tag: str, attrs: Dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: List["_HocrNode"] = []
        self.text_parts: List[str] = []

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return self.attrs.get(key, default)

    def iter(self):
        yield self
        for ch in self.children:
            yield from ch.iter()

    def itertext(self):
        for part in self.text_parts:
            yield part
        for ch in self.children:
            yield from ch.itertext()


class _HocrTreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _HocrNode("document", {})
        self._stack: List[_HocrNode] = [self.root]

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        node = _HocrNode(t, {k.lower(): (v or "") for k, v in attrs})
        self._stack[-1].children.append(node)
        if t not in _HTML_VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        node = _HocrNode(t, {k.lower(): (v or "") for k, v in attrs})
        self._stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == t:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if data:
            self._stack[-1].text_parts.append(data)


def load_hocr_geometry(hocr_path_or_text: Path | str, page_num: int = 1, issue_id: str = "") -> PageGeometry:
    """Parse hOCR HTML5/XHTML (`ocr_page`, `ocr_carea`, `ocr_line`, `ocrx_word`) into PageGeometry."""
    text = hocr_path_or_text.read_text(encoding="utf-8") if isinstance(hocr_path_or_text, Path) else hocr_path_or_text
    cleaned = re.sub(r"<!DOCTYPE[^>]*>", "", text or "", flags=re.IGNORECASE).strip()

    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError:
        builder = _HocrTreeBuilder()
        builder.feed(text or "")
        builder.close()
        root = builder.root

    page_el = None
    for el in root.iter():
        cls = (el.get("class") or "").split()
        if "ocr_page" in cls:
            page_el = el
            break
    if page_el is None:
        raise ValueError("hOCR document contains no element with class 'ocr_page'")

    pb = _parse_hocr_bbox(page_el.get("title") or "") or BBox(0.0, 0.0, 0.0, 0.0)
    blocks: List[BlockBox] = []

    area_els = [el for el in page_el.iter() if "ocr_carea" in (el.get("class") or "").split()]
    if not area_els:
        area_els = [page_el]

    for bi, area in enumerate(area_els, 1):
        bid = area.get("id") or f"block_{bi}"
        ab = _parse_hocr_bbox(area.get("title") or "") or pb
        lines: List[LineBox] = []
        line_els = [el for el in area.iter() if "ocr_line" in (el.get("class") or "").split()]
        for li, lel in enumerate(line_els, 1):
            lid = lel.get("id") or f"{bid}_line_{li}"
            lb = _parse_hocr_bbox(lel.get("title") or "") or ab
            words: List[WordBox] = []
            for wi, wel in enumerate(lel.iter(), 1):
                if "ocrx_word" not in (wel.get("class") or "").split():
                    continue
                wtxt = "".join(wel.itertext()).strip()
                wb = _parse_hocr_bbox(wel.get("title") or "")
                if not wtxt or wb is None:
                    continue
                wid = wel.get("id") or f"{lid}_word_{wi}"
                words.append(
                    WordBox(
                        text=wtxt,
                        bbox=wb,
                        ref=SourceRef("hocr", wid, page_num=page_num, issue_id=issue_id),
                        wc=_parse_hocr_wconf(wel.get("title") or ""),
                    )
                )
            if words:
                if lb.w <= 0.0 or lb.h <= 0.0:
                    lb = _union_bboxes([w.bbox for w in words]) or lb
                lines.append(
                    LineBox(
                        bbox=lb,
                        words=tuple(words),
                        ref=SourceRef("hocr", lid, page_num=page_num, issue_id=issue_id),
                        block_id=bid,
                    )
                )
        if lines:
            if ab.w <= 0.0 or ab.h <= 0.0:
                ab = _union_bboxes([ln.bbox for ln in lines]) or ab
            blocks.append(
                BlockBox(
                    bbox=ab,
                    lines=tuple(lines),
                    ref=SourceRef("hocr", bid, page_num=page_num, issue_id=issue_id),
                )
            )

    pw, ph = pb.w, pb.h
    if pw <= 0.0 or ph <= 0.0:
        all_boxes = [blk.bbox for blk in blocks] + [w.bbox for blk in blocks for ln in blk.lines for w in ln.words]
        if all_boxes:
            if pw <= 0.0:
                pw = max(b.x1 for b in all_boxes)
            if ph <= 0.0:
                ph = max(b.y1 for b in all_boxes)

    return PageGeometry(width=pw, height=ph, unit="pixel", blocks=tuple(blocks), page_num=page_num)
