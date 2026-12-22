"""Regression tests for byte-level structure-preserving ALTO XML rewriting."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from alto_rewrite import (
    align_geometry_to_vision,
    patch_alto_bytes,
    rewrite_alto_file,
    verify_structure_unchanged,
)
from geometry import load_alto_geometry, load_hocr_geometry, load_poppler_bbox_xml

# Realistic bare-tag ALTO 1.4 in mm10 (matching Bnl Viewer's own sample structure)
SAMPLE_ALTO_14 = """<?xml version="1.0" encoding="UTF-8"?>
<alto>
  <Description>
    <MeasurementUnit>mm10</MeasurementUnit>
  </Description>
  <Layout>
    <Page ID="P1" PHYSICAL_IMG_NR="1" WIDTH="2800" HEIGHT="4200">
      <PrintSpace HPOS="0" VPOS="0" WIDTH="2800" HEIGHT="4200">
        <TextBlock ID="P1_TB00001" HPOS="100" VPOS="100" WIDTH="1200" HEIGHT="600">
          <TextLine ID="P1_TL00001" HPOS="100" VPOS="100" WIDTH="1100" HEIGHT="60">
            <String ID="P1_ST00001" HPOS="100" VPOS="100" WIDTH="200" HEIGHT="55" CONTENT="Књаза" WC="0.82" CC="01000"/>
            <SP WIDTH="20" VPOS="100" HPOS="300"/>
            <String ID="P1_ST00002" HPOS="320" VPOS="100" WIDTH="220" HEIGHT="55" CONTENT="Пиколе" WC="0.41" CC="900000"/>
            <SP WIDTH="20" VPOS="100" HPOS="540"/>
            <String ID="P1_ST00003" HPOS="560" VPOS="100" WIDTH="260" HEIGHT="55" CONTENT="прокла" SUBS_TYPE="HypPart1" SUBS_CONTENT="прокламац1ја" WC="0.65"/>
            <HYP CONTENT="-" HPOS="820" VPOS="100" WIDTH="18" HEIGHT="55"/>
          </TextLine>
          <TextLine ID="P1_TL00002" HPOS="100" VPOS="180" WIDTH="1100" HEIGHT="60">
            <String ID="P1_ST00004" HPOS="100" VPOS="180" WIDTH="240" HEIGHT="55" CONTENT="мац1ја" SUBS_TYPE="HypPart2" SUBS_CONTENT="прокламац1ја" WC="0.52"/>
            <SP WIDTH="20" VPOS="180" HPOS="340"/>
            <String ID="P1_ST00005" HPOS="360" VPOS="180" WIDTH="240" HEIGHT="55" CONTENT="грађанима" WC="0.90"/>
            <SP WIDTH="20" VPOS="180" HPOS="600"/>
            <String ID="P1_ST00006" HPOS="620" VPOS="180" WIDTH="260" HEIGHT="55" CONTENT="Цетиња" WC="0.91"/>
          </TextLine>
        </TextBlock>
      </PrintSpace>
    </Page>
  </Layout>
</alto>
""".encode("utf-8")


def test_noop_patch_is_byte_identical():
    patched = patch_alto_bytes(SAMPLE_ALTO_14, {})
    assert patched == SAMPLE_ALTO_14


def test_rewrite_preserves_alto14_structure_units_and_hyphens(tmp_path: Path):
    in_p = tmp_path / "page1.xml"
    out_p = tmp_path / "page1_out.xml"
    sidecar_p = tmp_path / "page1_sidecar.json"
    in_p.write_bytes(SAMPLE_ALTO_14)

    vision = "Књаза Николе прокламација грађанима Цетиња"
    receipt = rewrite_alto_file(in_p, vision, out_p, sidecar_out=sidecar_p, min_coverage=0.80)

    assert receipt["gate_passed"] is True
    assert receipt["structure_invariant"] is True
    assert receipt["alto_version"] == "1.4"
    assert receipt["measurement_unit"] == "mm10"
    assert receipt["hyphen_pairs_restored"] == 1

    raw_out = out_p.read_bytes()
    ok, _, _ = verify_structure_unchanged(SAMPLE_ALTO_14, raw_out)
    assert ok

    root = ET.fromstring(raw_out)
    # Bare tag names preserved (no namespace prefix added) & zero Polygon injected
    assert root.tag == "alto"
    assert list(root.iter("Polygon")) == []
    assert len(list(root.iter("HYP"))) == 1

    by_id = {s.get("ID"): s for s in root.iter("String")}
    # Unchanged string keeps its original WC/CC intact
    assert by_id["P1_ST00001"].get("CONTENT") == "Књаза"
    assert by_id["P1_ST00001"].get("WC") == "0.82"
    # Corrected string updates CONTENT and drops stale WC/CC
    assert by_id["P1_ST00002"].get("CONTENT") == "Николе"
    assert by_id["P1_ST00002"].get("WC") is None
    assert by_id["P1_ST00002"].get("CC") is None
    # Hyphenated pair restores both halves AND SUBS_CONTENT
    assert by_id["P1_ST00003"].get("SUBS_CONTENT") == "прокламација"
    assert by_id["P1_ST00004"].get("SUBS_CONTENT") == "прокламација"
    assert (by_id["P1_ST00003"].get("CONTENT") + by_id["P1_ST00004"].get("CONTENT")) == "прокламација"

    sc = json.loads(sidecar_p.read_text(encoding="utf-8"))
    assert sc["changed_alto_strings"] >= 2


def test_split_boxes_one_token_never_duplicates_word():
    """Astra P0 regression: two baseline boxes 'Бео' + 'град' vs Vision 'Београд' must NEVER output 'Београд Београд'."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="100" HEIGHT="35" CONTENT="Новине"/>
    <String ID="S2" HPOS="120" VPOS="10" WIDTH="80" HEIGHT="35" CONTENT="Бео"/>
    <String ID="S3" HPOS="205" VPOS="10" WIDTH="90" HEIGHT="35" CONTENT="град"/>
    <String ID="S4" HPOS="310" VPOS="10" WIDTH="140" HEIGHT="35" CONTENT="објављују"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    geom = load_alto_geometry(xml)
    plan = align_geometry_to_vision(geom, "Новине Београд објављују")
    vals = [a["new_content"] for a in plan["assignments"].values()]
    assert vals.count("Београд") <= 1
    # Conservative N:1 guard logs the split-box case rather than repeating 'Београд' in S2 and S3
    assert len(plan["skipped_cases"]) == 1
    assert plan["skipped_cases"][0]["vision_token"] == "Београд"


def test_duplicate_headings_consume_vision_token_at_most_once():
    """Astra P0 regression: two identical baseline headings vs ONE Vision heading must place it at most once."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="200">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="ПРЕТПЛАТА"/>
    <String ID="S2" HPOS="220" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="ЗА"/>
    <String ID="S3" HPOS="430" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="СРБИЈУ"/>
  </TextLine>
  <TextLine ID="L2" HPOS="10" VPOS="80" WIDTH="900" HEIGHT="40">
    <String ID="S4" HPOS="10" VPOS="80" WIDTH="200" HEIGHT="35" CONTENT="ПРЕТПЛАТА"/>
    <String ID="S5" HPOS="220" VPOS="80" WIDTH="200" HEIGHT="35" CONTENT="ЗА"/>
    <String ID="S6" HPOS="430" VPOS="80" WIDTH="200" HEIGHT="35" CONTENT="СРБИЈУ"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    geom = load_alto_geometry(xml)
    plan = align_geometry_to_vision(geom, "ПРЕТПЛАТА ЗА СРБИЈУ")
    assert plan["placed_tokens"] == 3
    matched_ids = set(plan["assignments"].keys())
    # Only one of the two lines may claim the single Vision heading
    assert not ({"S1", "S4"} <= matched_ids)


def test_cross_script_alignment_writes_native_vision_script(tmp_path: Path):
    """Latin baseline OCR matched to Cyrillic Vision transcript writes Cyrillic back cleanly."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="Beogradske"/>
    <String ID="S2" HPOS="220" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="novine"/>
    <String ID="S3" HPOS="430" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="izlaze"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    in_p = tmp_path / "lat.xml"
    out_p = tmp_path / "cyr.xml"
    in_p.write_bytes(xml)
    rec = rewrite_alto_file(in_p, "Београдске новине излазе", out_p, min_coverage=0.80)
    assert rec["gate_passed"] is True
    by_id = {s.get("ID"): s.get("CONTENT") for s in ET.fromstring(out_p.read_bytes()).iter("String")}
    assert by_id == {"S1": "Београдске", "S2": "новине", "S3": "излазе"}


def test_weak_coverage_page_left_byte_identical(tmp_path: Path):
    in_p = tmp_path / "weak.xml"
    out_p = tmp_path / "weak_out.xml"
    in_p.write_bytes(SAMPLE_ALTO_14)
    rec = rewrite_alto_file(in_p, "Сасвим други текст који нема никакве везе са скеном", out_p, min_coverage=0.85)
    assert rec["gate_passed"] is False
    assert rec["byte_identical_noop"] is True
    assert out_p.read_bytes() == SAMPLE_ALTO_14


def test_geometry_alto_composed_block_missing_dims_and_non_pixel_units():
    """ALTO v4 namespaced with <ComposedBlock>, missing Page/Line WIDTH/HEIGHT, inch1200 units, and NaN WC."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#">
  <Description><MeasurementUnit>inch1200</MeasurementUnit></Description>
  <Layout>
    <Page ID="P1" PHYSICAL_IMG_NR="1">
      <PrintSpace HPOS="0" VPOS="0">
        <ComposedBlock ID="CB1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="300">
          <TextBlock ID="TB1" HPOS="20" VPOS="20">
            <TextLine ID="TL1" HPOS="20" VPOS="20">
              <String ID="S1" HPOS="20" VPOS="20" WIDTH="180" HEIGHT="40" CONTENT="Правда" WC="NaN"/>
              <String ID="S2" HPOS="220" VPOS="20" WIDTH="200" HEIGHT="40" CONTENT="Београд" WC="0.91"/>
            </TextLine>
          </TextBlock>
        </ComposedBlock>
      </PrintSpace>
    </Page>
  </Layout>
</alto>""".encode("utf-8")
    geom = load_alto_geometry(xml)
    assert geom.alto_version == "4"
    assert geom.unit == "inch1200"
    assert geom.width == 420.0
    assert geom.height == 60.0
    assert len(geom.words) == 2
    assert geom.lines[0].bbox.w == 400.0
    assert geom.blocks[0].bbox.w == 400.0
    assert geom.words[0].wc == 0.0  # NaN sanitized to finite default


def test_geometry_poppler_xml_entities_and_multipage():
    xml = """<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml">
<body><doc>
  <page width="500.0" height="700.0">
    <flow><block xMin="10" yMin="10" xMax="200" yMax="40">
      <line xMin="10" yMin="10" xMax="200" yMax="40">
        <word xMin="10" yMin="10" xMax="100" yMax="40">PageOne</word>
      </line>
    </block></flow>
  </page>
  <page width="600.0" height="800.0">
    <flow><block xMin="15" yMin="20" xMax="250" yMax="60">
      <line xMin="15" yMin="20" xMax="250" yMax="60">
        <word xMin="15" yMin="20" xMax="120" yMax="60">A&amp;B\x0c</word>
        <word xMin="130" yMin="20" xMax="250" yMax="60">&lt;Цетиње&gt;</word>
      </line>
    </block></flow>
  </page>
</doc></body></html>"""
    g2 = load_poppler_bbox_xml(xml, page_num=2)
    assert g2.width == 600.0 and g2.height == 800.0
    assert [w.text for w in g2.words] == ["A&B", "<Цетиње>"]


def test_geometry_hocr_html5_void_tags_and_wconf_one():
    hocr = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="ocr-system" content="tesseract"></head>
<body>
  <div class="ocr_page" id="page_1" title="image scan.tif">
    <div class="ocr_carea" id="block_1" title="bbox 10 10 300 80">
      <span class="ocr_line" id="line_1" title="bbox 10 10 300 50">
        <span class="ocrx_word" id="w1" title="bbox 10 10 120 50; x_wconf 1">Глас&nbsp;</span><br>
        <span class="ocrx_word" id="w2" title="bbox 140 10 290 50; x_wconf 0.85">Црногорца</span>
      </span>
    </div>
  </div>
</body></html>"""
    geom = load_hocr_geometry(hocr)
    assert geom.width == 300.0 and geom.height == 80.0
    assert [w.text for w in geom.words] == ["Глас", "Црногорца"]
    assert geom.words[0].wc == 0.01  # x_wconf 1 is 1%, NEVER 100%!
    assert geom.words[1].wc == 0.85


def test_patch_utf8_bom_latin1_and_utf16_encodings():
    base_str = (
        '<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000">'
        '<PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">'
        '<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">'
        '<TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">'
        '<String ID="S1" HPOS="10" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="Caf\u00e9" WC="0.5"/>'
        '</TextLine></TextBlock></PrintSpace></Page></Layout></alto>'
    )
    # 1) UTF-8 with BOM
    utf8_bom = b"\xef\xbb\xbf" + ('<?xml version="1.0" encoding="UTF-8"?>' + base_str).encode("utf-8")
    out_bom = patch_alto_bytes(utf8_bom, {"S1": {"CONTENT": "Цетиње"}})
    assert out_bom.startswith(b"\xef\xbb\xbf")
    assert verify_structure_unchanged(utf8_bom, out_bom)[0]
    assert next(ET.fromstring(out_bom).iter("String")).get("CONTENT") == "Цетиње"

    # 2) ISO-8859-1 patched with Serbian Cyrillic (via valid XML char refs)
    latin1 = ('<?xml version="1.0" encoding="ISO-8859-1"?>' + base_str).encode("iso-8859-1")
    out_l1 = patch_alto_bytes(latin1, {"S1": {"CONTENT": "Књаз"}})
    assert b'encoding="ISO-8859-1"' in out_l1
    assert verify_structure_unchanged(latin1, out_l1)[0]
    assert next(ET.fromstring(out_l1).iter("String")).get("CONTENT") == "Књаз"

    # 3) UTF-16-LE with BOM
    utf16 = ('<?xml version="1.0" encoding="UTF-16"?>' + base_str).encode("utf-16")
    out_u16 = patch_alto_bytes(utf16, {"S1": {"CONTENT": "Никшић"}})
    assert out_u16.startswith(b"\xff\xfe")
    assert verify_structure_unchanged(utf16, out_u16)[0]
    assert next(ET.fromstring(out_u16).iter("String")).get("CONTENT") == "Никшић"


def test_patch_idless_strings_single_quotes_wc_in_content_and_escaping(tmp_path: Path):
    """Patching must handle ID-less <String>, single quotes, spaced '=', XML escaping, <ALTERNATIVE>, and WC inside CONTENT."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String HPOS="10" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT = 'Beogradske' WC='0.41' CC='900'/>
    <String ID="S2" HPOS="220" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="novine" WC="0.50"><ALTERNATIVE>novina</ALTERNATIVE></String>
    <String ID="S3" HPOS="430" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="izlaze" WC="0.88"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    # 1) Direct byte patch testing WC='0.5' literally inside CONTENT and XML special chars
    special_val = """A & B <C> "D" WC='0.5' CC='9'"""
    patched = patch_alto_bytes(xml, {"L1_S1": {"CONTENT": special_val}, "S2": {"CONTENT": "новине"}})
    assert verify_structure_unchanged(xml, patched)[0]
    strs = list(ET.fromstring(patched).iter("String"))
    assert strs[0].get("CONTENT") == special_val
    assert strs[0].get("WC") is None and strs[0].get("CC") is None
    assert strs[1].get("CONTENT") == "новине"
    assert strs[1].get("WC") is None
    assert strs[1][0].tag == "ALTERNATIVE" and strs[1][0].text == "novina"
    assert strs[2].get("WC") == "0.88"  # untouched string keeps WC

    # 2) Full end-to-end rewrite_alto_file on ID-less <String>
    in_p = tmp_path / "idless.xml"
    out_p = tmp_path / "idless_out.xml"
    in_p.write_bytes(xml)
    rec = rewrite_alto_file(in_p, "Београдске новине излазе", out_p, min_coverage=0.80)
    assert rec["gate_passed"] is True
    out_strs = [s.get("CONTENT") for s in ET.fromstring(out_p.read_bytes()).iter("String")]
    assert out_strs == ["Београдске", "новине", "излазе"]


def test_hyphen_pair_populates_missing_subs_content_and_three_box_n_to_1_guard(tmp_path: Path):
    # HypPart1 / HypPart2 WITHOUT pre-existing SUBS_CONTENT should receive SUBS_CONTENT
    xml_hyp = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="200">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="Књаза"/>
    <String ID="S2" HPOS="220" VPOS="10" WIDTH="200" HEIGHT="35" CONTENT="прокла" SUBS_TYPE="HypPart1" WC="0.4"/>
    <HYP CONTENT="-" HPOS="420" VPOS="10" WIDTH="10" HEIGHT="35"/>
  </TextLine>
  <TextLine ID="L2" HPOS="10" VPOS="60" WIDTH="900" HEIGHT="40">
    <String ID="S3" HPOS="10" VPOS="60" WIDTH="200" HEIGHT="35" CONTENT="мац1ја" SUBS_TYPE="HypPart2" WC="0.4"/>
    <String ID="S4" HPOS="220" VPOS="60" WIDTH="200" HEIGHT="35" CONTENT="Цетиња"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    in_p = tmp_path / "hyp.xml"
    out_p = tmp_path / "hyp_out.xml"
    in_p.write_bytes(xml_hyp)
    rec = rewrite_alto_file(in_p, "Књаза прокламација Цетиња", out_p, min_coverage=0.80)
    assert rec["hyphen_pairs_restored"] == 1
    by_id = {s.get("ID"): s for s in ET.fromstring(out_p.read_bytes()).iter("String")}
    assert by_id["S2"].get("SUBS_CONTENT") == "прокламација"
    assert by_id["S3"].get("SUBS_CONTENT") == "прокламација"

    # 3-box split N:1 ('Бе' + 'ог' + 'рад' vs 'Београд') must be skipped cleanly, never stuffed into box 3
    xml_3 = """<?xml version="1.0" encoding="UTF-8"?>
<alto><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace HPOS="0" VPOS="0" WIDTH="1000" HEIGHT="1000">
<TextBlock ID="B1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="100">
  <TextLine ID="L1" HPOS="10" VPOS="10" WIDTH="900" HEIGHT="40">
    <String ID="S1" HPOS="10" VPOS="10" WIDTH="100" HEIGHT="35" CONTENT="Новине"/>
    <String ID="S2" HPOS="120" VPOS="10" WIDTH="60" HEIGHT="35" CONTENT="Бе"/>
    <String ID="S3" HPOS="185" VPOS="10" WIDTH="60" HEIGHT="35" CONTENT="ог"/>
    <String ID="S4" HPOS="250" VPOS="10" WIDTH="80" HEIGHT="35" CONTENT="рад"/>
    <String ID="S5" HPOS="340" VPOS="10" WIDTH="140" HEIGHT="35" CONTENT="објављују"/>
  </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>""".encode("utf-8")
    plan = align_geometry_to_vision(load_alto_geometry(xml_3), "Новине Београд објављују")
    assert all(a["new_content"] != "Београд" for a in plan["assignments"].values())
    assert len(plan["skipped_cases"]) == 1
    assert set(plan["skipped_cases"][0]["string_ids"]) == {"S2", "S3", "S4"}


def test_min_coverage_validation_and_align_alto_cli(tmp_path: Path):
    in_p = tmp_path / "p.xml"
    out_p = tmp_path / "out.xml"
    txt_p = tmp_path / "v.txt"
    in_p.write_bytes(SAMPLE_ALTO_14)
    txt_p.write_text("Књаза Николе прокламација грађанима Цетиња", encoding="utf-8")

    for bad in (-0.1, 1.5, math.nan, math.inf):
        with pytest.raises(ValueError, match="min_coverage"):
            rewrite_alto_file(in_p, "текст", out_p, min_coverage=bad)

    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "align_alto.py"), "--alto", str(in_p), "--vision-txt", str(txt_p), "--out", str(out_p)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["gate_passed"] is True
