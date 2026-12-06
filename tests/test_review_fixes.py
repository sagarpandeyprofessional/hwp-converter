"""Regression tests for defects found in the 2026-12-06 adversarial review."""
import shutil
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pymupdf
import pytest

from hwp2pdf import hwpx_html, safety
from hwp2pdf.cli import main
from hwp2pdf.hwp_html import page_rule
from hwp2pdf.verify import check_pdf, missing_text

FIXTURES = Path(__file__).parent / "fixtures"
HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HP = f"{{{HP_NS}}}"


def edited_hwpx(tmp_path, name, header=None, section=None):
    """Copy the syllabus fixture, applying text edits to header.xml and section0.xml."""
    out = tmp_path / name
    with zipfile.ZipFile(FIXTURES / "syllabus.hwpx") as src, zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == "Contents/header.xml" and header:
                data = header(data.decode()).encode()
            if item.filename == "Contents/section0.xml" and section:
                data = section(data.decode()).encode()
            dst.writestr(item, data)
    return out


def render(contents_dir, tmp_path):
    page = tmp_path / "page.html"
    hwpx_html.hwpx_to_html(contents_dir, page)
    return page.read_text(encoding="utf-8")


def cell_xml(col, width, colspan=1, inner=""):
    sub = f"<hp:subList><hp:p><hp:run>{inner}</hp:run></hp:p></hp:subList>" if inner else ""
    return (f'<hp:tc><hp:cellAddr colAddr="{col}"/><hp:cellSpan colSpan="{colspan}" rowSpan="1"/>'
            f'<hp:cellSz width="{width}"/>{sub}</hp:tc>')


def test_nested_table_widths_do_not_leak_into_the_outer_table():
    inner = f'<hp:tbl colCnt="2"><hp:tr>{cell_xml(0, 7)}{cell_xml(1, 3)}</hp:tr></hp:tbl>'
    outer = ET.fromstring(
        f'<hp:tbl xmlns:hp="{HP_NS}" colCnt="2"><hp:tr>{cell_xml(0, 100, colspan=2, inner=inner)}</hp:tr>'
        f"<hp:tr>{cell_xml(0, 60)}{cell_xml(1, 40)}</hp:tr></hp:tbl>")
    assert hwpx_html.column_widths(outer, 2) == (
        '<colgroup><col style="width:60.000%"><col style="width:40.000%"></colgroup>')


def test_line_breaks_and_tabs_survive():
    t = ET.fromstring(f'<hp:t xmlns:hp="{HP_NS}">성명<hp:lineBreak/>홍길동<hp:tab/>끝</hp:t>')
    assert hwpx_html.run_text(t) == "성명\n홍길동\t끝"


def test_sections_sort_by_number(tmp_path):
    for n in (0, 1, 2, 10):
        (tmp_path / f"section{n}.xml").write_text("<x/>")
    assert [f.name for f in hwpx_html.section_files(tmp_path)][-2:] == ["section2.xml", "section10.xml"]


def test_header_text_is_drawn(tmp_path):
    header = (f'<hp:ctrl><hp:header><hp:subList><hp:p paraPrIDRef="0"><hp:run charPrIDRef="0">'
              f"<hp:t>머리말테스트</hp:t></hp:run></hp:p></hp:subList></hp:header></hp:ctrl>")
    src = edited_hwpx(tmp_path, "h.hwpx", section=lambda s: s.replace("<hp:t>강의계획서</hp:t>",
                                                                      "<hp:t>강의계획서</hp:t>" + header, 1))
    assert main([str(src)]) == 0
    assert "머리말테스트" in "".join(p.get_text() for p in pymupdf.open(src.with_suffix(".pdf")))


@pytest.mark.parametrize("payload", [
    '#000000&quot;&gt;&lt;iframe src=&quot;file:///etc/hosts&quot;&gt;&lt;/iframe&gt;',
    "url(http://127.0.0.1:9/beacon)",
])
def test_style_values_cannot_inject_markup_or_urls(tmp_path, payload):
    src = edited_hwpx(tmp_path, "x.hwpx", header=lambda h: h.replace('textColor="#000000"', f'textColor="{payload}"'))
    page = render(safety.unpack_hwpx(src, tmp_path / "u"), tmp_path)
    assert "<iframe" not in page and "url(" not in page
    assert "default-src 'none'" in page


def test_zip_bomb_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(safety, "MAX_UNPACKED_BYTES", 1000)
    with pytest.raises(ValueError, match="inflates"):
        safety.unpack_hwpx(FIXTURES / "syllabus.hwpx", tmp_path / "u")


def test_landscape_hwpx_prints_on_landscape_a4(tmp_path):
    src = edited_hwpx(tmp_path, "l.hwpx", section=lambda s: s.replace('landscape="WIDELY"', 'landscape="NARROWLY"'))
    page = render(safety.unpack_hwpx(src, tmp_path / "u"), tmp_path)
    assert "size:A4 landscape" in page


def test_hwp_margins_apply_to_every_page():
    css = (".Section-0 { width: 210mm; } .Section-0 .HeaderPageFooter { margin-top: 15mm; margin-right: 20mm;"
           " margin-bottom: 15mm; margin-left: 20mm; } .Section-0 .Page { padding-top: 10mm; padding-bottom: 10mm; }")
    assert page_rule(css) == "@page{size:A4;margin:25.00mm 20.00mm 25.00mm 20.00mm}"


def test_same_named_inputs_get_separate_pdfs(tmp_path):
    for d in ("d1", "d2"):
        (tmp_path / d).mkdir()
        shutil.copy(FIXTURES / "syllabus.hwpx", tmp_path / d / "a.hwpx")
    assert main([str(tmp_path / "d1/a.hwpx"), str(tmp_path / "d2/a.hwpx"), "-o", str(tmp_path / "out")]) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["a.hwpx.pdf", "a.pdf"]


def one_page_pdf(tmp_path, draw):
    doc = pymupdf.open()
    page = doc.new_page(width=595.3, height=841.9)
    draw(page)
    path = tmp_path / "t.pdf"
    doc.save(path)
    return path


def test_a_cropped_repeat_is_counted_as_missing(tmp_path):
    pdf = one_page_pdf(tmp_path, lambda p: p.insert_text((72, 72), "합계 A", fontname="korea"))
    assert missing_text(pymupdf.open(pdf), ["합계", "A", "합계"]) == ["합계"]


def test_border_past_the_page_edge_is_flagged(tmp_path):
    pdf = one_page_pdf(tmp_path, lambda p: p.draw_rect(pymupdf.Rect(500, 100, 700, 200), color=(0, 0, 0)))
    problems, _ = check_pdf(pdf, [])
    assert any("past the page edge" in p for p in problems)


def test_overlapping_text_is_flagged(tmp_path):
    def draw(page):
        page.insert_text((72, 72), "NEIGHBOUR")
        page.insert_text((74, 72), "INNERTEXT")
    problems, _ = check_pdf(one_page_pdf(tmp_path, draw), [])
    assert any("overlaps" in p for p in problems)
