"""hwp2pdf: convert .hwp and .hwpx files to A4 PDFs saved next to each source file."""
import argparse
import sys
import tempfile
from pathlib import Path

from . import hwp_html, hwpx_html
from .chrome import print_to_pdf
from .safety import unpack_hwpx
from .verify import check_pdf

SUPPORTED = {".hwp", ".hwpx"}


def build_html(src, work):
    """Return (html_path, source_text_runs, warnings) for one document."""
    if src.suffix.lower() == ".hwp":
        page, warnings = hwp_html.hwp_to_html(src, work)
        return page, hwp_html.source_text_runs(src), warnings
    contents = unpack_hwpx(src, work / "hwpx")
    page = work / "page.html"
    warnings = hwpx_html.hwpx_to_html(contents, page)
    return page, hwpx_html.source_text_runs(contents), warnings


def pdf_target(src, out_dir, taken):
    """name.pdf, or name.hwpx.pdf / name (2).pdf when another input in this batch already has it."""
    folder = Path(out_dir) if out_dir else src.parent
    candidates = [folder / f"{src.stem}.pdf", folder / f"{src.name}.pdf"]
    candidates += [folder / f"{src.stem} ({n}).pdf" for n in range(2, len(taken) + 3)]
    target = next(c for c in candidates if c.resolve() not in taken)
    taken.add(target.resolve())
    return target


def convert(src, pdf):
    """Convert one file to pdf; return (problems, warnings, pages)."""
    with tempfile.TemporaryDirectory(prefix="hwp2pdf-") as tmp:
        page, runs, warnings = build_html(src, Path(tmp))
        print_to_pdf(page, pdf)
    problems, pages = check_pdf(pdf, runs)
    return problems, warnings, pages


def convert_one(src, out_dir, taken):
    if not src.is_file():
        print(f"❌ {src}: file not found")
        return False
    if src.suffix.lower() not in SUPPORTED:
        print(f"❌ {src.name}: not a .hwp or .hwpx file")
        return False
    pdf = pdf_target(src, out_dir, taken)
    try:
        problems, warnings, pages = convert(src, pdf)
    except Exception as err:  # noqa: BLE001 - one damaged file must not stop the rest of the batch
        print(f"❌ {src.name}: could not convert ({type(err).__name__}: {err})")
        return False
    for warning in warnings:
        print(f"⚠️  {src.name}: {warning}")
    if problems:
        print(f"❌ {src.name}: PDF written but failed checks:\n   " + "\n   ".join(problems))
        return False
    print(f"✅ {src.name} -> {pdf} ({pages} A4 page{'s' if pages != 1 else ''}, checked: nothing cropped or lost)")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="hwp2pdf", description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help=".hwp or .hwpx files")
    parser.add_argument("-o", "--out-dir", type=Path, help="save PDFs here instead of beside each file")
    args = parser.parse_args(argv)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
    taken = set()
    results = [convert_one(f.expanduser(), args.out_dir, taken) for f in args.files]
    return 0 if all(results) else 1


def entry():
    sys.exit(main())
