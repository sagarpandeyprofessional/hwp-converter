"""Print an HTML file to PDF with a headless Chromium-family browser."""
import os
import signal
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
        # No updater, sync or first-run work: a print job must never touch the browser install
        # (macOS reports that as the calling app "modifying apps").
        args = [find_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                "--disable-extensions", "--disable-component-update", "--disable-background-networking",
                "--disable-sync", "--no-first-run", "--no-default-browser-check",
                f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}",
                Path(html_path).resolve().as_uri()]
        returncode, stderr = run_browser(args)
    if not pdf_path.exists():
        raise RuntimeError(f"browser wrote no PDF (exit {returncode}): {stderr.strip()[-300:]}")


def run_browser(args):
    """Run the browser in its own process group; on a timeout, a signal or any error, kill the whole group.

    Killing only the browser's main process would leave its GPU and network helpers running and
    writing into a profile folder that is about to be deleted."""
    browser = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               start_new_session=True)
    try:
        _, stderr = browser.communicate(timeout=PRINT_TIMEOUT_S)
    except BaseException:
        try:
            os.killpg(browser.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        browser.wait()
        raise
    return browser.returncode, stderr
