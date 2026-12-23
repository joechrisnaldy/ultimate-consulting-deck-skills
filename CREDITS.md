# Credits

What this skill builds on, and the third-party material bundled with it.

Ultimate Consulting Deck is not affiliated with, endorsed by or connected to McKinsey, BCG, Bain or any consulting firm.

## hire-your-mck (MIT)

[hire-your-mck](https://github.com/brianlee0113/hire-your-mck) by Brian Lee is an agent skill for consulting-style decks. This skill builds on it: its ideas of a traced source for every number, checks before drawing and stops for approval live on here, as do several of its rules and parts of its code. It is under the MIT licence, whose notice is in [`LICENSE`](LICENSE).

## Files derived from hire-your-mck

- `skills/ultimate-consulting-deck/scripts/ucd/checks/rules_numbers.py`: rules V-01, V-02, B-08 and D5
- `skills/ultimate-consulting-deck/scripts/ucd/checks/rules_storyline.py`: rules A-01, A-02, A-04, A-05, A-07, A-09, A-12 and B-04
- `skills/ultimate-consulting-deck/scripts/ucd/draw/chartxlsx.py`: the workbook embedded in each chart
- `skills/ultimate-consulting-deck/scripts/ucd/draw/measure.py`: text measurement
- `skills/ultimate-consulting-deck/scripts/ucd/spec/formula.py`: the evaluator for `calc`
- `skills/ultimate-consulting-deck/scripts/ucd/spec/grade.py`: the confidence grades
- `skills/ultimate-consulting-deck/scripts/ucd/spec/numbers.py`: the figures read from an excerpt
- `skills/ultimate-consulting-deck/scripts/ucd/workbook/xlsx.py`: the source workbook

## Slideworks

Slideworks was an inspiration for the visual style of the default theme. None of its text, templates or files is included.

## Lucide icons (ISC)

The icon masks in `skills/ultimate-consulting-deck/assets/icons/` are rendered from lucide-static 1.83.0 by `tools/regen_icons.mjs`. The licence text follows verbatim.

ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## pypdf (BSD-3-Clause)

`skills/ultimate-consulting-deck/scripts/_vendor/pypdf/` is pypdf 7.2.0, unzipped unchanged from its `py3-none-any` wheel by `tools/vendor_pypdf.py`. `tools/vendor.lock` records the wheel's source and sha256 and a hash of the vendored tree. The licence ships beside it as [`skills/ultimate-consulting-deck/scripts/_vendor/LICENSE`](skills/ultimate-consulting-deck/scripts/_vendor/LICENSE).

Some of its files hold work by others under notices of their own, which are kept in them: the Adobe Glyph List in `_codecs/adobe_glyphs.py`, the Adobe font metrics in `_codecs/core_font_metrics.py` and a class from Django in `_utils.py`.

## python-pptx (MIT)

[python-pptx](https://github.com/scanny/python-pptx) wrote the `.pptx` files in this repository, and each holds parts of its default template, such as the theme and the thumbnail. Copyright (c) 2013 Steve Canny. The terms of its MIT licence are the ones printed above for the Feather icons.

## Liberation Sans (SIL OFL 1.1)

`skills/ultimate-consulting-deck/assets/fonts/` holds the four Liberation Sans 2.1.5 styles, unchanged. They are bundled for measuring text only: the decks name Arial, which has the same letter widths, and no font is embedded in them. The licence is in [`skills/ultimate-consulting-deck/assets/fonts/LICENSE`](skills/ultimate-consulting-deck/assets/fonts/LICENSE).
