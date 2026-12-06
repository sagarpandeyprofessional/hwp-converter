"""Group HWPX table rows so a page break never cuts through merged cells."""

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HEADING_MAX_CHARS = 40


def span(tc, axis):
    return int(tc.find(HP + "cellSpan").get(axis))


def max_rowspan(tr):
    return max(span(tc, "rowSpan") for tc in tr.findall(HP + "tc"))


def merged_blocks(trs):
    """Split rows into [start, end) runs so no rowspan crosses a run boundary."""
    blocks, start, reach = [], 0, 0
    for i, tr in enumerate(trs):
        reach = max(reach, i + max_rowspan(tr))
        if reach == i + 1:
            blocks.append((start, i + 1))
            start = i + 1
    return blocks


def keeps_with_next(trs, i, col_count):
    """A one-row heading, or a one-row column header above a merged block, stays with what follows.

    Only call this for single-row blocks: the last row of a merged block must never chain to
    the next block, or long runs of unbreakable blocks force the browser to cut one anyway.
    """
    if i + 1 >= len(trs):
        return False
    cells = trs[i].findall(HP + "tc")
    text = "".join("".join(tc.itertext()) for tc in cells).strip()
    full_width = len(cells) == 1 and str(span(cells[0], "colSpan")) == str(col_count)
    heading = full_width and 0 < len(text) <= HEADING_MAX_CHARS
    return heading or max_rowspan(trs[i + 1]) > 1
