"""Word page setup: A4 section from the page's @page rule, Malgun Gothic as the document font."""
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from .docx_css import page_setup

FONT = "Malgun Gothic"
DEFAULT_MARGIN_MM = 20.0
A4_MM = (210, 297)


def set_fonts(doc):
    """Malgun Gothic for Korean and Latin alike, with no theme font left to override it."""
    holders = [doc.styles["Normal"].element.get_or_add_rPr()]
    default = doc.styles.element.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}")
    if default is not None:
        if default.find(qn("w:rPr")) is None:
            default.append(OxmlElement("w:rPr"))
        holders.append(default.find(qn("w:rPr")))
    for rpr in holders:
        fonts = rpr.get_or_add_rFonts()
        for name in list(fonts.attrib):
            if name.endswith("Theme"):
                del fonts.attrib[name]
        for name in ("ascii", "hAnsi", "eastAsia", "cs"):
            fonts.set(qn(f"w:{name}"), FONT)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(10)
    normal.paragraph_format.space_before = normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0


def setup_section(doc, css, warnings):
    """A4 in the page's orientation with its margins; return the printable width in mm."""
    found = page_setup(css)
    if found is None:
        warnings["no @page rule: A4 portrait with 20 mm margins used"] += 1
        found = (False, (DEFAULT_MARGIN_MM,) * 4)
    landscape, (top, right, bottom, left) = found
    section = doc.sections[0]
    width, height = (A4_MM[1], A4_MM[0]) if landscape else A4_MM
    section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = Mm(width), Mm(height)
    section.top_margin, section.right_margin = Mm(top), Mm(right)
    section.bottom_margin, section.left_margin = Mm(bottom), Mm(left)
    return width - left - right
