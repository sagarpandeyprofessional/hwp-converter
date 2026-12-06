"""Word output: the print HTML of both fixtures becomes a .docx that check_docx accepts."""
import zipfile
from pathlib import Path

import pytest
from docx import Document
from docx.shared import Mm

from hwp2pdf import hwp_html, hwpx_html, safety
from hwp2pdf.docx_writer import html_to_docx
from hwp2pdf.verify_docx import check_docx, docx_text

FIXTURES = Path(__file__).parent / "fixtures"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TWIPS_PER_MM = 1440 / 25.4
PAGE = "<style>@page{size:A4;margin:20mm 20mm 20mm 20mm}</style>"


def hwpx_docx(src, work):
    contents = safety.unpack_hwpx(src, work / "hwpx")
    page = work / "page.html"
    hwpx_html.hwpx_to_html(contents, page)
    out = work / "out.docx"
    return out, hwpx_html.source_text_runs(contents), html_to_docx(page, out)


def hwp_docx(src, work):
    page, _ = hwp_html.hwp_to_html(src, work)
    out = work / "out.docx"
    return out, hwp_html.source_text_runs(src), html_to_docx(page, out)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """name -> (docx path, source runs, warnings), each fixture converted once."""
    syllabus = tmp_path_factory.mktemp("syllabus")
    book = tmp_path_factory.mktemp("book")
    return {"syllabus": hwpx_docx(FIXTURES / "syllabus.hwpx", syllabus),
            "book": hwp_docx(FIXTURES / "book-review-form.hwp", book)}


def from_html(tmp_path, body):
    page = tmp_path / "hand.html"
    page.write_text(f"<!DOCTYPE html><html><head>{PAGE}</head><body>{body}</body></html>", encoding="utf-8")
    out = tmp_path / "hand.docx"
    return out, html_to_docx(page, out)


def body_xml(docx_path):
    with zipfile.ZipFile(docx_path) as package:
        return package.read("word/document.xml").decode("utf-8")


@pytest.mark.parametrize("name", ["syllabus", "book"])
def test_fixture_docx_passes_every_check(built, name):
    docx_path, runs, _ = built[name]
    assert check_docx(docx_path, runs) == ([], None)


@pytest.mark.parametrize("name", ["syllabus", "book"])
def test_sections_are_a4(built, name):
    for section in Document(built[name][0]).sections:
        size = sorted((round(section.page_width.mm), round(section.page_height.mm)))
        assert size == [210, 297]


def test_syllabus_has_merged_cells_and_tables_fit(built):
    docx_path = built["syllabus"][0]
    xml = body_xml(docx_path)
    assert "<w:gridSpan " in xml and "<w:vMerge" in xml
    section = Document(docx_path).sections[0]
    printable = (section.page_width - section.left_margin - section.right_margin) / Mm(1) * TWIPS_PER_MM
    for table in Document(docx_path).element.body.iter(W + "tbl"):
        grid = sum(int(col.get(W + "w")) for col in table.iter(W + "gridCol"))
        assert 0 < grid <= printable + 1


def test_tables_without_column_widths_keep_their_own_width(built):
    """Every syllabus table is about 189 mm in the HTML, colgroup or not: Word must not shrink one."""
    for table in Document(built["syllabus"][0]).element.body.iter(W + "tbl"):
        grid_mm = sum(int(col.get(W + "w")) for col in table.iter(W + "gridCol")) / TWIPS_PER_MM
        assert grid_mm > 185


def test_every_merged_row_gets_its_own_borders_once(built):
    """Each w:tc of a vertical merge carries its own side borders; none is styled twice."""
    cells = list(Document(built["syllabus"][0]).element.body.iter(W + "tc"))
    assert all(len(tc.findall(f"{W}tcPr/{W}tcBorders")) <= 1 for tc in cells)
    continued = [tc for tc in cells if (m := tc.find(f"{W}tcPr/{W}vMerge")) is not None
                 and m.get(W + "val") in (None, "continue")]
    assert continued and all(tc.find(f"{W}tcPr/{W}tcBorders") is not None for tc in continued)


def test_syllabus_blocks_join_into_whole_tables(built):
    """Chrome-only block splits must not survive: far fewer Word tables than HTML tables."""
    tables = list(Document(built["syllabus"][0]).element.body.iter(W + "tbl"))
    assert 0 < len(tables) < 20


def test_hwp_docx_keeps_the_book_title(built):
    assert "『어린왕자』" in docx_text(built["book"][0])


def test_hwpx_line_break_survives_as_w_br(tmp_path):
    src = tmp_path / "br.hwpx"
    with zipfile.ZipFile(FIXTURES / "syllabus.hwpx") as old, zipfile.ZipFile(src, "w") as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename == "Contents/section0.xml":
                text = data.decode()
                assert text.count("<hp:t>강의계획서</hp:t>") == 1
                data = text.replace("<hp:t>강의계획서</hp:t>", "<hp:t>강의<hp:lineBreak/>계획서</hp:t>").encode()
            new.writestr(item, data)
    docx_path, runs, _ = hwpx_docx(src, tmp_path)
    paragraphs = [p for p in Document(docx_path).element.body.iter(W + "p")
                  if "강의" in "".join(t.text or "" for t in p.iter(W + "t"))]
    assert any(p.find(f".//{W}br") is not None and "계획서" in "".join(p.itertext()) for p in paragraphs)
    assert check_docx(docx_path, runs)[0] == []


def test_table_wider_than_the_page_is_reported(tmp_path):
    out, _ = from_html(tmp_path, '<table><tr><td style="width:400mm">넓은표</td></tr></table>')
    assert check_docx(out, ["넓은표"])[0] == [], "the writer must fit the table to the page"
    doc = Document(out)
    for col in doc.element.body.iter(W + "gridCol"):
        col.set(W + "w", str(round(400 * TWIPS_PER_MM)))
    doc.save(out)
    problems, _ = check_docx(out, ["넓은표"])
    assert any("wider than the printable width" in p for p in problems)


def test_section_that_is_not_a4_is_reported(tmp_path):
    out, _ = from_html(tmp_path, "<p>본문</p>")
    doc = Document(out)
    doc.sections[0].page_width, doc.sections[0].page_height = Mm(216), Mm(279)
    doc.save(out)
    problems, _ = check_docx(out, ["본문"])
    assert any("not A4" in p for p in problems)


def test_landscape_page_rule_gives_a_landscape_a4_section(tmp_path):
    page = tmp_path / "wide.html"
    page.write_text("<html><head><style>@page{size:A4 landscape;margin:10mm 15mm 10mm 15mm}</style></head>"
                    "<body><p>가로</p></body></html>", encoding="utf-8")
    html_to_docx(page, tmp_path / "wide.docx")
    section = Document(tmp_path / "wide.docx").sections[0]
    assert (round(section.page_width.mm), round(section.page_height.mm)) == (297, 210)
    assert round(section.left_margin.mm) == 15 and round(section.top_margin.mm) == 10
    assert check_docx(tmp_path / "wide.docx", ["가로"])[0] == []


def test_run_printed_too_few_times_is_reported(tmp_path):
    out, _ = from_html(tmp_path, "<p>합계</p><p>소계</p>")
    assert check_docx(out, ["합계", "소계"])[0] == []
    problems, _ = check_docx(out, ["합계", "합계", "소계"])
    assert any("합계" in p for p in problems)


def test_two_different_tables_stay_apart(tmp_path):
    """Word fuses tables that touch, so a paragraph must sit between them, in the body and in cells."""
    pair = "<table><tr><td>하나</td></tr></table><table><tr><td>둘</td></tr></table>"
    out, _ = from_html(tmp_path, pair + f"<table><tr><td>{pair}</td></tr></table>")
    for parent in Document(out).element.body.iter(W + "body", W + "tc"):
        kids = [c.tag for c in parent if c.tag in (W + "p", W + "tbl")]
        assert all(not (a == b == W + "tbl") for a, b in zip(kids, kids[1:]))


def test_nested_table_lands_inside_its_cell(tmp_path):
    out, _ = from_html(tmp_path, "<table><tr><td>바깥<table><tr><td>안쪽</td><td>둘</td></tr></table></td></tr></table>")
    outer = Document(out).tables[0]
    inner = outer.cell(0, 0).tables
    assert len(inner) == 1 and inner[0].cell(0, 1).text == "둘"


def test_runs_keep_size_bold_italic_underline_colour_and_alignment(tmp_path):
    out, _ = from_html(tmp_path, '<p style="text-align:center"><span style="font-size:15pt;font-weight:700;'
                                 'font-style:italic;text-decoration:underline;color:#ff0000">제목</span></p>')
    paragraph = Document(out).paragraphs[0]
    run = paragraph.runs[0]
    assert paragraph.alignment == 1 and run.font.size.pt == 15
    assert run.bold and run.italic and run.underline and str(run.font.color.rgb) == "FF0000"


def test_korean_font_is_malgun_gothic(built):
    styles = Document(built["book"][0]).styles["Normal"].element
    fonts = styles.find(f"{W}rPr/{W}rFonts")
    assert fonts.get(W + "eastAsia") == "Malgun Gothic" and fonts.get(W + "ascii") == "Malgun Gothic"


def test_images_are_reported_not_dropped_silently(tmp_path):
    _, warnings = from_html(tmp_path, '<p>앞<img src="x.png">뒤</p>')
    assert any("img" in w for w in warnings)
