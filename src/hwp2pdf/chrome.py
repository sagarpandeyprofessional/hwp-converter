"""Print an HTML file to PDF with a headless Chromium-family browser."""
import subprocess
import tempfile
from pathlib import Path

CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
PRINT_TIMEOUT_S = 120


def find_browser():
    for path in CANDIDATES:
        if Path(path).exists():
            return path
    raise RuntimeError("no Chrome, Chromium, Edge or Brave found in /Applications")


def print_to_pdf(html_path, pdf_path):
    pdf_path = Path(pdf_path)
    pdf_path.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="hwp2pdf-profile-") as profile:
        # Scripts cannot be switched off here: headless printing then writes no PDF.
        # The page's content policy (safety.CSP_META) blocks scripts and every load instead.
        args = [find_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                "--disable-extensions",
                f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}",
                Path(html_path).resolve().as_uri()]
        done = subprocess.run(args, capture_output=True, text=True, timeout=PRINT_TIMEOUT_S)
    if not pdf_path.exists():
        raise RuntimeError(f"browser wrote no PDF (exit {done.returncode}): {done.stderr.strip()[-300:]}")
