"""Word cell and table formatting from CSS: borders, shading, padding, vertical alignment."""
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import _Cell

from .docx_css import box, hex_color, to_mm, to_pt

TWIPS_PER_MM = 1440 / 25.4
SIDES = ("top", "left", "bottom", "right")
BORDER = {"solid": "single", "double": "double", "dashed": "dashed", "dotted": "dotted",
          "groove": "threeDEngrave", "ridge": "threeDEmboss", "inset": "inset", "outset": "outset"}
VALIGN = {"top": WD_CELL_VERTICAL_ALIGNMENT.TOP, "middle": WD_CELL_VERTICAL_ALIGNMENT.CENTER,
          "bottom": WD_CELL_VERTICAL_ALIGNMENT.BOTTOM}
# Elements that follow each tcPr child in the schema; Word rejects children out of order.
AFTER_BORDERS = ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")
AFTER_TBL_BORDERS = ("w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption")


def border(value):
    """(w:val, eighths of a point, RRGGBB) for a CSS border shorthand, or None when it draws nothing."""
    parts = (value or "").split()
    style = next((p for p in parts if p in BORDER or p in ("none", "hidden")), "solid" if parts else None)
    if style not in BORDER:
        return None
    width = next((to_pt(p) for p in parts if to_pt(p) is not None), 0.75)
    color = next((hex_color(p) for p in parts if hex_color(p)), "000000")
    return BORDER[style], min(max(round(width * 8), 2), 96), color


def border_element(tag, spec):
    el = OxmlElement(tag)
    el.set(qn("w:val"), spec[0])
    el.set(qn("w:sz"), str(spec[1]))
    el.set(qn("w:space"), "0")
    el.set(qn("w:color"), spec[2])
    return el


def borders(style, sides, tag):
    """A w:tcBorders or w:tblBorders element for the sides that draw a line, or None."""
    holder = OxmlElement(tag)
    for side in SIDES:
        spec = border(style.get(f"border-{side}", style.get("border"))) if side in sides else None
        if spec:
            holder.append(border_element(f"w:{side}", spec))
    return holder if len(holder) else None


def shading(style):
    fill = hex_color(style.get("background-color") or (style.get("background", "").split() or [""])[0])
    if not fill:
        return None
    shd = OxmlElement("w:shd")
    for name, value in (("val", "clear"), ("color", "auto"), ("fill", fill)):
        shd.set(qn(f"w:{name}"), value)
    return shd


def margins(style):
    pad = box(style.get("padding", ""))
    if not pad:
        return None
    mar = OxmlElement("w:tcMar")
    for side, value in zip(("top", "right", "bottom", "left"), pad):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(round((to_mm(value) or 0) * TWIPS_PER_MM)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    return mar


def style_cell(cell, style, sides):
    tc_pr = cell._tc.get_or_add_tcPr()
    for el, after in ((borders(style, sides, "w:tcBorders"), AFTER_BORDERS),
                      (shading(style), AFTER_BORDERS[1:]), (margins(style), AFTER_BORDERS[3:])):
        if el is not None:
            tc_pr.insert_element_before(el, *after)
    cell.vertical_alignment = VALIGN.get(style.get("vertical-align", "middle"), WD_CELL_VERTICAL_ALIGNMENT.CENTER)


def grid_cell(table, row, col):
    """The w:tc at this grid position itself: table.cell() answers a merge's top cell for every row."""
    start = 0
    for tc in table._tbl.tr_lst[row].tc_lst:
        if start == col:
            return _Cell(tc, table)
        start += tc.grid_span
    return table.cell(row, col)  # only a malformed grid with overlapping spans gets here
