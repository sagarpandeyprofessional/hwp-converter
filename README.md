<p align="center"><img src="docs/logo.png" width="128" alt="hwp2pdf logo"></p>

# hwp2pdf

Converts Hancom `.hwp` and `.hwpx` documents to A4 PDF or Word (`.docx`), your choice. No Hancom Office or LibreOffice needed.

Every PDF is checked before it is reported as done:

- every page is A4 (portrait, or landscape when the document is landscape)
- no text, border or cell fill runs past the page edge, and no text overlaps other text
- every text run in the source, table cells included, is printed at least as many times as the source holds it

Every Word file is checked too: each section is A4, no table is wider than the page, and no source text is missing.

## Use it

Open **HWP to PDF**, pick **PDF** or **Word** at the top, drag files into the window (or click **Choose Files…**, Cmd+O). Each file shows its progress step by step ("Step 2 of 4: Laying out pages"). When the batch finishes the app asks where to save: a Save dialog for one file, a folder picker for several. Double-click a `.hwp` or `.hwpx` file (or use **Open With**, or **File > View Document…**, Cmd+Shift+O) to open it in a preview window. You can zoom (the minus, plus and **Fit** buttons, or Cmd+Minus, Cmd+Plus, Cmd+0), **Print…** (Cmd+P), **Save as PDF…** or **Save as Word…**. The preview shows the same checked A4 pages the PDF gets. To make double-click open this app on a Mac where another app owns these files, choose **HWP to PDF > Open HWP Files with This App**. A file that fails a check shows why and offers **Save Anyway…**.

From a terminal:

```bash
hwp2pdf report.hwp syllabus.hwpx          # PDFs beside each file
hwp2pdf ~/Downloads/*.hwp* -o ~/Desktop   # PDFs into one folder
hwp2pdf report.hwp --format docx           # Word file instead of a PDF
```

Exit code 0 means every file converted and passed the checks. `--json` streams one JSON object per line (`step`, `done`, `failed`); the Mac app reads that.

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
(cd mac/HWPtoPDF && swift test)
mac/build-app.sh          # build the SwiftUI app into ~/Applications/HWP to PDF.app
```

## Install

Needs macOS, [uv](https://docs.astral.sh/uv/) and Google Chrome (or Chromium, Edge, Brave).

```bash
uv tool install git+https://github.com/sagarpandeyprofessional/hwp-converter
```

The test syllabus is anonymised: names, course codes and rooms are placeholders.

## License

[PolyForm Strict 1.0.0](LICENSE): you may use it for personal, noncommercial purposes.
You may not use it commercially, share or sell copies, or publish changed versions. For any other
use, open an issue to ask for a licence.

hwp2pdf calls [pyhwp](https://github.com/mete0r/pyhwp) as a separate tool to read `.hwp` files.
pyhwp has its own licence (AGPL-3.0-or-later), which this licence does not change.
