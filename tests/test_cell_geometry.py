"""Hancom cell sizes include the cell's padding; the printed table must keep the source's geometry.

A one-page form printed on two pages (2026-12-06) came from padding added on top of every
declared height and width, and from the empty paragraph a table is anchored in.
"""
from pathlib import Path

import pymupdf
import pytest
from defusedxml.ElementTree import fromstring

from hwp2pdf import hwpx_html, safety
from hwp2pdf.chrome import print_to_pdf
from hwp2pdf.hwp_columns import add_column_widths
from hwp2pdf.hwp_html import finish_page, fit_cell_padding

FIXTURES = Path(__file__).parent / "fixtures"
PT_PER_MM = 72 / 25.4
TOLERANCE_PT = 0.8
TOP_MARGIN_MM = 10


def pyhwp_cell(width_mm, height_mm, text="", rowspan=1):
    """A cell written the way hwp5html writes one: Hancom's outer size, padding listed separately."""
    style = f"  width: {width_mm}mm;&#10;  height: {height_mm}mm;&#10;  padding: 0.5mm 1.8mm 0.5mm 1.8mm;&#10;"
    return (f'<td class="borderfill-3" style="{style}" rowspan="{rowspan}" colspan="1">'
            f'<p class="Normal"><span style="font-size:9pt">{text}</span></p></td>')


def pyhwp_page(rows):
    body = "".join(f"<tr>{''.join(cells)}</tr>" for cells in rows)
    # Standards mode, as pyhwp's XHTML page is; quirks mode would hide the padding bug.
    return (f'<!DOCTYPE html><html><head><title>t</title><style>{SHEET}</style></head><body><div class="Section Section-0 Paper">'
            '<div class="HeaderPageFooter"><div class="Page"><p class="Normal parashape-0"></p>'
            '<table class="TableControl borderfill-3" cellspacing="0" style="width: 70mm;border-collapse: collapse;">'
            f"{body}</table></div></div></div></body></html>")


SHEET = (".Section-0 .HeaderPageFooter{margin-top:10mm;margin-left:15mm;margin-right:15mm;margin-bottom:10mm}"
         ".Normal{margin:0;min-height:1.6em}td{border:0.12mm solid #000}")


def printed_lines(tmp_path, page_html):
    html = tmp_path / "page.html"
    html.write_text(finish_page(page_html, ""), encoding="utf-8")
    pdf = tmp_path / "page.pdf"
    print_to_pdf(html, pdf)
    return ruled_lines(pdf)


def ruled_lines(pdf):
    """(horizontal y positions, vertical x positions) of the table rules on page 1, in points."""
    across, down = set(), set()
    for drawing in pymupdf.open(pdf)[0].get_drawings():
        for item in drawing["items"]:
            rect = item[1] if item[0] == "re" else pymupdf.Rect(item[1], item[2])
            if rect.width > 20 and rect.height < 2:
                across.add(round(rect.y0, 1))
            elif rect.height > 20 and rect.width < 2:
                down.add(round(rect.x0, 1))
    return merge_close(sorted(across)), merge_close(sorted(down))


def merge_close(values):
    """A rule drawn as two hairlines (or a rectangle's two edges) counts once."""
    merged = []
    for value in values:
        if not merged or value - merged[-1] > 1.5:
            merged.append(value)
    return merged


def test_row_height_is_the_declared_height_with_padding_inside(tmp_path):
    rows = [[pyhwp_cell(70, 20)] for _ in range(3)]
    across, _ = printed_lines(tmp_path, pyhwp_page(rows))
    gaps = [b - a for a, b in zip(across, across[1:])]
    assert gaps and all(abs(gap - 20 * PT_PER_MM) < TOLERANCE_PT for gap in gaps), gaps


def test_table_anchor_paragraph_adds_no_space_above_the_table(tmp_path):
    across, _ = printed_lines(tmp_path, pyhwp_page([[pyhwp_cell(70, 20)]]))
    assert abs(across[0] - TOP_MARGIN_MM * PT_PER_MM) < TOLERANCE_PT, across


def test_narrow_rating_column_keeps_its_declared_width(tmp_path):
    rows = [[pyhwp_cell(65.4, 10, "자신이 스스로 체크하고 평가"), pyhwp_cell(4.6, 10, "상")]]
    _, down = printed_lines(tmp_path, pyhwp_page(rows))
    widths = [b - a for a, b in zip(down, down[1:])]
    assert len(widths) == 2 and abs(widths[1] - 4.6 * PT_PER_MM) < TOLERANCE_PT, widths


def test_padding_shrinks_only_in_cells_too_narrow_for_one_character():
    wide = pyhwp_cell(30, 10)
    narrow = pyhwp_cell(4.6, 10)
    assert fit_cell_padding(wide) == wide
    assert "padding: 0.5mm 0.50mm 0.5mm 0.50mm" in fit_cell_padding(narrow)


def first_row_height_mm(contents):
    root = fromstring((contents / "section0.xml").read_bytes())
    cell = next(root.iter("{http://www.hancom.co.kr/hwpml/2011/paragraph}cellSz"))
    return int(cell.get("height")) / hwpx_html.HWPUNIT_PER_MM


@pytest.mark.parametrize("fixture", ["syllabus.hwpx"])
def test_hwpx_row_height_is_the_declared_height(tmp_path, fixture):
    contents = safety.unpack_hwpx(FIXTURES / fixture, tmp_path / "x")
    html = tmp_path / "page.html"
    hwpx_html.hwpx_to_html(contents, html)
    pdf = tmp_path / "page.pdf"
    print_to_pdf(html, pdf)
    across, _ = ruled_lines(pdf)
    assert abs((across[1] - across[0]) - first_row_height_mm(contents) * PT_PER_MM) < TOLERANCE_PT, across[:3]



def spanned(width_mm, colspan, text=""):
    return pyhwp_cell(width_mm, 10, text).replace('colspan="1"', f'colspan="{colspan}"')


def test_columns_keep_declared_widths_across_conflicting_spans(tmp_path):
    """The 생활예절 form's spans: auto layout widened the 평가 column and squeezed the 실천항목 text."""
    rows = [[spanned(79.28, 3), spanned(18.38, 2), spanned(77.29, 6)],
            [spanned(28.37, 1), spanned(74.29, 5, "① 술을 너무 자주 마신다. (금주, 절주)"),
             spanned(62.10, 2, "(self 평가/결과분석)"), spanned(4.6, 1, "상"), spanned(4.6, 1, "중"),
             spanned(4.6, 1, "하")]]
    page = pyhwp_page(rows).replace("width: 70mm", "width: 178.55mm")
    html = tmp_path / "page.html"
    html.write_text(finish_page(page, ""), encoding="utf-8")
    print_to_pdf(html, tmp_path / "page.pdf")
    down = rules_crossing(tmp_path / "page.pdf", second_row_y(tmp_path / "page.pdf"))
    widths = [round((b - a) / PT_PER_MM, 1) for a, b in zip(down, down[1:])]
    assert widths == pytest.approx([28.37, 74.29, 62.10, 4.6, 4.6, 4.6], abs=0.3), widths


def second_row_y(pdf):
    across, _ = ruled_lines(pdf)
    return (across[1] + across[2]) / 2


def rules_crossing(pdf, y):
    """x of every vertical rule that crosses the height y."""
    xs = set()
    for drawing in pymupdf.open(pdf)[0].get_drawings():
        for item in drawing["items"]:
            rect = item[1] if item[0] == "re" else pymupdf.Rect(item[1], item[2])
            if rect.width < 2 and rect.y0 < y < rect.y1:
                xs.add(round(rect.x0, 1))
    return merge_close(sorted(xs))


def test_column_widths_come_from_spanning_cells_too():
    page = ("<table class=\"TableControl\" style=\"width: 70mm;\"><tr>"
            + pyhwp_cell(70, 10).replace('colspan="1"', 'colspan="2"') + "</tr><tr>"
            + pyhwp_cell(30, 10) + "</tr></table>")
    assert '<colgroup><col style="width:30.00mm"/><col style="width:40.00mm"/></colgroup>' in add_column_widths(page)
