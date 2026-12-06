"""Regression tests for the second 2026-12-06 review: Chrome cleanup on SIGTERM and Word writer defects."""
import os
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from docx import Document

from hwp2pdf import hwp_html, hwpx_html, safety
from hwp2pdf.docx_writer import html_to_docx
from hwp2pdf.verify_docx import check_docx

FIXTURES = Path(__file__).parent / "fixtures"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TWIPS_PER_MM = 1440 / 25.4
PAGE = "<style>@page{size:A4;margin:20mm 20mm 20mm 20mm}</style>"
CHROME_WAIT_S = 30


def from_html(tmp_path, body, css=""):
    page = tmp_path / "hand.html"
    page.write_text(f"<!DOCTYPE html><html><head>{PAGE}<style>{css}</style></head><body>{body}</body></html>",
                    encoding="utf-8")
    out = tmp_path / "hand.docx"
    return out, html_to_docx(page, out)


def document_xml(docx_path):
    with zipfile.ZipFile(docx_path) as package:
        body = package.read("word/document.xml").decode("utf-8")
    return body


def children_of(pid):
    found = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    return [int(p) for p in found]


def alive(pid):
    """The process itself, or anything left in a process group it leads."""
    for probe in (os.kill, os.killpg):
        try:
            probe(pid, 0)
            return True
        except ProcessLookupError:
            pass
    return False


def test_sigterm_stops_chrome_and_removes_temp_dirs(tmp_path):
    """What the Mac app's Stop sends: no browser may outlive the CLI, and no temp folder may stay."""
    tmpdir = tmp_path / "tmp"
    tmpdir.mkdir()
    env = dict(os.environ, TMPDIR=str(tmpdir))
    cli = subprocess.Popen([sys.executable, "-c", "from hwp2pdf.cli import entry; entry()",
                            str(FIXTURES / "syllabus.hwpx"), "-o", str(tmp_path / "out"), "--json"],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + CHROME_WAIT_S
    browsers = []
    while not browsers and time.monotonic() < deadline and cli.poll() is None:
        browsers = children_of(cli.pid)
        time.sleep(0.02)
    assert browsers, "the browser never started"
    cli.send_signal(signal.SIGTERM)
    cli.wait(timeout=CHROME_WAIT_S)
    survivors = [pid for pid in browsers if alive(pid)]
    for pid in survivors:
        os.kill(pid, signal.SIGKILL)
    assert survivors == [], "the browser outlived the CLI"
    assert [p.name for p in tmpdir.iterdir() if p.name.startswith("hwp2pdf-")] == []


def test_hostile_colspans_do_not_explode_the_word_grid(tmp_path):
    row = "<tr>" + "".join(f'<td colspan="1000">c{i}</td>' for i in range(5)) + "</tr>"
    rows = "".join(f"<tr><td>r{i}</td></tr>" for i in range(40))
    started = time.monotonic()
    out, _ = from_html(tmp_path, f"<table>{row}{rows}</table>")
    assert time.monotonic() - started < 10
    grid = list(Document(out).element.body.iter(W + "gridCol"))
    assert 0 < len(grid) <= 63
    assert check_docx(out, [f"c{i}" for i in range(5)] + [f"r{i}" for i in range(40)])[0] == []


def test_table_too_large_for_word_fails_with_a_clear_message(tmp_path):
    rows = "".join("<tr>" + "<td>x</td>" * 200 + "</tr>" for _ in range(200))
    with pytest.raises(ValueError, match="too large"):
        from_html(tmp_path, f"<table>{rows}</table>")


def test_negative_font_size_is_ignored_and_huge_one_clamped(tmp_path):
    out, _ = from_html(tmp_path, '<p style="font-size:-5pt">neg</p><p style="font-size:5000pt">big</p>')
    sizes = [p.runs[0].font.size.pt for p in Document(out).paragraphs]
    assert sizes == [10.0, 1638.0]


@pytest.mark.parametrize("value", ["1.2rem", "calc(1em)%", "abc%", "xem"])
def test_unparseable_font_size_falls_back_to_the_parent(tmp_path, value):
    out, _ = from_html(tmp_path, f'<div style="font-size:12pt"><p style="font-size:{value}">r</p></div>')
    assert Document(out).paragraphs[0].runs[0].font.size.pt == 12.0


@pytest.fixture(scope="module")
def fixture_docx(tmp_path_factory):
    work = tmp_path_factory.mktemp("fixtures")
    contents = safety.unpack_hwpx(FIXTURES / "syllabus.hwpx", work / "hwpx")
    page = work / "page.html"
    hwpx_html.hwpx_to_html(contents, page)
    html_to_docx(page, work / "syllabus.docx")
    (work / "hwp").mkdir()
    hwp_page, _ = hwp_html.hwp_to_html(FIXTURES / "book-review-form.hwp", work / "hwp")
    html_to_docx(hwp_page, work / "book.docx")
    return {"syllabus": work / "syllabus.docx", "book": work / "book.docx"}


@pytest.mark.parametrize("name, lines", [("syllabus", {"204", "326"}), ("book", {"384"})])
def test_fixture_line_heights_reach_word(fixture_docx, name, lines):
    """syllabus prints at line-height 0.85 and 1.36, the book form at 1.6: Word gets 240 x each."""
    xml = document_xml(fixture_docx[name])
    for line in lines:
        assert f'w:line="{line}" w:lineRule="auto"' in xml


def test_paragraph_margins_become_spacing_and_indents(tmp_path):
    out, _ = from_html(tmp_path, '<p style="margin:6pt 9pt 3pt 12pt;line-height:150%">m</p>'
                                 '<p style="margin-top:-4pt;line-height:-1">n</p>')
    first, second = (p.paragraph_format for p in Document(out).paragraphs)
    assert (first.space_before.pt, first.space_after.pt) == (6.0, 3.0)
    assert (first.right_indent.pt, first.left_indent.pt, first.line_spacing) == (9.0, 12.0, 1.5)
    assert second.space_before is None and second.line_spacing is None


def test_nested_table_fills_its_cell_like_chrome(tmp_path):
    """hwpx BASE_CSS has td table{width:100%!important}: it beats the inner table's inline 50 mm."""
    html = ('<table class="block" style="width:150mm"><tr><td><table class="block" style="width:50mm">'
            "<tr><td>inner a</td><td>inner b</td></tr></table></td></tr></table>")
    out, _ = from_html(tmp_path, html, hwpx_html.BASE_CSS)
    widths = [int(t.find(f"{W}tblPr/{W}tblW").get(W + "w")) for t in Document(out).element.body.iter(W + "tbl")]
    assert len(widths) == 2 and abs(widths[1] - widths[0]) <= 2
    plain, _ = from_html(tmp_path, html)
    widths = [int(t.find(f"{W}tblPr/{W}tblW").get(W + "w")) / TWIPS_PER_MM
              for t in Document(plain).element.body.iter(W + "tbl")]
    assert round(widths[1]) == 50, "without the rule the inner table keeps its own width"
