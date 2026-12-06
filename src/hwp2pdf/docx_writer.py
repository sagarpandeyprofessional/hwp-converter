"""Turn the print HTML (the same page Chrome prints) into an A4 Word document."""
import re
from collections import Counter
from pathlib import Path

import lxml.html
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.shared import Pt, RGBColor

from . import docx_tables
from .docx_tables import Sink
from .docx_css import StyleSheet, box, font_pt, hex_color, to_pt
from .docx_page import set_fonts, setup_section

BLOCK_TAGS = {"html", "body", "div", "p", "section", "article", "main", "header", "footer", "center",
              "blockquote", "form", "ul", "ol", "li", "dl", "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6"}
INLINE_TAGS = {"span", "b", "strong", "i", "em", "u", "font", "small", "big", "sub", "sup", "label",
               "code", "s", "strike", "mark", "abbr", "cite", "q", "nobr", "a"}
SILENT_TAGS = {"head", "style", "meta", "title", "link"}
MEDIA_TAGS = {"img", "svg", "canvas", "object", "embed", "iframe", "video", "audio", "picture", "math",
              "input", "select", "textarea", "button", "script", "noscript", "template", "hr"}
TAG_STYLE = {"b": {"font-weight": "700"}, "strong": {"font-weight": "700"}, "i": {"font-style": "italic"},
             "em": {"font-style": "italic"}, "u": {"text-decoration": "underline"},
             "h1": {"font-weight": "700"}, "h2": {"font-weight": "700"}, "h3": {"font-weight": "700"}}
ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
BOLD = {"bold", "bolder", "600", "700", "800", "900"}
# Word's own limits: font size, paragraph spacing and exact line height in points, line multiple.
MAX_FONT_PT = 1638.0
MAX_SPACING_PT = 1584.0
LINE_MULTIPLE = (0.06, 132.0)
NUMBER = re.compile(r"\d+\.?\d*|\.\d+")


class Writer:
    def __init__(self, sheet):
        self.sheet = sheet
        self.warnings = Counter()

    def style(self, el, parent_style):
        style = self.sheet.computed(el, parent_style)
        own = self.sheet.own(el)
        style.update({k: v for k, v in TAG_STYLE.get(el.tag, {}).items() if k not in own})
        return style

    def block(self, el, parent_style, sink, avail_mm):
        style = self.style(el, parent_style)
        if is_new_section(el):
            sink.paragraph().add_run().add_break(WD_BREAK.PAGE)
        if not any(kind(c) in ("block", "table") for c in el):
            self.inline_content(el, style, self.paragraph(sink, self.tallest_line(el, style)))
            return
        self.mixed(el, style, sink, avail_mm)

    def tallest_line(self, el, style):
        """Word sets line spacing per paragraph; Chrome sizes each line by its tallest span (pyhwp puts
        line-height on the spans), so the paragraph takes the largest line multiple among them."""
        heights = [style.get("line-height", "")]
        heights += [self.style(c, style).get("line-height", "") for c in el if kind(c) == "inline"]
        factors = [float(h) for h in heights if NUMBER.fullmatch(h.strip())]
        return {**style, "line-height": str(max(factors))} if factors else style

    def mixed(self, el, style, sink, avail_mm):
        """Children that mix blocks, tables and loose text: each text stretch is its own paragraph."""
        current = None
        children = list(el)
        if (el.text or "").strip():
            current = self.paragraph(sink, style)
            add_text(current, el.text, style)
        i = 0
        while i < len(children):
            child, what = children[i], kind(children[i])
            if what == "table":
                group = table_group(children, i)
                docx_tables.add_table(self, group, style, sink, avail_mm)
                i, current = i + len(group) - 1, None
            elif what == "block":
                self.block(child, style, sink, avail_mm)
                current = None
            elif what != "comment":
                current = current or self.paragraph(sink, style)
                self.inline(child, style, current)
            tail = children[i].tail or ""
            if tail.strip() or (current is not None and tail):
                current = current or self.paragraph(sink, style)
                add_text(current, tail, style)
            i += 1

    def paragraph(self, sink, style):
        paragraph = sink.paragraph()
        format_paragraph(paragraph, style)
        return paragraph

    def inline_content(self, el, style, paragraph):
        if el.text:
            add_text(paragraph, el.text, style)
        for child in el:
            self.inline(child, style, paragraph)
            if child.tail:
                add_text(paragraph, child.tail, style)

    def inline(self, el, parent_style, paragraph):
        what = kind(el)
        if what == "comment":
            return
        if el.tag == "br":
            paragraph.add_run().add_break()
            return
        if what in ("media", "table", "block"):
            self.skipped(el, paragraph, parent_style)
            return
        if what == "unknown":
            self.warnings[f"unknown <{el.tag}> kept as plain text"] += 1
        elif el.tag == "a" and el.get("href"):
            self.warnings["link targets are not kept, only their text"] += 1
        self.inline_content(el, self.style(el, parent_style), paragraph)

    def skipped(self, el, paragraph, style):
        """Media cannot be copied; a table or block inside running text keeps its text."""
        if kind(el) == "media":
            self.warnings[f"<{el.tag}> not copied into Word"] += 1
            return
        self.warnings[f"<{el.tag}> inside running text kept as plain text"] += 1
        add_text(paragraph, el.text_content(), style)


def kind(el):
    if not isinstance(el.tag, str):
        return "comment"
    if el.tag == "table":
        return "table"
    if el.tag in BLOCK_TAGS:
        return "block"
    if el.tag in INLINE_TAGS or el.tag == "br":
        return "inline"
    if el.tag in SILENT_TAGS:
        return "comment"
    return "media" if el.tag in MEDIA_TAGS else "unknown"


def is_new_section(el):
    classes = {c.lower() for c in (el.get("class") or "").split()}
    previous = el.getprevious()
    return ("section" in classes and previous is not None
            and "section" in {c.lower() for c in (previous.get("class") or "").split()})


def table_group(children, start):
    """Consecutive table.block siblings sharing one colgroup and width: one table split for Chrome."""
    group = [children[start]]
    if "block" not in (children[start].get("class") or "").split():
        return group
    key = docx_tables.block_key(children[start])
    for el in children[start + 1:]:
        if group[-1].tail and group[-1].tail.strip():
            break
        if kind(el) != "table" or docx_tables.block_key(el) != key:
            break
        group.append(el)
    return group


def add_text(paragraph, text, style):
    if "pre" not in style.get("white-space", ""):
        text = re.sub(r"[\r\n\t]", " ", text)
    if not text:
        return
    run = paragraph.add_run(text)  # python-docx turns \n into w:br and \t into w:tab
    font = run.font
    font.size = Pt(round(min(font_pt(style), MAX_FONT_PT) * 2) / 2)
    font.bold = style.get("font-weight", "").lower() in BOLD
    font.italic = style.get("font-style", "").lower() in ("italic", "oblique")
    font.underline = "underline" in style.get("text-decoration", "")
    color = hex_color(style.get("color"))
    if color:
        font.color.rgb = RGBColor.from_string(color)


def format_paragraph(paragraph, style):
    fmt = paragraph.paragraph_format
    align = ALIGN.get(style.get("text-align", "").lower())
    if align is not None:
        paragraph.alignment = align
    margins = box(style.get("margin", "")) or ("0",) * 4
    side = {name: to_pt(style.get(f"margin-{name}", margins[i]))
            for i, name in enumerate(("top", "right", "bottom", "left"))}
    indent = to_pt(style.get("text-indent"))
    if side["left"]:
        fmt.left_indent = Pt(side["left"])
    if side["right"]:
        fmt.right_indent = Pt(side["right"])
    if indent:
        fmt.first_line_indent = Pt(indent)
    if side["top"] and side["top"] > 0:
        fmt.space_before = Pt(min(side["top"], MAX_SPACING_PT))
    if side["bottom"] and side["bottom"] > 0:
        fmt.space_after = Pt(min(side["bottom"], MAX_SPACING_PT))
    line_height(fmt, style)


def line_height(fmt, style):
    """CSS line-height: a number or percent becomes a Word line multiple, a length an exact height."""
    value = style.get("line-height", "").strip().lower()
    if NUMBER.fullmatch(value) or (value.endswith("%") and NUMBER.fullmatch(value[:-1])):
        factor = float(value[:-1]) / 100 if value.endswith("%") else float(value)
        if factor > 0:
            fmt.line_spacing = min(max(factor, LINE_MULTIPLE[0]), LINE_MULTIPLE[1])
        return
    exact = to_pt(value)
    if exact and exact > 0:
        fmt.line_spacing = Pt(min(exact, MAX_SPACING_PT))
        fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY


def html_to_docx(html_path: Path, docx_path: Path) -> list[str]:
    """Write docx_path from the print HTML at html_path; return warnings about anything not carried over."""
    parser = lxml.html.HTMLParser(encoding="utf-8", no_network=True, remove_comments=True, remove_pis=True)
    root = lxml.html.document_fromstring(Path(html_path).read_bytes(), parser=parser)
    css = "".join(s.text or "" for s in root.iter("style"))
    doc = Document()
    set_fonts(doc)
    writer = Writer(StyleSheet(css))
    printable_mm = setup_section(doc, css, writer.warnings)
    body = root.find("body")
    writer.block(body if body is not None else root, {}, Sink(doc), printable_mm)
    doc.save(docx_path)
    return [f"{message} ({count}x)" if count > 1 else message for message, count in writer.warnings.items()]
