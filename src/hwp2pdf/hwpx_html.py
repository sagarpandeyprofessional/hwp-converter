"""Render unpacked HWPX Contents (header.xml + section*.xml) to print-ready HTML."""
import html
import re
from pathlib import Path

from defusedxml.ElementTree import parse

from .hwpx_styles import load_styles
from .hwpx_tables import HP, keeps_with_next, merged_blocks, span
from .safety import CSP_META

HWPUNIT_PER_MM = 7200 / 25.4
VALIGN = {"TOP": "top", "CENTER": "middle", "BOTTOM": "bottom"}
INLINE_BREAKS = {HP + "lineBreak": "\n", HP + "tab": "\t"}
BASE_CSS = (
    "body{margin:0;font-family:'Apple SD Gothic Neo','Nanum Gothic',sans-serif}"
    ".p{margin:0;white-space:pre-wrap;word-break:keep-all;overflow-wrap:anywhere}"
    "table{border-collapse:collapse;table-layout:fixed;margin:0 auto;max-width:100%}"
    "td table{width:100%!important}td{box-sizing:border-box}"
    "tr,table.block{break-inside:avoid}table.keep{break-after:avoid}"
    "table.block+table.block{margin-top:-0.12mm}"
    ".section+.section{break-before:page}.inlined{margin:1mm 0;color:#444}"
)


def mm(value):
    return f"{int(value) / HWPUNIT_PER_MM:.2f}mm"


def attr(css):
    return html.escape(css, quote=True)


def run_text(t):
    """Text of an hp:t, keeping Shift+Enter line breaks and tabs."""
    parts = [t.text or ""]
    for child in t:
        parts.append(INLINE_BREAKS.get(child.tag, "".join(child.itertext())))
        parts.append(child.tail or "")
    return "".join(parts)


def top_sublists(element):
    """subLists under a header, footer, footnote or text box, not those of nested tables."""
    for child in element:
        if child.tag == HP + "subList":
            yield child
        elif child.tag != HP + "tbl":
            yield from top_sublists(child)


class Renderer:
    def __init__(self, chars, paras, fills):
        self.chars, self.paras, self.fills = chars, paras, fills
        self.inlined = 0

    def paragraph(self, p):
        inner = []
        for run in p.findall(HP + "run"):
            style = attr(self.chars.get(run.get("charPrIDRef"), ""))
            for child in run:
                if child.tag == HP + "t":
                    inner.append(f'<span style="{style}">{html.escape(run_text(child))}</span>')
                elif child.tag == HP + "tbl":
                    inner.append(self.table(child))
                else:
                    inner.append(self.inline_objects(child))
        body = "".join(inner) or "&nbsp;"
        return f'<div class="p" style="{attr(self.paras.get(p.get("paraPrIDRef"), ""))}">{body}</div>'

    def inline_objects(self, element):
        """Headers, footers, notes and text boxes are drawn once, where they are anchored."""
        blocks = ["".join(self.paragraph(p) for p in sub.findall(HP + "p")) for sub in top_sublists(element)]
        self.inlined += len(blocks)
        return "".join(f'<div class="inlined">{b}</div>' for b in blocks)

    def cell(self, tc):
        sub, size, margin = tc.find(HP + "subList"), tc.find(HP + "cellSz"), tc.find(HP + "cellMargin")
        css = [self.fills.get(tc.get("borderFillIDRef"), ""),
               f"vertical-align:{VALIGN.get(sub.get('vertAlign'), 'middle')}",
               f"height:{mm(size.get('height'))}"]
        if margin is not None:
            css.append("padding:" + " ".join(mm(margin.get(k)) for k in ("top", "right", "bottom", "left")))
        content = "".join(self.paragraph(p) for p in sub.findall(HP + "p"))
        return (f'<td colspan="{span(tc, "colSpan")}" rowspan="{span(tc, "rowSpan")}" '
                f'style="{attr(";".join(css))}">{content}</td>')

    def table(self, tbl):
        col_count = tbl.get("colCnt")
        colgroup = column_widths(tbl, int(col_count))
        width = mm(tbl.find(HP + "sz").get("width"))
        trs = tbl.findall(HP + "tr")
        pieces = []
        for a, b in merged_blocks(trs):
            keep = " keep" if b - a == 1 and keeps_with_next(trs, a, col_count) else ""
            rows = "".join("<tr>" + "".join(self.cell(tc) for tc in tr.findall(HP + "tc")) + "</tr>"
                           for tr in trs[a:b])
            pieces.append(f'<table class="block{keep}" style="width:{width}">{colgroup}{rows}</table>')
        return "".join(pieces)


def column_widths(tbl, col_count):
    """Percent widths from this table's own single-column cells (never a nested table's)."""
    cols = [0] * col_count
    for tc in tbl.findall(f"{HP}tr/{HP}tc"):
        col = int(tc.find(HP + "cellAddr").get("colAddr"))
        if span(tc, "colSpan") == 1 and 0 <= col < col_count:
            cols[col] = cols[col] or int(tc.find(HP + "cellSz").get("width"))
    if not all(cols):
        return ""
    total = sum(cols)
    return "<colgroup>" + "".join(f'<col style="width:{100 * c / total:.3f}%">' for c in cols) + "</colgroup>"


def page_css(section_root):
    """A4 with the document's own margins; landscape when Hancom marks it (NARROWLY) or it is wide."""
    page = section_root.find(f".//{HP}pagePr")
    margin = page.find(HP + "margin")
    sides = " ".join(mm(margin.get(k)) for k in ("top", "right", "bottom", "left"))
    wide = page.get("landscape") == "NARROWLY" or int(page.get("width")) > int(page.get("height"))
    return f"@page{{size:A4{' landscape' if wide else ''};margin:{sides}}}"


def section_files(contents):
    files = [f for f in Path(contents).glob("section*.xml") if re.fullmatch(r"section\d+\.xml", f.name)]
    return sorted(files, key=lambda f: int(re.search(r"\d+", f.name).group()))


def hwpx_to_html(contents_dir, out_path):
    """Write the page; return warnings."""
    renderer = Renderer(*load_styles(Path(contents_dir) / "header.xml"))
    roots = [parse(s).getroot() for s in section_files(contents_dir)]
    if not roots:
        raise ValueError("no section*.xml in the HWPX package")
    sections = "".join('<div class="section">' + "".join(renderer.paragraph(p) for p in r.findall(HP + "p"))
                       + "</div>" for r in roots)
    style = page_css(roots[0]) + BASE_CSS
    Path(out_path).write_text(
        f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">{CSP_META}<style>{style}</style></head>'
        f"<body>{sections}</body></html>", encoding="utf-8")
    if renderer.inlined:
        return [f"{renderer.inlined} header/footer/note/text-box blocks drawn once in the text flow"]
    return []


def source_text_runs(contents_dir):
    """Every non-blank text run, for the completeness check."""
    runs = []
    for section in section_files(contents_dir):
        runs += [run_text(t) for t in parse(section).getroot().iter(HP + "t")]
    return [r for r in runs if r.strip()]
