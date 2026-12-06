"""Exact column widths for pyhwp's tables.

pyhwp writes each cell's width but no columns, so the browser's automatic table layout shares the
width out by content: a form's text column shrinks, its lines wrap more and the page runs over.
Each table gets a <colgroup> solved from its cells and a fixed layout, as Hancom draws it.
"""
import re
from collections import deque

TAG = re.compile(r"<(/?)(table|tr|td)\b([^>]*)>")
WIDTH = re.compile(r"width:\s*([\d.]+)mm")


def number_attr(attrs, name):
    found = re.search(rf'{name}="(\d+)"', attrs)
    return int(found.group(1)) if found else 1


def read_tables(page):
    """[{opening tag span, declared width, rows of (colspan, rowspan, width)}], inner tables first."""
    tables, stack = [], []
    for tag in TAG.finditer(page):
        closing, name, attrs = tag.groups()
        if name == "table" and not closing:
            width = WIDTH.search(attrs)
            stack.append({"open": tag.span(), "rows": [], "width": float(width.group(1)) if width else None})
        elif name == "table" and stack:
            tables.append(stack.pop())
        elif name == "tr" and not closing and stack:
            stack[-1]["rows"].append([])
        elif name == "td" and not closing and stack and stack[-1]["rows"]:
            width = WIDTH.search(attrs)
            stack[-1]["rows"][-1].append((number_attr(attrs, "colspan"), number_attr(attrs, "rowspan"),
                                          float(width.group(1)) if width else None))
    return tables


def cell_spans(rows):
    """[(first column, colspan, width)] per row, with columns taken by row spans above skipped."""
    taken, spans = {}, []
    for r, row in enumerate(rows):
        col = 0
        spans.append([])
        for colspan, rowspan, width in row:
            while (r, col) in taken:
                col += 1
            for dr in range(rowspan):
                for dc in range(colspan):
                    taken[(r + dr, col + dc)] = True
            spans[-1].append((col, colspan, width))
            col += colspan
    return spans


def scaled_to_table(rows, table_width):
    """Hancom stores some full rows a cell padding narrower than the table; stretch those to its width.

    Rows that already match come first, so their edges win where two rows disagree.
    """
    count = max((col + span for row in rows for col, span, _ in row), default=0)
    exact, stretched = [], []
    for row in rows:
        total = sum(w for _, _, w in row if w is not None)
        full = row and row[0][0] == 0 and row[-1][0] + row[-1][1] == count and None not in [w for *_, w in row]
        if not full or not table_width or abs(total - table_width) < 0.05:
            exact.extend(row)
        else:
            stretched.extend((col, span, w * table_width / total) for col, span, w in row)
    return exact + stretched


def fill_between(edge, count):
    """An edge no cell ends on sits evenly between the pinned edges around it."""
    pinned = sorted(edge)
    for left, right in zip(pinned, pinned[1:]):
        for i in range(left + 1, right):
            edge[i] = edge[left] + (edge[right] - edge[left]) * (i - left) / (right - left)


def solve_columns(spans):
    """Column widths in mm from edge-to-edge constraints, or None when the table's width is not pinned."""
    count = max((col + span for col, span, _ in spans), default=0)
    links = {i: [] for i in range(count + 1)}
    for col, span, width in spans:
        if width is not None:
            links[col].append((col + span, width))
            links[col + span].append((col, -width))
    edge, queue = {0: 0.0}, deque([0])
    while queue:
        at = queue.popleft()
        for to, width in links[at]:
            if to not in edge:
                edge[to] = edge[at] + width
                queue.append(to)
    if count == 0 or count not in edge:
        return None
    fill_between(edge, count)
    widths = [edge[i + 1] - edge[i] for i in range(count)]
    return widths if all(w > 0 for w in widths) else None


def add_column_widths(page):
    edits = []
    for table in read_tables(page):
        widths = solve_columns(scaled_to_table(cell_spans(table["rows"]), table["width"]))
        if widths:
            cols = "".join(f'<col style="width:{w:.2f}mm"/>' for w in widths)
            edits.append((table["open"], f"<colgroup>{cols}</colgroup>"))
    for (start, end), colgroup in sorted(edits, reverse=True):
        opening = page[start:end].replace('style="', 'style="table-layout:fixed;', 1)
        page = page[:start] + opening + colgroup + page[end:]
    return page
