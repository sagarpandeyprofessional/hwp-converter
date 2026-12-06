"""Check a finished .docx: A4 sections, tables inside the printable width, no text lost."""
import zipfile

from defusedxml.ElementTree import fromstring

from .verify import squash

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TWIPS_PER_MM = 1440 / 25.4
A4_MM = (210, 297)
SIZE_TOLERANCE_MM = 1
WIDTH_TOLERANCE_TWIPS = 2
WHITESPACE_TAGS = {W + "br": "\n", W + "tab": "\t", W + "cr": "\n"}


def body(docx_path):
    with zipfile.ZipFile(docx_path) as package:
        return fromstring(package.read("word/document.xml")).find(W + "body")


def text_of(element):
    """Every w:t in document order, tables included, with breaks and tabs as whitespace."""
    parts = []
    for node in element.iter():
        if node.tag == W + "t":
            parts.append(node.text or "")
        elif node.tag in WHITESPACE_TAGS:
            parts.append(WHITESPACE_TAGS[node.tag])
        elif node.tag == W + "p":
            parts.append("\n")
    return "".join(parts)


def docx_text(docx_path):
    return text_of(body(docx_path))


def sections(root):
    """[(sectPr, tables in that section)], walking the body in order."""
    found, tables = [], []
    for child in root:
        if child.tag == W + "tbl":
            tables.append(child)
        sect = child if child.tag == W + "sectPr" else child.find(f"{W}pPr/{W}sectPr")
        if sect is not None:
            found.append((sect, tables))
            tables = []
    return found


def twips(element, name, default=0):
    value = element.get(W + name) if element is not None else None
    return int(value) if value else default


def section_problems(number, sect, tables):
    size, margins = sect.find(W + "pgSz"), sect.find(W + "pgMar")
    width, height = twips(size, "w"), twips(size, "h")
    mm = sorted((width / TWIPS_PER_MM, height / TWIPS_PER_MM))
    problems = []
    if any(abs(a - b) > SIZE_TOLERANCE_MM for a, b in zip(mm, A4_MM)):
        problems.append(f"section {number} is {mm[0]:.0f}x{mm[1]:.0f} mm, not A4")
    printable = width - twips(margins, "left") - twips(margins, "right")
    for index, table in enumerate(t for top in tables for t in top.iter(W + "tbl")):
        grid = sum(twips(col, "w") for col in table.find(W + "tblGrid"))
        if grid > printable + WIDTH_TOLERANCE_TWIPS:
            problems.append(f"section {number}: table {index + 1} is {grid / TWIPS_PER_MM:.1f} mm wide, "
                            f"wider than the printable width {printable / TWIPS_PER_MM:.1f} mm")
    return problems


def missing_runs(text, source_runs):
    """Runs the document holds fewer times than the source does (same rule as verify.missing_text)."""
    printed, source = squash(text), squash("".join(source_runs))
    return [run for run in dict.fromkeys(source_runs) if printed.count(squash(run)) < source.count(squash(run))]


def check_docx(docx_path, source_runs):
    """Return (problems, None): Word paginates the document itself, so there is no page count."""
    root = body(docx_path)
    problems = []
    for number, (sect, tables) in enumerate(sections(root), start=1):
        problems += section_problems(number, sect, tables)
    lost = missing_runs(text_of(root), source_runs)
    if lost:
        problems.append(f"{len(lost)} text pieces missing or present too few times, first: {lost[0][:40]!r}")
    return problems, None
