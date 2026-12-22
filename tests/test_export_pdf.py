"""Regression tests for flow, spatial, and auto searchable PDF export."""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from export_pdf import build_searchable_pdf, fit_text_to_page
from geometry import load_alto_geometry


def _make_blank_scan(path: Path, size: tuple[int, int] = (1200, 1800)) -> Path:
    im = Image.new("RGB", size, color=(245, 240, 230))
    im.save(path, format="JPEG", dpi=(150, 150))
    return path


def test_flow_mode_exact_3mode_parity_including_hyphens_and_blank_page(tmp_path: Path):
    img1 = _make_blank_scan(tmp_path / "p1.jpg")
    img2 = _make_blank_scan(tmp_path / "p2.jpg")
    out_pdf = tmp_path / "out_flow.pdf"

    # Deliberately include trailing-hyphen tokens and headings that previously broke default pdftotext
    text1 = (
        "ГЛАС ЦРНОГОРЦА — Цетиње, 1880.\n"
        "Аустро- Угарска и Црна Гора у споразуму око границе. "
        "вла- Фусноте и ути- ПОДЛИСТАК сачувани без спајања! "
        "Ово је дужи тестни пасус са ћирилицом, латиницом (Mauthausen, Đurđevdan) и бројевима 1875–1940.\n"
    ) * 12

    ver = build_searchable_pdf([img1, img2], [text1, ""], out_pdf, dpi=150.0, mode="flow")
    assert ver["passed"] is True
    assert ver["page_count_ok"] is True
    assert ver["blank_page_violations"] == 0
    assert ver["out_of_bounds_words"] == 0
    assert ver["exact_ordered_parity_pages"] == {"default": 2, "raw": 2, "layout": 2}
    assert ver["recovery_pct"] == 100.0


def test_impossible_fit_raises_instead_of_silent_overflow():
    huge = ("Београдске новине 1916. " * 2000).strip()
    with pytest.raises(ValueError, match="cannot fit"):
        fit_text_to_page(huge, page_w=56.0, page_h=56.0, margin=24.0)


def test_invalid_dpi_rejected(tmp_path: Path):
    img = _make_blank_scan(tmp_path / "p1.jpg")
    with pytest.raises(ValueError, match="DPI"):
        build_searchable_pdf([img], ["Тест"], tmp_path / "bad.pdf", dpi=-10.0)


def test_spatial_mode_places_words_inside_alto_boxes(tmp_path: Path):
    img = _make_blank_scan(tmp_path / "p1.jpg", size=(1000, 1400))
    alto_xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1400"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1400">
<TextBlock ID="B1" HPOS="50" VPOS="60" WIDTH="800" HEIGHT="200">
  <TextLine ID="L1" HPOS="50" VPOS="60" WIDTH="700" HEIGHT="40">
    <String ID="S1" HPOS="50" VPOS="60" WIDTH="180" HEIGHT="36" CONTENT="Правда"/>
    <String ID="S2" HPOS="260" VPOS="60" WIDTH="200" HEIGHT="36" CONTENT="Београд"/>
    <String ID="S3" HPOS="490" VPOS="60" WIDTH="140" HEIGHT="36" CONTENT="1908."/>
  </TextLine>
  <TextLine ID="L2" HPOS="50" VPOS="120" WIDTH="700" HEIGHT="40">
    <String ID="S4" HPOS="50" VPOS="120" WIDTH="240" HEIGHT="36" CONTENT="Трстеник"/>
    <String ID="S5" HPOS="320" VPOS="120" WIDTH="240" HEIGHT="36" CONTENT="Алимпић"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    geom = load_alto_geometry(alto_xml)
    out_pdf = tmp_path / "spatial.pdf"
    ver = build_searchable_pdf([img], [""], out_pdf, dpi=150.0, mode="spatial", page_geometries=[geom])

    assert ver["passed"] is True
    assert ver["out_of_bounds_words"] == 0
    assert ver["spatial_median_iou"] >= 0.70
    assert ver["page_modes"] == ["spatial"]


def test_spatial_mode_mm10_units_and_right_edge_narrow_box(tmp_path: Path):
    img = _make_blank_scan(tmp_path / "p1.jpg", size=(1000, 1400))
    alto_mm10 = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Description><MeasurementUnit>mm10</MeasurementUnit></Description>
<Layout><Page ID="P1" WIDTH="2000" HEIGHT="2800"><PrintSpace HPOS="0" VPOS="0" WIDTH="2000" HEIGHT="2800">
<TextBlock ID="B1" HPOS="50" VPOS="60" WIDTH="1940" HEIGHT="400">
  <TextLine ID="L1" HPOS="50" VPOS="60" WIDTH="1940" HEIGHT="90">
    <String ID="S1" HPOS="50" VPOS="60" WIDTH="360" HEIGHT="80" CONTENT="Цетиње"/>
    <String ID="S2" HPOS="1920" VPOS="60" WIDTH="70" HEIGHT="80" CONTENT="1890."/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    geom = load_alto_geometry(alto_mm10)
    assert geom.unit == "mm10"
    out_pdf = tmp_path / "spatial_mm10.pdf"
    ver = build_searchable_pdf([img], [""], out_pdf, dpi=150.0, mode="spatial", page_geometries=[geom])
    assert ver["passed"] is True
    assert ver["out_of_bounds_words"] == 0
    assert ver["recovery_pct"] == 100.0


def test_auto_mode_uses_spatial_when_ge_90pct_and_falls_back_to_flow_otherwise(tmp_path: Path):
    img1 = _make_blank_scan(tmp_path / "p1.jpg", size=(1000, 1400))
    img2 = _make_blank_scan(tmp_path / "p2.jpg", size=(1000, 1400))
    full_alto = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1400"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1400">
<TextBlock ID="B1" HPOS="50" VPOS="60" WIDTH="800" HEIGHT="200">
  <TextLine ID="L1" HPOS="50" VPOS="60" WIDTH="700" HEIGHT="40">
    <String ID="S1" HPOS="50" VPOS="60" WIDTH="180" HEIGHT="36" CONTENT="Правда"/>
    <String ID="S2" HPOS="260" VPOS="60" WIDTH="200" HEIGHT="36" CONTENT="Београд"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    partial_alto = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P2" WIDTH="1000" HEIGHT="1400"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1400">
<TextBlock ID="B1" HPOS="50" VPOS="60" WIDTH="800" HEIGHT="200">
  <TextLine ID="L1" HPOS="50" VPOS="60" WIDTH="700" HEIGHT="40">
    <String ID="S1" HPOS="50" VPOS="60" WIDTH="180" HEIGHT="36" CONTENT="Правда"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    g1 = load_alto_geometry(full_alto)
    g2 = load_alto_geometry(partial_alto)
    out_pdf = tmp_path / "auto.pdf"
    ver = build_searchable_pdf(
        [img1, img2],
        ["Правда Београд", "Правда Београд доноси нове вијести из Србије и Црне Горе"],
        out_pdf,
        dpi=150.0,
        mode="auto",
        page_geometries=[g1, g2],
    )
    assert ver["passed"] is True
    assert ver["page_modes"] == ["spatial", "flow"]
    assert ver["recovery_pct"] == 100.0
    assert ver["out_of_bounds_words"] == 0


def test_export_pdf_boundary_inputs_and_cli_partial_flags(tmp_path: Path):
    img = _make_blank_scan(tmp_path / "p1.jpg")
    with pytest.raises(ValueError, match="DPI"):
        build_searchable_pdf([img], ["Тест"], tmp_path / "inf.pdf", dpi=math.inf)
    with pytest.raises(ValueError, match="DPI"):
        build_searchable_pdf([img], ["Тест"], tmp_path / "nan.pdf", dpi=math.nan)
    with pytest.raises(ValueError, match="At least one"):
        build_searchable_pdf([], [], tmp_path / "empty.pdf")
    with pytest.raises(ValueError, match="margin"):
        fit_text_to_page("Тест", page_w=400.0, page_h=600.0, margin=-5.0)

    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_pdf.py"), "--verify-pdf", str(tmp_path / "missing.pdf")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
