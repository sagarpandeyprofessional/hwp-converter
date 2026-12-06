"""Check a finished PDF: A4 pages, nothing past the page edge or overlapping, no text lost."""
import re

import pymupdf

PT_PER_MM = 72 / 25.4
A4_MM = (210, 297)
EDGE_TOLERANCE_PT = 0.5
# Two words overlap when their shared area exceeds this share of the smaller word.
OVERLAP_SHARE = 0.3
WHITE = (1.0, 1.0, 1.0)


def squash(text):
    return re.sub(r"\s+", "", text)


def page_mm(page):
    return round(page.rect.width / PT_PER_MM), round(page.rect.height / PT_PER_MM)


def outside(page, rect):
    bounds = page.rect + (-EDGE_TOLERANCE_PT, -EDGE_TOLERANCE_PT, EDGE_TOLERANCE_PT, EDGE_TOLERANCE_PT)
    return not bounds.contains(rect)


def drawing_problems(page, number):
    """Borders and coloured fills that run past the page (white page backgrounds excluded)."""
    for drawing in page.get_drawings():
        ink = drawing.get("color") not in (None, WHITE) or drawing.get("fill") not in (None, WHITE)
        if ink and outside(page, drawing["rect"]):
            return [f"page {number}: a table border or fill runs past the page edge"]
    return []


def overlap_problems(page, number):
    words = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    words.sort(key=lambda r: (round(r.y0), r.x0))
    for i, a in enumerate(words):
        for b in words[i + 1:]:
            if b.y0 >= a.y1:
                break
            shared = (a & b).get_area()
            if shared > OVERLAP_SHARE * min(a.get_area(), b.get_area()):
                return [f"page {number}: text overlaps other text near ({a.x0:.0f}, {a.y0:.0f}) pt"]
    return []


def page_problems(doc):
    problems = []
    for number, page in enumerate(doc, start=1):
        if sorted(page_mm(page)) != sorted(A4_MM):
            problems.append(f"page {number} is {page_mm(page)[0]}x{page_mm(page)[1]} mm, not A4")
        for x0, y0, x1, y1, text, *_ in page.get_text("blocks", clip=pymupdf.INFINITE_RECT()):
            if outside(page, pymupdf.Rect(x0, y0, x1, y1)):
                problems.append(f"page {number}: text runs past the page edge: {text.strip()[:40]!r}")
        problems += drawing_problems(page, number) + overlap_problems(page, number)
    return problems


def missing_text(doc, source_runs):
    """Runs printed fewer times than the source holds them, so a cropped '합계' is not hidden by another."""
    printed = squash("".join(page.get_text() for page in doc))
    source = squash("".join(source_runs))
    return [run for run in dict.fromkeys(source_runs)
            if printed.count(squash(run)) < source.count(squash(run))]


def check_pdf(pdf_path, source_runs):
    """Return (problems, page_count); no problems means the PDF is good."""
    doc = pymupdf.open(pdf_path)
    problems = page_problems(doc)
    lost = missing_text(doc, source_runs)
    if lost:
        problems.append(f"{len(lost)} text pieces missing or printed too few times, first: {lost[0][:40]!r}")
    return problems, doc.page_count
