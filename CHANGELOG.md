# Changelog

## 1.0.0

All five modes are there, and every change to the skill is now tested in the open. A deck comes out the same as with
0.4.0.

New:

- **Tests on GitHub:** every pull request, and every change to the main version, runs the tests on Linux with Python
  3.10, 3.13 and 3.14, all but one, which needs the Arial of a Mac.
- **Steps for adding a component or a theme** in `CONTRIBUTING.md`, and forms for bugs, ideas and pull requests.
- **A check for a new theme's colours** that you can run by itself, `tools/theme_check.py`.

Not tested yet:

- strategy, quick, restyle and deep modes in a fresh session: so far they were used only in the session that built them;
- agents other than Claude Code, which was tried in case mode only, with the versions just before 0.1.0;
- an agent on Linux, and Windows altogether;
- Python versions other than 3.10, 3.13 and 3.14;
- Keynote, and the source workbook in Excel;
- Chinese, Japanese or Korean text in PowerPoint.

## 0.4.0

New:

- **Deep mode, first version:** a deck for a hard question that is still open. The question is taken apart into claims,
  each claim is tested on at least one slide, and the answer is built from what held. You approve the question and the
  issue tree before the work starts. It has no maps, organization charts or tornado charts.
- **An issue tree component**, drawn from the claims in the spec: first with how each one is tested, then with its
  verdict and what was found.
- **Checks for the tree:** a deck fails while a claim has no slide that tests it, a tested claim has no verdict, or no
  slide shows the verdicts. No check can tell whether a verdict is right.
- **An example of a deep deck:** whether Nintendo should hold the raised price of the Switch 2 or cut it.

Changed:

- The two checks on how options are compared, U-C3 and U-C4, now run in deep mode too.

Not tested yet:

- deep mode in a fresh session: the example was made in the session that built the mode;
- everything listed as not tested under 0.3.0, 0.2.0 and 0.1.0.

## 0.3.0

New:

- **Restyle mode:** an existing `.pptx` rebuilt in this style. Its text, tables, charts, SmartArt and pictures are read
  into a new spec, and a map says where each old slide went.
- **A check that no number is lost:** a restyled deck fails while an old slide is missing from the map, or a number of
  the old text, tables or charts is missing from the new deck, unless the spec gives a reason. The build lists each
  number left out, with its reason. The check does not read pictures or compare wording; the guide lists its limits.
- **A picture component**, for a photo, a map or a screenshot from the old deck.
- **An example before and after:** a plain deck about the Switch 2, and the same deck restyled.

Changed:

- The reader of `.pptx` files, in every mode, now saves pictures, reads SmartArt and names hidden slides. A table's
  cells stand apart, a chart reads as its audience saw it, with percent, dates, axis titles and labels typed by hand,
  and footnote marks and decimal commas no longer change a number.
- The drawing step shows hidden slides too, where it stopped before.
- Every mode now fails when a picture on a slide is missing.
- A line comparison between two dates no longer counts as a mostly empty panel.

Fixed:

- One slide of the Nintendo Switch example said that new games "take years", which its sources do not show.

Not tested yet:

- restyle mode in a fresh session: the example was made in the session that built the mode;
- Python versions other than 3.10, 3.13 and 3.14;
- everything listed as not tested under 0.2.0 and 0.1.0.

## 0.2.0

New:

- **Strategy mode:** a deck from a brief, a report, notes or data, starting from one of ten storylines.
- **Quick mode:** one to five slides, with no cover, agenda or thank-you slide.
- **An example of a strategy deck:** what the Switch 2 should do for the people who still play on a Switch.

Changed:

- Checks that ran only for case decks, such as your approval of web sources, now run in every mode where they apply.
- A deck can leave out its section dividers.

Not tested yet:

- strategy and quick modes in a fresh session: the example and one quick slide were made in the session that built the
  modes;
- everything listed as not tested under 0.1.0.

## 0.1.0

The first public version.

What it has:

- **Case mode:** a deck from a business case with discussion questions, with a stop for your approval of the scope, the
  storyline and the delivery.
- **The `jc` look:** one theme, with text and most charts you can edit in PowerPoint.
- **Checks:** rules on the spec before drawing, and an audit of the finished slides. A deck that fails stays a draft.
- **Source workbook:** every recorded number on the content and backup slides, with its source, the quoted passage or
  the formula, and a confidence grade.
- **Examples:** Harbour Line, a made-up case, and a sample analysis of the Nintendo Switch from public sources.

What it does not have yet: strategy, quick, restyle and deep modes, and more themes.

Not tested yet:

- agents other than Claude Code, which was tried only with the versions just before this one;
- any computer other than a Mac;
- Keynote, and the source workbook in Excel;
- Chinese, Japanese or Korean text in PowerPoint.
