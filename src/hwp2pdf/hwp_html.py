"""Render a binary .hwp to print-ready HTML through pyhwp's hwp5html."""
import re
import subprocess
import sys
from pathlib import Path

from defusedxml.ElementTree import fromstring

from .hwp_columns import add_column_widths
from .safety import CSP_META

# Hancom stores some symbols in the Private Use Area; map the ones seen in real files.
PUA_MAP = {"\U000F0854": "『", "\U000F0855": "』"}
LANDSCAPE_MIN_WIDTH_MM = 250
# pyhwp lays the document out as one long div; these move its margins onto every printed page.
FLOW_RESET_CSS = (
    "html,body{background:#fff!important;margin:0!important;padding:0!important}"
    ".Paper,.Page,.HeaderPageFooter{border:none!important;box-shadow:none!important;background:#fff!important;"
    "margin:0!important;padding:0!important;width:auto!important}"
    "table{max-width:100%}tr{break-inside:avoid}"
    # Hancom's cell sizes include the padding, and a table's empty anchor paragraph takes no room.
    "td{box-sizing:border-box}p:empty:has(+table){min-height:0;line-height:0}"
)
# Narrower than this inside its padding, a cell would widen its column to fit one character.
MIN_CELL_TEXT_MM = 3.6
CELL_BOX = re.compile(r"(width: ([\d.]+)mm;&#10;\s*height: [\d.]+mm;&#10;\s*padding: ([\d.]+)mm )([\d.]+)mm ([\d.]+mm )([\d.]+)mm")


def pyhwp_tool(name):
    """pyhwp's console scripts live beside this interpreter, inside the tool's own venv."""
    return str(Path(sys.executable).parent / name)


def run_tool(args):
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"{Path(args[0]).name} failed: {done.stderr.strip()[-400:]}")
    return done.stdout


def fix_text(text):
    for pua, real in PUA_MAP.items():
        text = text.replace(pua, real)
    return text.replace("&#13;", "")


def leftover_pua(text):
    return sorted({f"U+{ord(c):X}" for c in text if 0xE000 <= ord(c) <= 0xF8FF or ord(c) >= 0xF0000})


def css_mm(css, selector, prop, default=0.0):
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    value = re.search(prop + r"\s*:\s*([\d.]+)mm", block.group(1)) if block else None
    return float(value.group(1)) if value else default


def page_rule(page_html):
    """@page with the first section's margins on every page; landscape when the section is wide."""
    sides = {}
    for side in ("top", "right", "bottom", "left"):
        sides[side] = css_mm(page_html, ".Section-0 .HeaderPageFooter", f"margin-{side}")
        sides[side] += css_mm(page_html, ".Section-0 .Page", f"padding-{side}")
    width = css_mm(page_html, ".Section-0", "width", 210.0)
    size = "A4 landscape" if width >= LANDSCAPE_MIN_WIDTH_MM else "A4"
    margins = " ".join(f"{sides[s]:.2f}mm" for s in ("top", "right", "bottom", "left"))
    return f"@page{{size:{size};margin:{margins}}}"


def fit_cell_padding(page):
    """Hancom lets text run into a narrow cell's side padding; a browser widens the column instead."""
    def fit(m):
        width, right, left = float(m.group(2)), float(m.group(4)), float(m.group(6))
        if width - right - left >= MIN_CELL_TEXT_MM:
            return m.group(0)
        side = max(0.0, (width - MIN_CELL_TEXT_MM) / 2)
        return f"{m.group(1)}{min(right, side):.2f}mm {m.group(5)}{min(left, side):.2f}mm"
    return CELL_BOX.sub(fit, page)


def finish_page(page, sheet):
    """pyhwp's page made print-ready: stylesheet inlined behind the content policy, page rule added."""
    page = add_column_widths(fit_cell_padding(re.sub(r"<link[^>]*styles\.css[^>]*/>", "", page)))
    head = f"{CSP_META}<style>{sheet}{page_rule(page)}{FLOW_RESET_CSS}</style></head>"
    return page.replace("</head>", head, 1)


def hwp_to_html(hwp_path, work_dir):
    """Write the page into work_dir; return (html_path, warnings)."""
    out = Path(work_dir) / "html"
    run_tool([pyhwp_tool("hwp5html"), "--output", str(out), str(hwp_path)])
    page = finish_page(fix_text((out / "index.xhtml").read_text(encoding="utf-8")),
                       (out / "styles.css").read_text(encoding="utf-8"))
    fixed = out / "print.xhtml"
    fixed.write_text(page, encoding="utf-8")
    pua = leftover_pua(page)
    return fixed, [f"unmapped Hancom symbols left as-is: {', '.join(pua)}"] if pua else []


def source_text_runs(hwp_path):
    """Every non-blank text run, table cells included, from pyhwp's XML model.

    hwp5txt is not used: it prints a "<표>" placeholder and drops all table text.
    """
    model = fromstring(run_tool([pyhwp_tool("hwp5proc"), "xml", str(hwp_path)]))
    runs = [fix_text("".join(t.itertext())) for t in model.iter("Text")]
    return [run for run in runs if run.strip()]
