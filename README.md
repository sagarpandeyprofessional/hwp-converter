# hwp2pdf

Converts Hancom `.hwp` and `.hwpx` documents to A4 PDFs, saved next to the originals. No Hancom Office or LibreOffice needed.

Every PDF is checked before it is reported as done:

- every page is A4 (portrait, or landscape when the document is landscape)
- no text, border or cell fill runs past the page edge, and no text overlaps other text
- every text run in the source, table cells included, is printed at least as many times as the source holds it

## Use it

Drag files onto **HWP to PDF** in `~/Applications`, or from a terminal:

```bash
hwp2pdf report.hwp syllabus.hwpx          # PDFs beside each file
hwp2pdf ~/Downloads/*.hwp* -o ~/Desktop   # PDFs into one folder
```

Exit code 0 means every file converted and passed the checks.

## How it works

| Input | Parsed by | Then |
|---|---|---|
| `.hwp` (binary) | pyhwp `hwp5html`, plus `hwp5proc xml` for the text check | Hancom private-use symbols (`『』`) mapped to real characters |
| `.hwpx` (zipped XML) | `hwpx_html.py`, reading `header.xml` styles and `section*.xml` | rows joined by merged cells become one unbreakable block |

Chrome (or Chromium, Edge, Brave) prints the HTML headless with a throwaway profile.

Documents are treated as untrusted: only `header.xml` and `section*.xml` are unpacked (200 MB cap), colours and widths are whitelisted before they reach CSS, style attributes are escaped, and the page carries a content policy that blocks scripts, frames and every external load.

Page breaks in `.hwpx` tables: each run of rows tied together by a row span is printed as its own table with `break-inside: avoid`, so a week of a syllabus or a merged header never splits across pages. A short full-width heading row, or a header row directly above a merged block, is kept with the block after it. Only single-row blocks can keep with the next one: chaining merged blocks leaves the browser no legal break point and it cuts one anyway.

## Limits

- Fonts are substituted (Apple SD Gothic Neo for 한컴바탕 and similar), so line breaks differ slightly from 한글.
- Images and equations in `.hwpx` are not drawn yet.
- Headers, footers, footnotes and text boxes are drawn once, where they are anchored, not on every page (a warning says so).
- Only the first section's margins are used for every page.
- A merged block taller than one page still has to split.
- Unmapped private-use symbols are left as-is and reported as a warning.

## Develop

```bash
uv sync
uv run pytest -q          # converts the fixtures end to end, needs Chrome
uv tool install --reinstall .
mac/build-app.sh          # rebuild ~/Applications/HWP to PDF.app
```

## Install

Needs macOS, [uv](https://docs.astral.sh/uv/) and Google Chrome (or Chromium, Edge, Brave).

```bash
uv tool install git+https://github.com/sagarpandeyprofessional/hwp2pdf
```

The test syllabus is anonymised: names, course codes and rooms are placeholders.

## License

MIT, see [LICENSE](LICENSE).
