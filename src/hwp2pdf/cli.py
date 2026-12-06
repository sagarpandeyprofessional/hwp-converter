"""hwp2pdf: convert .hwp and .hwpx files to A4 PDF or Word files saved next to each source file."""
import argparse
import signal
import sys
import tempfile
from pathlib import Path

from . import hwp_html, hwpx_html
from .chrome import print_to_pdf
from .report import JsonReporter, TextReporter
from .safety import unpack_hwpx
from .verify import check_pdf

SUPPORTED = {".hwp", ".hwpx"}
FORMATS = {"pdf": ".pdf", "docx": ".docx"}
FORMAT_NAMES = {"pdf": "PDF", "docx": "Word file"}


def output_target(src, out_dir, taken, suffix):
    """name.pdf, or name.hwpx.pdf / name (2).pdf when another input in this batch already has it."""
    folder = Path(out_dir) if out_dir else src.parent
    candidates = [folder / f"{src.stem}{suffix}", folder / f"{src.name}{suffix}"]
    candidates += [folder / f"{src.stem} ({n}){suffix}" for n in range(2, len(taken) + 3)]
    target = next(c for c in candidates if c.resolve() not in taken)
    taken.add(target.resolve())
    return target


def write_output(page, out, fmt):
    """Print or write the laid-out page; return warnings."""
    if fmt == "pdf":
        print_to_pdf(page, out)
        return []
    from .docx_writer import html_to_docx
    return html_to_docx(page, out)


def check_output(out, fmt, runs):
    """Return (problems, page_count or None)."""
    if fmt == "pdf":
        return check_pdf(out, runs)
    from .verify_docx import check_docx
    return check_docx(out, runs)


def convert(src, out, step, fmt="pdf"):
    """Convert one file, calling step(index) as each stage starts; return (problems, warnings, pages)."""
    with tempfile.TemporaryDirectory(prefix="hwp2pdf-") as tmp:
        work = Path(tmp)
        step(0)
        if src.suffix.lower() == ".hwp":
            runs = hwp_html.source_text_runs(src)
            step(1)
            page, warnings = hwp_html.hwp_to_html(src, work)
        else:
            contents = unpack_hwpx(src, work / "hwpx")
            runs = hwpx_html.source_text_runs(contents)
            step(1)
            page = work / "page.html"
            warnings = hwpx_html.hwpx_to_html(contents, page)
        step(2)
        warnings += write_output(page, out, fmt)
    step(3)
    problems, pages = check_output(out, fmt, runs)
    return problems, warnings, pages


def convert_one(src, out_dir, taken, reporter, fmt):
    if not src.is_file():
        reporter.failed(src, "file not found")
        return False
    if src.suffix.lower() not in SUPPORTED:
        reporter.failed(src, "not a .hwp or .hwpx file")
        return False
    out = output_target(src, out_dir, taken, FORMATS[fmt])

    def step(index):
        reporter.step(src, index)

    try:
        problems, warnings, pages = convert(src, out, step, fmt)
    except Exception as err:  # noqa: BLE001 - one damaged file must not stop the rest of the batch
        reporter.failed(src, f"could not convert ({type(err).__name__}: {err})")
        return False
    if problems:
        reporter.failed(src, f"{FORMAT_NAMES[fmt]} written but failed checks", out, problems, warnings)
        return False
    reporter.done(src, out, pages, warnings)
    return True


def stop_on_signal(signum, _frame):
    """SIGTERM (the Mac app's Stop) unwinds like Ctrl-C, so the browser is killed and temp folders removed."""
    raise SystemExit(128 + signum)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="hwp2pdf", description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help=".hwp or .hwpx files")
    parser.add_argument("-o", "--out-dir", type=Path, help="save output here instead of beside each file")
    parser.add_argument("-f", "--format", choices=sorted(FORMATS), default="pdf", help="pdf (default) or docx (Word)")
    parser.add_argument("--json", action="store_true", help="stream progress as JSON lines (used by the Mac app)")
    args = parser.parse_args(argv)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
    taken = set()
    reporter = JsonReporter(args.format) if args.json else TextReporter(args.format)
    results = [convert_one(f.expanduser(), args.out_dir, taken, reporter, args.format) for f in args.files]
    return 0 if all(results) else 1


def entry():
    signal.signal(signal.SIGTERM, stop_on_signal)
    sys.exit(main())
