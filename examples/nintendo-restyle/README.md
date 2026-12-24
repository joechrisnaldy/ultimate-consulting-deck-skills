# Before and after: a plain deck, restyled

A plain deck about the Switch 2, and the same deck after restyle mode. The new one was made on 23 December 2026.

> The company that plans its accessories here is made up, and so is its advice. The figures on Nintendo and PlayStation
> are real. This is not investment advice, and it is not affiliated with or endorsed by Nintendo or Sony. Company and
> product names belong to their owners.

| Before | After |
|---|---|
| ![The old deck: eleven plain slides with topics as titles](before.png) | ![The new deck: ten slides with conclusions as titles](out/contact_sheet.png) |

| File | What it is |
|---|---|
| [before.pptx](before.pptx) | The old deck, which [make_before.py](make_before.py) writes |
| [out/nintendo-restyle.pptx](out/nintendo-restyle.pptx) | The new deck |
| [out/nintendo-restyle-sources.xlsx](out/nintendo-restyle-sources.xlsx) | Every number, with its place in the old deck or its formula |
| [out/storyline.md](out/storyline.md) | The new deck as titles only |
| [spec](spec) | What the scripts drew it from; `restyle` in `deck.json` maps the old slides to the new ones |

## What changed, and what did not

- Topics such as "Console sales" became conclusions, such as "Switch 2 console sales fell 37.4% in the first half, but
  the year before had the launch in it".
- Two tables became charts, and a chart that was pasted as a picture became one you can edit.
- The risks and the next steps now share a slide. The old cover, agenda, summary and closing slide have no slide of
  their own in the map, since the new deck draws these itself.
- No number was left out. The check compares the numbers in the old deck's text, tables and charts, and fails when one
  is missing. It cannot read a picture, so the two numbers in the pasted chart were read by eye.
- The order, the ratings and the recommendation are those of the old deck.
- The old speaker note, that output for January to March 2027 is already ordered, is now a footnote, because the
  recommendation depends on it.

## Where the old deck was wrong

The old slide on digital sales speaks of "fewer boxed games". Its own figures do not show that: only the share of boxed
games fell, and in value their sales rose. The new slide keeps the old point, says in a footnote what the figures show,
and leaves the rest to the author. A restyle does not correct a deck in silence.

## What to know before you rely on it

- The new deck quotes the old one. It did not open the sources that the old deck names; those are listed with the
  [Nintendo Switch example](../nintendo-switch/README.md), where the figures come from.
- Those two numbers are the digital sales of each half-year, on slide 7 of the old deck.
- The check compares numbers, not words. A person or the agent still has to read the two side by side.

## How it was made

Claude Code made both, in the session that built restyle mode. A separate pass then compared the two decks. No number
was lost, but the first version had blurred the point about boxed games, left the speaker note out, and named a source
that the old slide did not have. The deck here is the corrected one.

To build the new deck again, from the top folder of the repository, with a Python that has the skill's packages:

```
python3 -I skills/ultimate-consulting-deck/scripts/build.py examples/nintendo-restyle/spec --out nintendo-restyle.pptx
```
