"""Unit tests for page-break grouping of HWPX table rows."""
import xml.etree.ElementTree as ET

from hwp2pdf.hwpx_tables import keeps_with_next, merged_blocks

HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def row(*cells):
    """cells: (text, colSpan, rowSpan)."""
    tr = ET.Element(f"{{{HP_NS}}}tr")
    for text, cols, rows in cells:
        tc = ET.SubElement(tr, f"{{{HP_NS}}}tc")
        ET.SubElement(tc, f"{{{HP_NS}}}t").text = text
        ET.SubElement(tc, f"{{{HP_NS}}}cellSpan", colSpan=str(cols), rowSpan=str(rows))
    return tr


def week_table():
    return [
        row(("[5] plan", 3, 1)),
        row(("week 1", 1, 2), ("topic", 1, 1), ("a", 1, 1)),
        row(("method", 1, 1), ("b", 1, 1)),
        row(("week 2", 1, 2), ("topic", 1, 1), ("c", 1, 1)),
        row(("method", 1, 1), ("d", 1, 1)),
    ]


def test_rowspan_rows_form_one_block():
    assert merged_blocks(week_table()) == [(0, 1), (1, 3), (3, 5)]


def test_heading_keeps_with_next():
    assert keeps_with_next(week_table(), 0, "3")


def test_last_row_of_a_block_never_chains_to_the_next_block():
    trs = week_table()
    keeps = [keeps_with_next(trs, a, "3") for a, b in merged_blocks(trs) if b - a == 1]
    assert keeps == [True]


def test_long_full_width_paragraph_is_not_a_heading():
    trs = [row(("x" * 200, 2, 1)), row(("a", 1, 1), ("b", 1, 1))]
    assert not keeps_with_next(trs, 0, "2")
