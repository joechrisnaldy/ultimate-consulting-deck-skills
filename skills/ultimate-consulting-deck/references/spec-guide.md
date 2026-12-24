# Spec guide

The spec is a folder of JSON files. The scripts read nothing else, so what is not in the spec is not in the deck.

```
harbour/
  deck.json        meta, inputs, storyline, sections, registers, qa
  data.json        data_points and sources
  slides/01.json   one file per content or backup slide, in deck order
  inputs/in-1.txt  the extracted text, written by extract.py
  media/           pictures, written by extract.py; a slide shows one with the `picture` component
```

The cover, executive summary, agenda, dividers and end slide are made from `deck.json`; they have no file of their
own, and a quick deck has none of them. A field that is not listed here is refused by the check.

## deck.json

`spec_version` is `"1.0"`. `new_spec.py` writes it and the check requires it, so leave it as it is.

**meta**

| Field | Use |
|---|---|
| `mode` | `case`, `strategy`, `deep`, `quick` or `restyle` |
| `title` | The cover title. The end slide does not repeat it: its title is always "Thank you" |
| `kicker` | The short line above the title on both the cover and the end slide, such as the kind of discussion |
| `footer` | Small text at the bottom of each slide |
| `theme` | `jc` |
| `dividers` | `false` leaves out the slide that opens each section; the agenda and the small section name on each slide stay. The strategy scaffold sets it; left out, there are dividers. A quick deck never has them |
| `outside_case_approvals` | Case mode: one `{"source_id", "note"}` per web source the user agreed to |
| `research_approvals` | The same, in every other mode |
| `names` | Names that hold a number, such as `["Switch 2", "PS5"]`, which any text may then use. Names only: the check refuses a quantity such as "2 ports". A real name that reads as one, such as 3M or Industry 4.0, needs a reason: `{"text": "3M", "why": "Company name"}` |
| `max_slides`, `language`, `outside_case_allowed` | A record of what was agreed. No script enforces them, so you must. |

**inputs**: one `{"id", "file", "kind", "text_path"}` per file, as in `inventory.json`. `text_path` is read from the
spec folder; leave it out for a file that gave no text.

**storyline** (a quick deck needs none, and may not have `exec_rows`)

- `type`: strategy mode only, and required there: one of the ten storylines in `strategy.md`.
- `answer`: the whole deck's answer in one sentence. The executive summary slide is titled "Executive summary: " plus
  this text, and the whole must fit two lines, so keep it short.
- `questions`: case mode only: `{"id", "text", "kind", "section"}`. `text` is the question as the case words it, though a quantity in
  it still has to be a token. `kind` is `decision`, `risk` or `analysis`; the scaffold sets `analysis`, so change it
  where it applies.
- `exec_rows`: `{"label", "text", "section"}`, one per section, then a last row labelled `Bottom line` with no
  `section`.
- `governing_thought` (one text) and `next_steps` (a list of texts): notes for you. They are checked for typed numbers
  but no slide draws them.

**sections**: `{"id", "title", "question"}`. In case mode each question has its own section, and the two name each
other; in strategy mode there is no `question`. The title goes on the agenda and the divider. A quick deck has no
sections.

**registers** hold what several slides share, so it is written once:

- `options`: `{"id", "name", "winner"}`, with `winner` true on exactly one. Leave the list empty when the deck compares
  none.
- `risks`: `{"id", "name", "inherent", "residual", "evidence", "note", "further_actions"}`. The ratings are `Low`,
  `Medium`, `Medium-High` or `High`. Only `note` may be left out; `further_actions` may be an empty list.
- `levers`: `{"id", "name", "addresses", "items"}`, each item `{"name", "desc", "addresses"}`. `addresses` lists risk
  ids. The number chips on the slide come from each item's `addresses`, so put every risk a lever covers on an item.
- `branches`: the issue tree of a deep deck: `{"id", "claim", "leaves"}`, each leaf `{"id", "claim", "test", "verdict",
  "finding"}`, or `{"id", "claim", "cut"}` for a branch that is not pursued, with the reason in `cut`. `verdict` is
  `open`, `holds`, `partly` or `fails`; leave it out until the claim is tested. `deep.md` says how to fill it.

**restyle**: restyle mode only, and required there: the map from the old deck to this one. `restyle.md` shows it. A
deck of another mode may keep the block, but no rule checks it there.

**qa**: `checkpoints` (see `defaults.md`) and `judged` (see `checks.md`).

## data.json

A data point needs `id`, `label`, `value`, `unit` and `source_id`:

```json
{
  "id": "lease_cost",
  "label": "Lease cost of two diesel ferries",
  "value": 3.2,
  "unit": "$M",
  "decimals": 1,
  "period": "per year",
  "source_id": "src-case",
  "excerpt": "for $3.2 million per year",
  "locator": "page 2, section 3"
}
```

- `id`: lowercase letters, digits and underscores, starting with a letter.
- `value` and `unit`: as the slide shows them, though a calculated value is stored unrounded (below). `35` with `%`
  shows 35%. `3.2` with `$M` shows $3.2M; €, £ and ¥ work the same way, alone or with K, M or B. `2.4` with `x` shows
  2.4x, and `26.7` with `M` shows 26.7M, as `K` and `B` do. Any other unit follows a space, as in 28 years, so the
  text does not repeat it. For a bare count, as in 31 of 184 posts, set the unit to an empty text (`""`). A loss or a
  fall is a negative value, unless the label names it as one.
- `decimals`: 0 to 3. Left out, a whole number prints as it is and any other value to one decimal, so set it to 2 for
  4.25%. From 10,000 up, thousands get commas.
- `excerpt`: the words of the source, copied exactly, with the figure in them and every condition on it, such as "up
  to", "until", "only for" or "but not for longer". A quote may run across line ends. The script looks for it in the
  extracted text when the source has an `input_id`. Write a long dash of the source as a plain hyphen: no long dash may
  stand in the spec, and the script matches the two.
- `excerpt_from: "image"`: for a number read off a picture, with the exhibit named in `locator`.
- `flag: "large_percent"`: for a percentage above 1000 or below -100 that really is right.

**A number you work out** names a source of kind `derived` and gives `calc` and `derived_from`:

```json
{
  "id": "op_margin",
  "label": "Operating margin",
  "value": 9.0722,
  "unit": "%",
  "decimals": 1,
  "source_id": "src-calc",
  "calc": "(rev_25 - cost_25) / rev_25 * 100",
  "derived_from": ["rev_25", "cost_25"]
}
```

`calc` takes data point ids, numbers, brackets and `+ - * /`. Put spaces around a minus. It has no powers, so work out
a yearly growth rate (CAGR) by hand, leave `calc` out, and tell the user that no script checked it. The result must
match `value` to within 1%. Store the value unrounded, as here, and let `decimals` round it on the slide. A number that
follows from another point, such as a factor built on a discount rate, is a point of its own with a `calc` from that
point; never type it into a `calc`, or the workbook will not follow a change. A rate or share you assume is an estimate
of its own, and never typed into a `calc` either. Put the numbers of one sum into the same currency and scale first, as
points of their own. `derived_from` lists every id a `calc` names. A `calc` built on another calculated point uses that
point's unrounded result, and no point may be built on itself. The slide gets a "Team calculation" footnote by itself.
The footnote prints the point's `label`, so the label must make sense to a reader who sees only the footnote; type no
number in it, though a year is fine.

**A figure from a table in thousands or millions** is stored as the table prints it, and the figure you show is worked
out from it. Never write a converted figure into an excerpt:

```json
{"id": "lite_raw", "label": "Lite units in the sales table", "value": 2672, "unit": "ten thousand units",
 "source_id": "src-sales", "excerpt": "Total 43 29 2,672", "locator": "page 15, Lite row"},
{"id": "lite", "label": "Lite units sold", "value": 26.72, "unit": "M", "decimals": 1,
 "source_id": "src-calc", "calc": "lite_raw / 100", "derived_from": ["lite_raw"]}
```

**An estimate** has `estimate: true`, a `calc`, a list of `assumptions`, and a `basis` that says how it was built. It
also lists in `derived_from` every data point its `calc` names, and needs no `derived_from` when it rests on
assumptions alone. Its `source_id` names a source of kind `derived`. The slide gets an "Estimate" footnote by itself,
which prints the `label` and then the `basis`, so keep both short and type no number in either: write a data point's
number as its `{token}`. No slide prints the `assumptions`, so put the one that matters most in the `basis`. A year is
fine. A slide that shows a number built on an estimate gets that footnote too.

When a total covers several future years, say in the `footnotes` of each slide that shows it which yearly figures are
held constant, above all where the source limits one, such as a price fixed for part of the period. The executive
summary has no `footnotes` field, so state the basis in the row, in a few words, such as "undiscounted, at constant
prices". Say in the delivery note, too, which yearly figures are held constant.

**A source** needs `id`, `kind` and `name`. `kind` is `case`, `user_provided`, `web` or `derived`. Add `input_id` when
the source is one of `inputs`, a saved web page included, and `accessed`, the day you opened it, as `2026-03-31`. A web
source has its `url` and a `tier`: T1 for the body that made the number (a statistics office, a filing, a company about
itself), T2 for a known research firm or industry body, T3 for someone reporting another's number, T4 for anything
weaker, which should not carry a number at all. The `name` is printed on slides, and on the executive summary for every
source its figures rest on, so leave case numbers and other figures out of it; a year is fine. A name that needs a
number, such as "Exhibit 3", goes in `meta.names` too.

The workbook grades every number. B: it is quoted from the case, the user's material or one good web source; the script
found the quote again if the source has an `input_id` with text, and otherwise nothing looked it up, nor a number read
off a picture. C: the quote was not found again, or the web source is T3, T4 or has no tier; the slide gets a "Lower
confidence" footnote. E: an estimate, or built on one. A calculated number is as weak as its weakest input. Grade A
stands for a number confirmed again on the page and by a second source, which this version cannot record.

## Numbers in text

Write `{lease_cost}` in any prose and the build prints $3.2M. A quantity typed by hand is a failure. These may be
typed:

- years from 1900 to 2100, quarters and halves (Q1 to Q4, H1, H2) and fiscal years (FY26). Write a date as month and
  year. When the day matters, make it a data point (value 14, unit `March 2026`) or declare it in `literals`;
- a one or two digit number after Phase, Option, Wave, Step or Stage;
- a number inside the name of a section, option, risk or lever, or in `meta.names`, when the text repeats that whole
  name. Such a name never types a quantity, such as "Close 2 ports": write it as a `{token}`, which a name may hold.
  Write these names in sentence case, since the script sees such a number by the small letter after it, and list a real
  name that holds one, such as "Tier 1" in "Tier 1 suppliers", in `meta.names`;
- a number the slide declares in `literals`, as `{"text", "why"}`. At most two per slide, for things that are not data.

The `{token}` prints its unit, so no scale word follows it: "{lease_cost}", never "{lease_cost} million". Write small
counts as words, as in "three levers".

## A slide

```json
{
  "id": "s1-facts",
  "role": "content",
  "section": "s1",
  "status": "filled",
  "title": "Refitting costs {refit_cost} but extends ferry life by only {refit_life}",
  "highlight": "{refit_cost}",
  "layout": "split_60",
  "body": {
    "slots": {
      "left": {
        "kind": "table",
        "columns": ["Option", "Upfront cost"],
        "rows": [
          [{"kind": "bold", "text": "Refit both ferries"}, {"kind": "txt", "point": {"data_ref": "refit_cost"}}],
          [{"kind": "bold", "text": "Buy two electric ferries"}, {"kind": "txt", "point": {"data_ref": "elec_cost"}}]
        ]
      },
      "right": {
        "kind": "icon_rows",
        "items": [
          {"icon": "clock", "label": "A refit buys {refit_life}", "text": "The engines stay as they are"},
          {"icon": "gavel", "label": "The rules tighten in 2030", "text": "A refit alone does not meet them"}
        ]
      }
    }
  },
  "source": "Source: Harbour Line case; team analysis",
  "footnotes": ["Costs are before any financing."]
}
```

| Field | Use |
|---|---|
| `role` | Required: `content`, or `backup` for a slide after the end slide |
| `section` | The section it belongs to; left out in a quick deck |
| `status` | Required: `ghost` while planned, `filled` when done. A `filled` slide needs a `body`. |
| `title` | The finding, in 8 to 20 words, no period |
| `highlight` | The words or number the slide is about, for the check only: it must appear in the title or the body, capitals aside, and it colours nothing. Colour comes from the component, such as the `highlight` inside a chart's own body or the winning option. |
| `layout`, `body` | See below |
| `source` | The line at the bottom, starting "Source: ", with the name of the document. Every document named here is a source in `data.json`, even when it backs words and not a number. A page or exhibit number typed here counts as a typed number, so keep it in `locator`, or declare it in `literals`. |
| `footnotes` | Small lines above the source line, for the caveats a reader needs. The area holds two lines, about 430 characters, and the automatic notes share it. When space runs out, a short sentence about the workbook takes the place of the calculations that have a `calc`, or of the estimates a number only builds on, or of both; your own footnotes and the estimates the slide shows itself stay. |
| `notes` | Notes for you. This version does not write them into the deck. |
| `tests` | Deep mode only: the ids of the claims in `registers.branches` that the slide tests |
| `count_word` | The number a title states, as a whole number, 2 to 10: 3 for "three levers"; compared with the body |
| `clauses` | 2 when the title makes two points, which then need two parts on the slide |
| `allow_fit` | `{"reason"}`, to accept text that overruns its box. It accepts every overrun on the slide, later ones too, so read each `WARN FIT` line for that slide after every build. |

## Layouts

One component on its own uses `layout` `full`, or none. Several go in `slots`:

| Layout | Slots |
|---|---|
| `split_50`, `split_55`, `split_60` | `left`, `right`; the number is the left share of the width |
| `split_band` | `left`, `right`, and `band` across the bottom |
| `panels_2`, `panels_3`, `panels_4` | `p1` to `p4`, equally wide |

`options_matrix`, `four_columns`, `plan_grid` and `risk_shift` need the full width, so give them `full`. In a chart,
`highlight` names the one category, line or step to colour. In `options_matrix`, `options` and `win` hold option ids;
in `risk_shift`, `risks` holds risk ids, but `highlight` is the risk's name.

A body that breaks one of these rules cannot be drawn:

- `options_matrix`: `cells` has one row per criterion, each with one cell per option, and `overall` has one text per
  option.
- `four_columns`: every column has an `implication`, or none has, and a `highlight` names one column's head and needs
  the implications.
- `plan_grid`: each track has one bullet list per phase, and no two milestones name the same phase.
- `risk_shift`: `notes`, when given, has one note per risk, and `highlight` needs a note for its risk.
- `chevrons`: `highlight` is the `label` of one of the steps.
- `table`: a cell holds a `text` or a `point`, not both, and a `num` or `pill` cell holds no `point`.
- `column_bar`, `slope` and `waterfall`: all points of a chart, the benchmark included, are in one currency and one
  scale, such as `$M`, and in the first two they count the same thing. Put them into one unit first, with a `calc`.

The build checks a few more, such as one entry per column or category and labels that differ; `FAIL BODY` names the
slide and the rule.

## Missing numbers

Where a component takes a point, a placeholder may stand in for it:

```json
{"placeholder": true, "label": "Refit cost per ferry, from the yard"}
```

The slide is then tagged "ILLUSTRATIVE: DATA NEEDED", and the delivery note lists the label. Say in the label what is
needed and who may have it. It is written in brackets where the number would go, so a few words are enough; as the
`cagr` of a `column_bar` it has one line in the bubble, so there two or three words are the most.
