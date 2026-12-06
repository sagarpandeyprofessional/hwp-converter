# Mistakes ledger

Read the Open rules at the start of every session in this repo.

## Open rules

| Date | Mistake | Root cause | Prevention |
|---|---|---|---|
| 2026-12-06 | Week blocks of the syllabus split across pages even after `break-inside: avoid` | "Keep with next" was set on the last row of every merged block, chaining all weeks together; with no legal break left, Chrome cut a table anyway | Only single-row blocks may keep with the next block (`hwpx_tables.keeps_with_next`); `test_last_row_of_a_block_never_chains_to_the_next_block` and `test_syllabus_keeps_each_week_on_one_page` |
| 2026-12-06 | `break-inside: avoid` on `<tbody>` groups was ignored by Chrome | Assumed tbody fragmentation rules work like block rules | Each merged block is printed as its own `<table>`; the week test fails if blocks split |
| 2026-12-06 | Long words like "블렌디드/MOOC" overflowed into the next cell | `word-break: keep-all` with no fallback for a word wider than its cell | `overflow-wrap: anywhere` in `BASE_CSS` |
| 2026-12-06 | Almost hid overflow with `td{overflow:hidden}` | Reached for hiding instead of wrapping | Never clip cell content; the edge check in `verify.py` must stay able to see overflow |
| 2026-12-06 | HWP text check reported `<표>` as missing | `hwp5txt` prints a table placeholder and drops all table text | Reference text comes from `hwp5proc xml` `Text` elements |
| 2026-12-06 | Private-use bracket replacement silently matched nothing (perl `-CSD`) | Did not assert the replacement count | Replacements are covered by `test_hwp_book_brackets_are_real_characters`; leftover private-use symbols are reported as a warning |
| 2026-12-06 | First version shipped 14 defects found by review: CSS/HTML injection from header.xml values, unbounded unzip, nested-table column widths, dropped line breaks/tabs/headers/footers, same-name outputs overwriting each other, section order, landscape forced to portrait, no margins on later .hwp pages, a substring-only completeness check, an edge check that never looked at drawings | Built for the three sample files only, and verified only against them | Run an adversarial review before calling a converter done; every finding has a test in `tests/test_review_fixes.py`; the nested-table, cropped-repeat, colour-injection and same-name tests were seen failing with their fix reverted |
| 2026-12-06 | `--blink-settings=scriptEnabled=false` made headless Chrome write no PDF | Added a flag without re-running the end-to-end tests first | The end-to-end tests run on every change; scripts are blocked by the page's content policy instead |

## Automated

| Rule | Check |
|---|---|
| No split week blocks | `tests/test_convert.py::test_syllabus_keeps_each_week_on_one_page` |
| A4 and inside the page | `tests/test_convert.py`, `verify.check_pdf` on every run |
| Review defects stay fixed | `tests/test_review_fixes.py` |
