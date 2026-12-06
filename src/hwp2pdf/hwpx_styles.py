"""Turn HWPX header.xml character, paragraph and border styles into CSS strings."""
from defusedxml.ElementTree import parse

from .safety import safe_color, safe_length

HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"
ALIGN = {"LEFT": "left", "RIGHT": "right", "CENTER": "center", "JUSTIFY": "justify", "DISTRIBUTE": "justify"}
BORDER = {"NONE": "none", "SOLID": "solid", "DOUBLE_SLIM": "double", "DASH": "dashed", "DOT": "dotted"}
# Hancom's percent line spacing is measured against a taller em box than CSS uses.
LINE_HEIGHT_SCALE = 0.85


def char_css(c):
    css = [f"font-size:{int(c.get('height')) / 100:.1f}pt", f"color:{safe_color(c.get('textColor'))}"]
    if c.find(HH + "bold") is not None:
        css.append("font-weight:700")
    if c.find(HH + "italic") is not None:
        css.append("font-style:italic")
    underline = c.find(HH + "underline")
    if underline is not None and underline.get("type") not in (None, "NONE"):
        css.append("text-decoration:underline")
    return ";".join(css)


def para_css(p):
    align = p.find(HH + "align")
    css = [f"text-align:{ALIGN.get(align.get('horizontal'), 'left') if align is not None else 'left'}"]
    spacing = p.find(f".//{HH}lineSpacing")
    if spacing is not None and spacing.get("type") == "PERCENT":
        css.append(f"line-height:{int(spacing.get('value')) / 100 * LINE_HEIGHT_SCALE:.2f}")
    return ";".join(css)


def fill_css(b):
    css = []
    for side in ("left", "right", "top", "bottom"):
        edge = b.find(f"{HH}{side}Border")
        if edge is None:
            css.append(f"border-{side}:none")
            continue
        style = BORDER.get(edge.get("type"), "solid")
        css.append(f"border-{side}:{safe_length(edge.get('width'))} {style} {safe_color(edge.get('color'))}")
    brush = b.find(f".//{HC}winBrush")
    if brush is not None and safe_color(brush.get("faceColor"), ""):
        css.append(f"background:{brush.get('faceColor')}")
    return ";".join(css)


def load_styles(header_path):
    """Return (chars, paras, fills): id -> CSS declarations."""
    root = parse(header_path).getroot()
    chars = {c.get("id"): char_css(c) for c in root.iter(HH + "charPr")}
    paras = {p.get("id"): para_css(p) for p in root.iter(HH + "paraPr")}
    fills = {b.get("id"): fill_css(b) for b in root.iter(HH + "borderFill")}
    return chars, paras, fills
