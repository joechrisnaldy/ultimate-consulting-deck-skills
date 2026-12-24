# Components

Written by `tools/docs_components.py`; do not edit by hand.

A slide's `body` is one of the kinds below, or `{"slots": {...}}` holding several of them. A field marked "required"
must be there, and a field that is not listed is refused. `scripts/spec_help.py --kind KIND` prints the same schema as
JSON.

- **Point**: `{"data_ref": "<data point id>"}`, or `{"placeholder": true, "label": "<text>"}` while the number is
  missing.
- **Icon name**: `alert`, `badge`, `ban`, `bot`, `building`, `calendar`, `chart`, `check`, `clock`, `cog`, `coins`, `compass`, `cpu`, `dollar`, `down`, `factory`, `filecheck`, `filetext`, `flag`, `gavel`, `globe`, `handshake`, `heart`, `key`, `landmark`, `leaf`, `lock`, `mappin`, `megaphone`, `microscope`, `package`, `percent`, `pill`, `quote`, `receipt`, `rocket`, `route`, `scale`, `search`, `shield`, `split`, `stetho`, `target`, `truck`, `up`, `users`, `wallet`, `x`.
- The ids in the examples, such as `{lease_cost}` and `opt-a`, belong to one sample deck. Use your own.

## `band`

Band: the slide's key message as one wide strip in the highlight role, with an optional icon at its left.

- `kind` (required): `"band"`
- `text` (required): text
- `icon`: an icon name

```json
{
  "kind": "band",
  "text": "Lease now at {lease_cost} a year and decide on a purchase before the emission limits apply",
  "icon": "calendar"
}
```

## `chevrons`

Chevrons: a row of process steps across the top of the box, each step's text in a column under it.

- `kind` (required): `"chevrons"`
- `items` (required): a list, 2 to 6; each entry is an object
  - `label` (required): text, not empty
  - `text`: text
- `highlight`: text, not empty

```json
{
  "kind": "chevrons",
  "items": [
    {"label": "Lease", "text": "Sign a lease that ends in 2029 at {lease_cost} a year"},
    {"label": "Review", "text": "Track the emission rules and lease rates each year"},
    {"label": "Decide", "text": "Choose a purchase before the 2030 limits apply"}
  ],
  "highlight": "Lease"
}
```

## `column_bar`

Column bar: one column per category with its value above it, an optional CAGR arrow and an optional benchmark line. A column that ends just under the benchmark line carries its value label inside its top.

- `kind` (required): `"column_bar"`
- `name`: text
- `unit` (required): text, not empty
- `categories` (required): a list, 1 or more; each entry is text, not empty
- `points` (required): a list, 1 or more; each entry is a point
- `highlight` (required): text, not empty
- `cagr`: an object
  - `from` (required): text, not empty
  - `to` (required): text, not empty
  - `point` (required): a point
- `benchmark`: an object
  - `label` (required): text
  - `point` (required): a point

```json
{
  "kind": "column_bar",
  "name": "Cash needed in the first year",
  "unit": "$M",
  "categories": ["Refit", "Electric", "Lease"],
  "points": [{"data_ref": "refit_cost"}, {"data_ref": "elec_cost"}, {"data_ref": "lease_cost"}],
  "highlight": "Lease",
  "benchmark": {"label": "Revenue in 2025", "point": {"data_ref": "rev_25"}}
}
```

## `four_columns`

Four columns: three or four issues side by side, each a round icon, a heading, bullets and a closing implication.

- `kind` (required): `"four_columns"`
- `columns` (required): a list, 3 to 4; each entry is an object
  - `head` (required): text, not empty
  - `icon` (required): an icon name
  - `bullets` (required): a list, 1 or more; each entry is text
  - `implication`: text
- `highlight`: text, not empty

```json
{
  "kind": "four_columns",
  "columns": [
    {
      "head": "Cost",
      "icon": "coins",
      "bullets": ["Leasing costs {lease_cost} a year", "A refit costs {refit_cost} up front"],
      "implication": "A lease keeps cash free for a later purchase"
    },
    {
      "head": "Rules",
      "icon": "gavel",
      "bullets": ["Emission limits tighten in 2030", "Diesel ferries may not meet them"],
      "implication": "Keep any diesel commitment short"
    },
    {
      "head": "Fleet",
      "icon": "cog",
      "bullets": ["The two oldest ferries are {age_old} old", "Insurers raised their premium by {ins_up}"],
      "implication": "Replace the two oldest ferries soon"
    }
  ],
  "highlight": "Cost"
}
```

## `icon_rows`

Icon rows: one row per item, a round icon at the left with a bold label and a line of text beside it.

- `kind` (required): `"icon_rows"`
- `items` (required): a list, 1 or more; each entry is an object
  - `icon` (required): an icon name
  - `label` (required): text
  - `text`: text

```json
{
  "kind": "icon_rows",
  "items": [
    {
      "icon": "calendar",
      "label": "The lease ends in 2029",
      "text": "Before the emission limits apply in 2030"
    },
    {
      "icon": "coins",
      "label": "It costs {lease_cost} a year",
      "text": "Far less cash up front than a refit at {refit_cost}"
    },
    {"icon": "route", "label": "The routes keep running", "text": "A standby ferry covers a late delivery"}
  ]
}
```

## `issue_tree`

Issue tree of a deep deck: the question, the branches it was taken apart into, and the claims of each branch, all but the question from registers.branches.

- `kind` (required): `"issue_tree"`
- `question` (required): text, not empty
- `show` (required): one of `"tests"`, `"verdicts"`

```json
{"kind": "issue_tree", "question": "Which ferries should Harbour Line run next?", "show": "verdicts"}
```

## `mitigation_levers`

Mitigation levers: one column per lever in the levers register, each under a header naming the lever and counting its measures, with the measures stacked below, each tagged with chips for the risks it addresses.

- `kind` (required): `"mitigation_levers"`
- `icons`: a list, 2 to 4; each entry is an icon name

```json
{"kind": "mitigation_levers", "icons": ["calendar", "lock", "shield"]}
```

## `options_matrix`

Options matrix: each option scored Good, Fair or Poor on each criterion, with the preferred option framed. Each cell prints its rating word and a colon before its text, so do not open the text with Yes, No or None, or with a second colon.

- `kind` (required): `"options_matrix"`
- `options` (required): a list, 2 to 5; each entry is text, not empty
- `criteria` (required): a list, 1 or more; each entry is text
- `cells` (required): a list, 1 or more; each entry is a list; each entry is an object
  - `rating` (required): one of `"Good"`, `"Fair"`, `"Poor"`
  - `text`: text
- `overall` (required): a list; each entry is text
- `win` (required): text, not empty

```json
{
  "kind": "options_matrix",
  "options": ["opt-a", "opt-b", "opt-c"],
  "criteria": ["Upfront cost", "Meets the emission limits", "Room to change course"],
  "cells": [
    [
      {"rating": "Fair", "text": "{refit_cost} up front"},
      {"rating": "Poor", "text": "{elec_cost} up front"},
      {"rating": "Good", "text": "{lease_cost} a year, no purchase"}
    ],
    [
      {"rating": "Poor", "text": "Misses the proposed limits"},
      {"rating": "Good", "text": "Electric from day one"},
      {"rating": "Fair", "text": "Term ends before they apply"}
    ],
    [
      {"rating": "Poor", "text": "Old ferries kept for a decade"},
      {"rating": "Poor", "text": "Capital tied up for decades"},
      {"rating": "Good", "text": "Free to switch when the lease ends"}
    ]
  ],
  "overall": ["Weak", "Fair", "Best"],
  "win": "opt-c"
}
```

## `picture`

Picture: an exhibit that cannot be redrawn, such as a photo, a map or a diagram, shown whole in the middle of its box, with an optional caption under it.

- `kind` (required): `"picture"`
- `path` (required): text, not empty
- `alt` (required): text, not empty
- `caption`: text

```json
{
  "kind": "picture",
  "path": "media/in-1-s04-1.png",
  "alt": "Map of the four ferry routes from the harbour to the islands",
  "caption": "Route map from the harbour's own deck"
}
```

## `plan_grid`

Plan grid: a phased plan, a chevron per phase over one labelled row per track with bullets under each phase. A milestone is drawn at the end of the phase it names, so name the phase that finishes when it happens; for something that opens a phase, name the phase before it. A phase takes one milestone at most.

- `kind` (required): `"plan_grid"`
- `phases` (required): a list, 2 to 5; each entry is text, not empty
- `tracks` (required): a list, 1 or more; each entry is an object
  - `label` (required): text
  - `bullets` (required): a list; each entry is a list; each entry is text
- `milestones`: a list; each entry is an object
  - `phase` (required): text, not empty
  - `label` (required): text

```json
{
  "kind": "plan_grid",
  "phases": ["Prepare", "Lease", "Decide"],
  "tracks": [
    {
      "label": "Fleet",
      "bullets": [
        ["Ask two lessors for quotes"],
        ["Take delivery of two ferries", "Keep one older ferry on standby"],
        ["Choose a purchase before 2030"]
      ]
    },
    {
      "label": "Finance",
      "bullets": [["Agree a fixed lease rate"], ["Pay {lease_cost} a year"], ["Set aside cash for a purchase"]]
    }
  ],
  "milestones": [{"phase": "Prepare", "label": "Lease signed"}, {"phase": "Decide", "label": "Board decision"}]
}
```

## `residual_table`

Residual table: every risk in the risks register, one row each: its name, the further actions planned for it, its rating after action on a pill, and a note.

- `kind` (required): `"residual_table"`

```json
{"kind": "residual_table"}
```

## `risk_shift`

Risk shift: each risk on a strip of level bands, marked where it sits before controls and where it lands after.

- `kind` (required): `"risk_shift"`
- `risks` (required): a list, 1 or more; each entry is text, not empty
- `notes`: a list; each entry is text
- `highlight`: text, not empty

```json
{
  "kind": "risk_shift",
  "risks": ["r1", "r2", "r5"],
  "notes": [
    "The lease ends before the limits apply",
    "A fixed rate holds for the term",
    "A standby ferry covers the routes"
  ],
  "highlight": "Emission limits tighten in 2030"
}
```

## `risk_table`

Risk table: every risk in the risks register, one row each: a number chip, the risk's name, its evidence and its inherent rating on a pill.

- `kind` (required): `"risk_table"`

```json
{"kind": "risk_table"}
```

## `slope`

Slope: one line per item between two periods, its value written at each end and its label after the end value.

- `kind` (required): `"slope"`
- `name`: text
- `unit` (required): text, not empty
- `periods` (required): a list, exactly 2; each entry is text
- `lines` (required): a list, 1 or more; each entry is an object
  - `label` (required): text, not empty
  - `from` (required): a point
  - `to` (required): a point
- `highlight`: text, not empty

```json
{
  "kind": "slope",
  "name": "Revenue against operating cost",
  "unit": "$M, 2025",
  "periods": ["Revenue", "Cost"],
  "lines": [{"label": "Harbour Line", "from": {"data_ref": "rev_25"}, "to": {"data_ref": "cost_25"}}],
  "highlight": "Harbour Line"
}
```

## `stack_items`

Stack items: items down the box, each a bold name over its description, with an optional small tag line.

- `kind` (required): `"stack_items"`
- `items` (required): a list, 1 or more; each entry is an object
  - `name` (required): text
  - `desc` (required): text
  - `tag`: text

```json
{
  "kind": "stack_items",
  "items": [
    {
      "name": "End the lease in 2029",
      "desc": "The term finishes before the 2030 emission limits apply.",
      "tag": "Emission limits"
    },
    {
      "name": "Fix the lease rate",
      "desc": "A fixed rate holds the cost at {lease_cost} a year for the full term."
    },
    {
      "name": "Hold one older ferry",
      "desc": "It covers the routes if the leased ferries arrive late.",
      "tag": "Late delivery"
    }
  ]
}
```

## `stat_rows`

Stat rows: one row per item, a big figure in a left column with its label and a line of text beside it.

- `kind` (required): `"stat_rows"`
- `items` (required): a list, 1 or more; each entry is an object
  - `point` (required): a point
  - `label` (required): text
  - `text`: text

```json
{
  "kind": "stat_rows",
  "items": [
    {
      "point": {"data_ref": "rev_25"},
      "label": "Revenue in 2025",
      "text": "Fares from three routes cover the running cost with little to spare"
    },
    {
      "point": {"data_ref": "age_old"},
      "label": "Age of the two oldest ferries",
      "text": "Both are near the end of their working life"
    },
    {
      "point": {"data_ref": "ins_up"},
      "label": "Rise in their insurance premium",
      "text": "Insurers now price in the age of the fleet"
    }
  ]
}
```

## `table`

Table: a header band over rows of cells, with number chips, rating pills and numbers aligned right. A `num` cell is a chip with its row's number, or a short label, and a `pill` cell is a rating word, so neither takes a `point`: put a number in a `label`, `bold`, `txt` or `grey` cell, which shows its `text` or its `point`, never both. A pill's word sets its colour. `High` and `Medium-High` are red and `Low` is green, as for a risk or a cost; `Yes` is green and `No` is red. Where high is good, as in a chance of success, rate with `Strong`, `Fair` and `Weak`, or `Good`, `Fair` and `Poor`.

- `kind` (required): `"table"`
- `columns` (required): a list, 1 or more; each entry is text
- `rows` (required): a list, 1 or more; each entry is a list, 1 or more; each entry is an object of one of these forms
  - a form with:
    - `kind` (required): `"pill"`
    - `text` (required): one of `"Expired"`, `"Fair"`, `"Good"`, `"High"`, `"Low"`, `"Medium"`, `"Medium-High"`, `"Mixed"`, `"Neutral"`, `"No"`, `"Partly"`, `"Partly holds"`, `"Poor"`, `"Reversed"`, `"Strong"`, `"Weak"`, `"Yes"`
    - `point`: a point
  - a form with:
    - `kind` (required): one of `"num"`, `"label"`, `"bold"`, `"txt"`, `"grey"`
    - `text`: text
    - `point`: a point
- `aligns`: a list; each entry is one of `"l"`, `"c"`, `"r"`

```json
{
  "kind": "table",
  "columns": ["#", "Option", "Upfront cost", "Yearly lease", "Meets the limits"],
  "rows": [
    [
      {"kind": "num"},
      {"kind": "bold", "text": "Refit both ferries"},
      {"kind": "txt", "point": {"data_ref": "refit_cost"}},
      {"kind": "grey", "text": "n/a"},
      {"kind": "pill", "text": "No"}
    ],
    [
      {"kind": "num"},
      {"kind": "bold", "text": "Buy two electric ferries"},
      {"kind": "txt", "point": {"data_ref": "elec_cost"}},
      {"kind": "grey", "text": "n/a"},
      {"kind": "pill", "text": "Yes"}
    ],
    [
      {"kind": "num"},
      {"kind": "bold", "text": "Lease two diesel ferries"},
      {"kind": "grey", "text": "None"},
      {"kind": "txt", "point": {"data_ref": "lease_cost"}},
      {"kind": "pill", "text": "Partly"}
    ]
  ],
  "aligns": ["c", "l", "r", "r", "c"]
}
```

## `venn`

Venn: two overlapping sets on a dark panel, each captioned at its side, with the shared part filled and labelled.

- `kind` (required): `"venn"`
- `left` (required): an object
  - `label` (required): text
  - `text`: text
- `right` (required): an object
  - `label` (required): text
  - `text`: text
- `center` (required): an object
  - `label` (required): text
  - `text`: text

```json
{
  "kind": "venn",
  "left": {"label": "Operator", "text": "Runs the routes"},
  "right": {"label": "Lessor", "text": "Owns the ferries"},
  "center": {"label": "Lease", "text": "{lease_cost} a year"}
}
```

## `waterfall`

Waterfall: a running total built step by step, each step a floating column with its value on it. The value of an up or down step is its size, never negative, since move says its direction; a total after the first step equals what the steps before it come to, but for rounding. Rises and falls share one colour and no sign, so let the step's name or the chart's name say which way it moves.

- `kind` (required): `"waterfall"`
- `name`: text
- `unit` (required): text, not empty
- `steps` (required): a list, 2 or more; each entry is an object
  - `label` (required): text, not empty
  - `point` (required): a point
  - `move` (required): one of `"total"`, `"up"`, `"down"`
- `highlight`: text, not empty

```json
{
  "kind": "waterfall",
  "name": "What is left of revenue after the lease",
  "unit": "$M, 2025",
  "steps": [
    {"label": "Revenue", "point": {"data_ref": "rev_25"}, "move": "total"},
    {"label": "Operating cost", "point": {"data_ref": "cost_25"}, "move": "down"},
    {"label": "Lease", "point": {"data_ref": "lease_cost"}, "move": "down"}
  ],
  "highlight": "Lease"
}
```

## `what_changed`

What changed: for a decision question, one row per change: what changed on a solid label, how things stood before, how they stand now, and why.

- `kind` (required): `"what_changed"`
- `rows` (required): a list, 1 or more; each entry is an object
  - `label` (required): text
  - `from` (required): text
  - `to` (required): text
  - `why` (required): text

```json
{
  "kind": "what_changed",
  "rows": [
    {
      "label": "Emission rules",
      "from": "No limit on ferry emissions",
      "to": "Tighter limits from 2030",
      "why": "The harbour authority has announced them"
    },
    {
      "label": "Insurance",
      "from": "One premium for the whole fleet",
      "to": "Premiums up {ins_up} on the oldest vessels",
      "why": "Insurers now price the age of each vessel"
    },
    {
      "label": "Fleet age",
      "from": "Ferries with years of service left",
      "to": "Two ferries {age_old} old",
      "why": "They reach the end of their working life"
    },
    {
      "label": "Board question",
      "from": "Which ferries to refit",
      "to": "Whether to own or lease",
      "why": "A lease keeps cash free while the rules settle"
    }
  ]
}
```
