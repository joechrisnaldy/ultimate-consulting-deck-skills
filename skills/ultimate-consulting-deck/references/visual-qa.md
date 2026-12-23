# Visual check

The scripts measure boxes; they do not see the page. Look at every slide once it is drawn.

```
python -I <skill>/scripts/qa_render.py <deck>.pptx --out qa-pass
```

This writes `qa-pass/contact_sheet.png`, all slides at a glance, and `qa-pass/qa/s-01.png` onwards, one per slide. The
last line's `visual_check` says what happened:

| Value | Meaning | What to do |
|---|---|---|
| `drawn, not yet looked at` | The pages were drawn | Open every one |
| `skipped: no LibreOffice` | Nothing was converted | Say "not visually checked", with this reason |
| `skipped: no pdftoppm` | The deck converts and has the right page count, but there are no pictures | The same |
| `failed: ...` | The conversion broke or ran out of time | Try once more with a longer `--timeout`, then say so |

If you cannot view images, the deck is not visually checked even when the pages were drawn. Say so. A PDF or a file
listing does not count as looking.

## The contact sheet first

- The order is cover, executive summary, agenda, then each section behind its divider, then the end slide. When
  `meta.dividers` is `false` there are no dividers. A quick deck is its own slides and nothing else.
- No slide looks empty, and none looks like a wall of text.
- Slides with the same job look alike. No layout repeats so often that the deck feels stamped out.
- The highlight colour draws the eye to at most one place on each content slide. Number chips do not count, and
  `what_changed` and `residual_table` have no highlight. Three more are by design: `plan_grid` colours its fourth phase
  like its first, `options_matrix` the winner's letter and verdict, and a `band` is always filled with the highlight
  colour, so a chart above it with its own highlight makes two places.
- Tags at the top left are the ones you expect, such as "ILLUSTRATIVE: DATA NEEDED" or "Outside the case".

## Then each page

Open each `s-NN.png` on its own; text on the contact sheet is too small to judge.

- **Title:** two lines at most, no lonely word, nothing cut off. The body proves it: find each number, each comparing
  word (cheaper, tighter, largest) and each word that says something is finished (settled, secured, done) in the
  exhibit. Check a comparison against every option shown, not only the weakest.
- **Text:** nothing touches a border, runs under a shape or gets cut. The smallest text is still readable.
- **Alignment:** columns, rows and chips line up. Gaps between equal things are equal.
- **Balance:** no panel is half empty beside a crowded one. White space around the content is fine; a large panel with
  two words in it is not.
- **Colour:** red and green mark bad and good only. Amber marks caution, a milestone or the winning option only.
- **Charts:** every bar or line has a label and the unit is stated. The highlighted one is the one the title talks
  about. Heights look right against the numbers. No benchmark line, arrow or rule touches a value label, and no label
  touches the edge of its bar.
- **Tables:** numbers line up, header words match their columns, and rating words are in the right cells.
- **Pictures:** each is sharp, whole and readable at this size, and its caption says what to see in it.
- **Numbers:** read three on each page against `data.json`, with their units.
- **Foot of the page:** source line, footnotes and page number are there and do not run into each other.

In a restyle, open the old slide beside each new page, too. The new page says the same thing, with the same conditions,
and nothing the old one showed has gone without a word.

## After looking

Write one line for every page: its number, whether the body proves the title, and each defect with the change to the
spec, or "none". Fix all of them, build again, and look at the changed slides and their neighbours. Finish with one
full pass on the final file. LibreOffice draws some text a little differently from PowerPoint, so a hairline shift is
not a defect, but text that overflows is.
