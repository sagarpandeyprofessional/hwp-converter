"""End-to-end: each fixture converts to an A4 PDF with every word inside the page."""
import shutil
from pathlib import Path

import pymupdf
import pytest

from hwp2pdf.cli import main
from hwp2pdf.verify import A4_MM, PT_PER_MM

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(params=["book-review-form.hwp", "syllabus.hwpx"])
def converted(request, tmp_path):
    src = tmp_path / request.param
    shutil.copy(FIXTURES / request.param, src)
    assert main([str(src)]) == 0
    return src.with_suffix(".pdf")


def test_every_page_is_a4(converted):
    for page in pymupdf.open(converted):
        size = (round(page.rect.width / PT_PER_MM), round(page.rect.height / PT_PER_MM))
        assert size == A4_MM


def test_no_text_outside_the_page(converted):
    for page in pymupdf.open(converted):
        for x0, y0, x1, y1, *_ in page.get_text("blocks"):
            assert page.rect.contains(pymupdf.Rect(x0, y0, x1, y1))


def test_hwp_book_brackets_are_real_characters(tmp_path):
    src = tmp_path / "form.hwp"
    shutil.copy(FIXTURES / "book-review-form.hwp", src)
    main([str(src)])
    text = "".join(p.get_text() for p in pymupdf.open(src.with_suffix(".pdf")))
    assert "『어린왕자』" in text


def test_syllabus_keeps_each_week_on_one_page(tmp_path):
    src = tmp_path / "s.hwpx"
    shutil.copy(FIXTURES / "syllabus.hwpx", src)
    main([str(src)])
    for page in pymupdf.open(src.with_suffix(".pdf")):
        lines = [ln.strip() for ln in page.get_text().splitlines()]
        assert lines[0] not in {"수업 목표", "수업 내용", "수업 방법"}, "a week block was split"


def test_missing_file_returns_error(tmp_path):
    assert main([str(tmp_path / "nope.hwp")]) == 1


def test_unsupported_extension_returns_error(tmp_path):
    bad = tmp_path / "x.docx"
    bad.write_text("x")
    assert main([str(bad)]) == 1


def test_damaged_file_fails_alone(tmp_path):
    broken = tmp_path / "broken.hwpx"
    broken.write_bytes(b"not a zip")
    good = tmp_path / "s.hwpx"
    shutil.copy(FIXTURES / "syllabus.hwpx", good)
    assert main([str(broken), str(good)]) == 1
    assert good.with_suffix(".pdf").exists()


def test_json_mode_streams_every_step_then_done(tmp_path, capsys):
    import json
    src = tmp_path / "s.hwpx"
    shutil.copy(FIXTURES / "syllabus.hwpx", src)
    assert main([str(src), "--json", "-o", str(tmp_path / "out")]) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [e.get("step") for e in events[:-1]] == [1, 2, 3, 4]
    assert events[-1]["event"] == "done" and events[-1]["pages"] == 7
    assert Path(events[-1]["output"]).exists() and events[-1]["format"] == "pdf"


def test_json_mode_reports_failures(tmp_path, capsys):
    import json
    assert main([str(tmp_path / "missing.hwp"), "--json"]) == 1
    event = json.loads(capsys.readouterr().out)
    assert event["event"] == "failed" and event["reason"] == "file not found"
