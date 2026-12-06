"""HTML tables to Word tables: one grid per group of Chrome blocks, merged cells, fixed widths, borders."""
import math
import re
from bisect import bisect_right

from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.exceptions import InvalidSpanError
from docx.oxml.ns import qn
from docx.shared import Mm, Twips
from docx.table import _Cell

from .docx_cells import AFTER_TBL_BORDERS, SIDES, borders, grid_cell, style_cell
from .docx_css import box, declarations, to_mm

TWIPS_PER_MM = 1440 / 25.4
MAX_SPAN = 1000
# Word shows at most 63 columns; python-docx builds every grid cell, so the grid needs a budget too.
MAX_COLS = 63
MAX_GRID_CELLS = 20_000
PERCENT = re.compile(r"\d+\.?\d*|\.\d+")
TABLE_PARTS = {"tbody", "thead", "tfoot"}


class Sink:
    """Where paragraphs and tables go: the document body or one table cell."""

    def __init__(self, container, fresh=None):
        self.container, self.fresh = container, fresh

    def last_is_table(self):
        parent = self.container._tc if isinstance(self.container, _Cell) else self.container.element.body
        content = [c for c in parent if c.tag in (qn("w:p"), qn("w:tbl"))]
        return bool(content) and content[-1].tag == qn("w:tbl")

    def paragraph(self):
        if self.fresh is not None:
            paragraph, self.fresh = self.fresh, None
            return paragraph
        return self.container.add_paragraph()

    def table(self, rows, cols):
        """A new table, never directly after another one: Word would fuse the two."""
        if self.fresh is not None:
            unused, self.fresh = self.fresh._p, None
            before = unused.getprevious()
            if before is None or before.tag != qn("w:tbl"):  # otherwise it stays as the separator
                unused.getparent().remove(unused)
        if self.last_is_table():
            self.container.add_paragraph()
        table = self.container.add_table(rows, cols)
        if isinstance(self.container, _Cell):  # python-docx closed the cell with an empty paragraph
            self.fresh = self.container.paragraphs[-1]
        return table


def block_key(table):
    """Tables Chrome got as separate blocks of one table share this colgroup and width."""
    cols = [c.get("style", "") for c in table.iter("col")]
    return tuple(cols), declarations(table.get("style")).get("width")


def span(td, name):
    try:
        return min(max(int(td.get(name) or 1), 1), MAX_SPAN)
    except ValueError:
        return 1


def rows_of(table, warn):
    rows = []
    for child in table:
        if child.tag == "tr":
            rows.append(child)
        elif child.tag in TABLE_PARTS:
            rows += [tr for tr in child if tr.tag == "tr"]
        elif isinstance(child.tag, str) and child.tag not in ("colgroup", "col"):
            warn(f"<{child.tag}> inside a table not copied into Word")
    return rows


def place(trs):
    """[(row, col, rowspan, colspan, td)] on the HTML table grid, and the column count."""
    taken, placed, area = set(), [], 0
    for r, tr in enumerate(trs):
        c = 0
        for td in (cell for cell in tr if cell.tag in ("td", "th")):
            while (r, c) in taken:
                c += 1
            rs, cs = min(span(td, "rowspan"), len(trs) - r), span(td, "colspan")
            area += rs * cs
            if area > MAX_GRID_CELLS:
                raise ValueError(f"table too large for Word (more than {MAX_GRID_CELLS} cells)")
            placed.append((r, c, rs, cs, td))
            taken |= {(i, j) for i in range(r, r + rs) for j in range(c, c + cs)}
            c += cs
    return placed, max((j for _, j in taken), default=0) + 1


def compact(placed, ncols):
    """Past Word's column limit, drop grid columns no cell starts in (hostile spans make thousands)."""
    if ncols <= MAX_COLS:
        return placed, ncols
    starts = sorted({c for _, c, _, _, _ in placed})
    out = []
    for r, c, rs, cs, td in placed:
        first = bisect_right(starts, c) - 1
        out.append((r, first, rs, bisect_right(starts, c + cs - 1) - first, td))
    return out, len(starts)


def percent_widths(table, ncols):
    cols = [c.get("style", "") for c in table.iter("col")]
    widths = [declarations(c).get("width", "") for c in cols]
    if len(widths) != ncols or not all(w.endswith("%") for w in widths):
        return None
    values = [float(w[:-1] or 0) for w in widths]
    return values if sum(values) > 0 else None


def cell_widths(placed, ncols, table_mm):
    """Millimetre widths from single-column cells; columns without one share what the table has left."""
    cols = [None] * ncols
    for _, c, _, cs, td in placed:
        width = to_mm(declarations(td.get("style")).get("width"))
        if cs == 1 and cols[c] is None and width:
            cols[c] = width
    known, unknown = sum(w for w in cols if w), cols.count(None)
    if unknown:
        share = (table_mm - known) / unknown if table_mm > known else table_mm / ncols
        cols = [w or share for w in cols]
    return cols


def table_width_mm(width, avail_mm):
    """The table's CSS width (a length or a percent of its container), never more than avail_mm."""
    width = (width or "").strip()
    if width.endswith("%"):
        number = width[:-1]
        if PERCENT.fullmatch(number) and float(number) > 0:
            return min(float(number) * avail_mm / 100, avail_mm)
        return avail_mm
    return min(to_mm(width) or avail_mm, avail_mm)


def column_mm(group, placed, ncols, avail_mm, width):
    """Column widths in mm that never add up to more than avail_mm."""
    table_mm = table_width_mm(width, avail_mm)
    percents = percent_widths(group[0], ncols)
    if percents:
        return [table_mm * p / sum(percents) for p in percents]
    cols = cell_widths(placed, ncols, table_mm)
    scale = min(1.0, avail_mm / sum(cols))
    return [w * scale for w in cols]


def fix_layout(table, cols_twips, style):
    """Fixed layout, explicit grid and cell widths, table borders and centring from the CSS."""
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    width = tbl_pr.find(qn("w:tblW"))
    width.set(qn("w:type"), "dxa")
    width.set(qn("w:w"), str(sum(cols_twips)))
    for col, twips in zip(table.columns, cols_twips):
        col.width = Twips(twips)
    for tr in table._tbl.tr_lst:
        for tc, twips in zip(tr.tc_lst, cols_twips):
            tc.width = Twips(twips)
    outer = borders(style, SIDES, "w:tblBorders")
    if outer is not None:
        tbl_pr.insert_element_before(outer, *AFTER_TBL_BORDERS)
    if "auto" in style.get("margin", "") or style.get("margin-left") == "auto":
        table.alignment = WD_TABLE_ALIGNMENT.CENTER


def merge(table, placed, warn):
    for r, c, rs, cs, _ in placed:
        if rs > 1 or cs > 1:
            try:
                table.cell(r, c).merge(table.cell(r + rs - 1, c + cs - 1))
            except InvalidSpanError:
                warn("overlapping merged cells left unmerged")


def row_heights(table, placed, styles):
    heights = {}
    for (r, _, rs, _, _), style in zip(placed, styles):
        height = to_mm(style.get("height"))
        if rs == 1 and height:
            heights[r] = max(heights.get(r, 0), height)
    for r, height in heights.items():
        table.rows[r].height = Mm(height)
        table.rows[r].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST


def fill(writer, table, placed, styles, cols_mm):
    for (r, c, rs, cs, td), (row_style, style) in zip(placed, styles):
        for i in range(r, r + rs):
            sides = {"left", "right"} | ({"top"} if i == r else set()) | ({"bottom"} if i == r + rs - 1 else set())
            style_cell(grid_cell(table, i, c), style, sides)
        pad = box(style.get("padding", "")) or ("0",) * 4
        inner = sum(cols_mm[c:c + cs]) - (to_mm(pad[1]) or 0) - (to_mm(pad[3]) or 0)
        cell = table.cell(r, c)
        writer.block(td, row_style, Sink(cell, cell.paragraphs[0]), max(inner, 1.0))


def add_table(writer, group, parent_style, sink, avail_mm):
    """Write consecutive HTML tables that Chrome needed as separate blocks as one Word table."""
    def warn(message):
        writer.warnings[message] += 1

    style = writer.style(group[0], parent_style)
    trs = [tr for table in group for tr in rows_of(table, warn)]
    placed, ncols = compact(*place(trs))
    if not trs or not placed:
        return
    if len(trs) * ncols > MAX_GRID_CELLS:
        raise ValueError(f"table too large for Word ({len(trs)} rows x {ncols} columns)")
    cols_mm = column_mm(group, placed, ncols, avail_mm, style.get("width"))
    cols_twips = [math.floor(w * TWIPS_PER_MM) for w in cols_mm]
    table = sink.table(len(trs), ncols)
    fix_layout(table, cols_twips, style)
    merge(table, placed, warn)
    row_styles = [writer.style(td.getparent(), style) for *_, td in placed]
    styles = [(row, writer.style(td, row)) for row, (*_, td) in zip(row_styles, placed)]
    row_heights(table, placed, [cell for _, cell in styles])
    fill(writer, table, placed, styles, cols_mm)
