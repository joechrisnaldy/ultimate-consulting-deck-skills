# Restyle mode

For an existing `.pptx` that must look and read like a deck of this skill. The thinking is done: the old deck decides
what is said, and you decide how it is shown. You do not argue its case again, add to it or look anything up. If the
user wants a different answer, or a new story, that is strategy mode with the old deck as its material.

Ask for the `.pptx` when the user brings a PDF of the deck. Without one, use strategy mode and say what is lost: nothing
then compares the new deck with the old.

```
python -I <skill>/scripts/new_spec.py --mode restyle --slug <slug> --from <old>.pptx
```

This one command also reads the old deck, so do not run `extract.py` first. For a very large deck, give it more time
with `--timeout 600`. The new folder then holds:

| File | Holds |
|---|---|
| `inputs/in-1.txt` | The text of the old deck, by slide and shape, with its charts, tables, SmartArt and speaker notes |
| `media/` | The pictures of the old slides, cropped and turned as shown, except those that a `WARN` line names as not read |
| `old-deck.json` | For each old slide its title, its pictures and its numbers, each number ready to become a data point |
| `slides/` | One ghost slide for each old slide, named after it: `old-03` stands for old slide 3. A first slide taken for a cover and a last one taken for a goodbye get none |
| `deck.json` | The spec, with the map from the old slides to the new ones under `restyle` |

Each `WARN` line on stderr names an old slide with something you must look at, or one that got no ghost slide. If such a
slide says more than hello or goodbye, add a slide for it and name that slide in the map. If LibreOffice is there, draw
the old deck with `qa_render.py <old>.pptx --out old-pages` and open its pages, hidden slides included. The text alone
does not show what an arrow, a color or a position said.

If the user gives a second file, such as a sheet with a chart's figures, read both in one command with the old deck
first. Each run numbers its files from `in-1` and replaces what an earlier run left:

```
python -I <skill>/scripts/extract.py <old>.pptx figures.csv --work <slug>
```

How `in-1.txt` writes what is no plain text: a table's cells stand between bars, `North | 48.5 | 44.1`; a chart gives
one line for each series, `Revenue: 2024 = 44.1; 2025 = 48.5`; a pie that shows shares gives those, and the values
behind them on a line of its own. A raised footnote mark moves to the end of its line, as `(note 1)`. In a deck with
decimal commas, `12,5` becomes `12.5` and `1.850` becomes `1,850`, and a `WARN` line says so.

## Read the old deck first

1. Read all of `inputs/in-1.txt`, and look at every file in `media/`.
2. Write down its answer, what supports it, and every condition: "only if", "up to", "in the base case". These are
   easy to lose in a shorter title, and they are what the old deck's author will look for first.
3. Compare each headline with the exhibit under it, and each total with its parts. List what does not agree.
4. Note who wrote it for whom. The old cover and the notes often say.

## Checkpoint 1: what to settle

Take the audience and the decision from the old deck and say what you assume. Then ask only what applies:

- **Hidden slides:** in or out? Recommend out, with the reason in the map.
- **Order:** keep the old order, or group slides that belong together? Recommend keeping it.
- **Pictures of charts:** keep each as a picture, or does the user have the figures behind it?

## Numbers

Copy each entry you need from `old-deck.json` into `data_points` and write its `label`. The value, unit, quote and place
are filled in; do not type them again, but look at the sign and the unit of each beside the old slide. Then:

- Keep the precision of the old deck. A chart holds more decimals than its labels showed, so keep the value and set
  `decimals` to print it as the label did. A number that was typed on the old slide may lose at most 1% to rounding.
- Give a chart's or a table's number its real unit. The old slide may say "in $ million" only in the title or on an
  axis, and the entry then has no unit.
- A figure alone in brackets, such as `(512)` in a cell, is read as a loss: -512. If the old slide means a plain note,
  change the sign. A number shown with the other sign gets a warning, unless a word beside it says which way it went.
- Quote a total or a growth rate from the old deck like any other number. Do not replace it with your own sum.
- A number inside a name, such as "Pier 9" or "Switch 2", is no data: put the name in `meta.names`.
- Keep the source that the old slide names in the new slide's `source` line, before "Original deck". You did not open
  that source, so the old deck is what you quote.

## The map

`restyle` in `deck.json` has one entry for each old slide:

```json
"restyle": {"input_id": "in-1", "old_slides": 9, "slides": [
  {"from": 1, "to": [], "why": "the old cover; the new deck draws its own"},
  {"from": 2, "to": ["old-02", "costs"], "dropped": [{"text": "12%", "why": "the user asked to leave it out"}]}
]}
```

- `to` lists the new slides that carry the old one. Split a crowded slide in two and list both. When you rename or
  delete a new slide, change `to` as well.
- An old agenda, divider, executive summary or closing slide leads to no slide, since the build draws these. Say so in
  `why`, and carry what an old executive summary says into the new executive summary rows.
- `dropped` names each number that the new slides do not show, written as on the old slide, with a reason the user can
  judge. "No room" is no reason: split the slide, or move the detail to a `backup` slide.

`check.py` holds you to it. U-S3 fails when an old slide is missing from the map. U-S4 fails when an old number is on
none of the slides that `to` names, nor on the executive summary, nor in `dropped`; it reads an old slide once all of
its new slides are filled. Neither rule reads words, so a lost condition or claim is yours to find. Nor can U-S4 see:

- a number inside a picture, or one spelled out, such as "three ports";
- a year or a number like one, 1900 to 2100, in running text: in a chart or a table it is read as data;
- the names of a chart's categories, such as the age group 18-24, and a count of the rows or boxes: 1, 2, 3;
- which of two equal numbers is missing: a value that stands twice on an old slide is asked for once;
- a unit other than a scale, a currency or percent: 35 days shown as 35 years counts as shown.

## From old slide to new

- **The title.** Many old titles are topics, such as "Cost overview". Write what that slide shows, and claim no more
  than it does. When the old title is already a message, keep its meaning, its condition and its degree of doubt.
- **The exhibit.** Choose by what the old slide proves:

| On the old slide | In the new deck |
|---|---|
| Bars or columns of one series, or a pie | `column_bar`, in the old order unless the point is the ranking |
| A line over many periods | `column_bar` with the periods as columns, up to about 16 on a full slide. For more, split it over two slides, or show the key periods and put the full series in a `table` on a backup slide |
| A series with a value below zero | `table`, or `waterfall` when the steps add up; `column_bar` rises from zero |
| Two moments compared, or before and after | `slope` or `what_changed` |
| A bridge from one total to another | `waterfall` |
| Several series, a stacked chart, a scatter or a radar | `table`, or two charts side by side |
| A table | `table`, with every row and column that supports a claim |
| Bullets that are reasons or features | `icon_rows` or `four_columns` |
| Bullets with one figure each | `stat_rows` |
| SmartArt or boxes in a sequence | `chevrons`, or `plan_grid` when it has dates |
| Options judged on criteria | `options_matrix`, with the old scores and the old winner |
| Risks with ratings | `table` with a pill cell for each rating. Use the risks register only when the old deck gives the action for each risk and its rating after it |
| A map, a photo, a screenshot or a picture of a chart | `picture` |

- **A picture** needs `alt`, which says what it shows for someone who cannot see it. Read the numbers off a picture of a
  chart only when you can read them surely; mark each `excerpt_from: "image"` and build the chart from them. Otherwise
  keep the picture. Its numbers are then checked by no one, so the delivery note must say so.
- **The order of things.** Whatever the old deck ranks first stays first, in lists, options, risks and the executive
  summary.
- **Speaker notes** are read, but this version writes none into the new deck. When a note holds a condition on the
  answer, such as an order that is already placed, put it on the slide or in a footnote. Tell the user about the rest.

Rename the sections and move slides between them so that each covers one topic; the scaffold only counted slides. Set
`meta.dividers` to `true` when the old deck had dividers or the new one passes 15 content slides.

## When the old deck is wrong

A total that does not add up, or a headline its own chart contradicts, is not yours to correct in silence, and not yours
to copy in silence either. First make sure that both really measure the same thing over the same period. Then show the
user both, with the old slide numbers, at checkpoint 2, with your suggestion first. Until they answer, keep the old
figure and state the conflict in a footnote. If you cannot ask, that footnote stays, and the delivery note says so.

## Before checkpoint 3

Go through the old text one slide at a time, with the new slides it leads to beside it. Check for each claim, condition
and ranking that it is still there and still means the same. Restore what is missing, or tell the user what you left
out and why. A shorter deck that says less is not a better one unless the user asked for that.

## What to tell the user

Beside the usual points of the delivery note:

- `dropped` in the build's last line: each number left out, its old slide and the reason;
- `pictures`: each picture carried over as it was, and that nobody checked the numbers in it;
- each old slide that leads to no new one, and why;
- what the old deck got wrong, and what you did about it;
- what no script carries over: speaker notes, animations, comments, links, video and sound, and whatever sits
  on the old template's master, such as a logo or a background picture.
