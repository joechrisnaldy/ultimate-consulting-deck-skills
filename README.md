# Ultimate Consulting Deck Skills

An agent skill that turns a business case, a brief, an old deck or a single message into consulting-style PowerPoint
slides. The title of each content slide states a conclusion, numbers carry their sources, and you can edit the text and
most charts in PowerPoint.

You give your agent the material. It agrees the story with you, then writes a small JSON spec. Scripts check that spec,
draw the slides and check the result.

## What it makes

![Column chart slide: the Switch is Nintendo's best-selling console](docs/images/consoles-sold.png)

These slides come from one sample deck: why the Nintendo Switch is popular, and what Nintendo should do next. The whole
deck, its source workbook and its spec are in [examples/nintendo-switch](examples/nintendo-switch/README.md).

> This is a sample analysis made from public information. It is not investment advice, and it is not affiliated with or
> endorsed by Nintendo.

| ![Table comparing four options, with the preferred one outlined](docs/images/four-options.png) | ![Executive summary with one row per question and a bottom line](docs/images/executive-summary.png) |
|---|---|
| Options scored against the same criteria | The answer first, one row per question |
| ![Column chart of games sold per player by year, with four notes beside it](docs/images/games-per-player.png) | ![Table of five risks, each with its evidence and a rating](docs/images/risks.png) |
| A trend, with what drives it beside it | Risks, each with its evidence |

![All the slides of the sample deck on one sheet](docs/images/contact-sheet.png)

That deck answers questions, as a case deck does. [examples/nintendo-strategy](examples/nintendo-strategy/README.md) is
a strategy deck on the same company: how Nintendo could move its players to its newest console.

![All the slides of the sample strategy deck on one sheet](examples/nintendo-strategy/out/contact_sheet.png)

A hard question looks different. [examples/nintendo-deep](examples/nintendo-deep/README.md) asks whether Nintendo should
hold the raised price of its newest console or cut it. It takes the question apart into claims and shows which held.

![Issue tree: the question, three branches with their claims, a verdict for each, and one branch not pursued](docs/images/issue-tree.png)

And this is an old deck before and after. [examples/nintendo-restyle](examples/nintendo-restyle/README.md) has both, and
says what changed.

| ![The old deck: plain slides with topics as titles](examples/nintendo-restyle/before.png) | ![The new deck: slides with conclusions as titles](examples/nintendo-restyle/out/contact_sheet.png) |
|---|---|
| Before | After |

A finished run gives you:

- the deck, with text and most charts you can edit in PowerPoint (retype a chart's labels after you change its data;
  table rows and columns cannot be added);
- a source workbook that lists every recorded number on the content and backup slides with its source, the quoted
  passage or the formula, and a confidence grade;
- the storyline as titles only and, for a case, one short answer per discussion question;
- the spec folder, where every later change is made.

## Install

1. Download
   [ultimate-consulting-deck.zip](https://github.com/joechrisnaldy/ultimate-consulting-deck-skills/releases/latest/download/ultimate-consulting-deck.zip)
   and unzip it.
2. Move the `ultimate-consulting-deck` folder into the folder where your agent looks for skills. For Claude Code that is
   `~/.claude/skills/`, where `~` is your user folder; make that folder first if it is not there.
3. Start a new session.

The skill needs Python and a few Python packages. The agent checks for them first, and asks you before it installs
anything. [INSTALL.md](INSTALL.md) has the versions, the folder for each agent, and what has been tested.

## Quick start

Put your files in a folder of their own, open your agent there, and ask for one of these:

```
Use the ultimate-consulting-deck skill to make a case deck from case.pdf that answers its discussion questions.
```

```
Use the ultimate-consulting-deck skill to make a strategy deck from brief.pdf: should we enter this market?
```

```
Use the ultimate-consulting-deck skill in deep mode: should we close a warehouse? Our data is in the folder data.
```

```
Use the ultimate-consulting-deck skill to make one slide from sales.csv that shows where the growth came from.
```

```
Use the ultimate-consulting-deck skill to restyle old-deck.pptx.
```

It reads PDF, PowerPoint (`.pptx`), text, Markdown and CSV files. It then stops for you at the scope, the
storyline and the delivery. For one to five slides, it stops only at the scope and the delivery; for a hard question,
it also stops at the issue tree.

To look at a finished example first, open the decks in [examples/nintendo-switch/out](examples/nintendo-switch/out),
[examples/nintendo-strategy/out](examples/nintendo-strategy/out),
[examples/nintendo-deep/out](examples/nintendo-deep/out),
[examples/nintendo-restyle/out](examples/nintendo-restyle/out) and
[examples/demo-harbour-line/out](examples/demo-harbour-line/out). Harbour Line is a made-up case that the tests use.

## Modes

| Mode | You bring | Status |
|---|---|---|
| case | A business case with discussion questions | Ready |
| strategy | A brief, a report, notes or data that need a storyline | Ready |
| quick | A message or a topic, for one to five slides | Ready |
| restyle | An existing `.pptx` to rebuild in this style | Ready |
| deep | A hard open question to structure and solve | Ready, first version |

Strategy mode starts from one of ten storylines, such as a business case, a market entry or a due diligence. Quick mode
makes the slides alone, with no cover or agenda. Restyle mode keeps what the old deck says: a check compares the numbers
in its text, tables and charts with the new deck, and each one that is not carried over is listed for you with the
reason. The check does not read pictures or compare wording. Deep mode takes a question apart into claims, tests each
one, and shows which held. It has no maps, organization charts or tornado charts yet.

## The look

There is one theme, `jc`: Arial, mostly dark blue and grey, with one bright blue for highlights. Red and green only mean
bad and good. [CONTRIBUTING.md](CONTRIBUTING.md) has the steps for adding another.

## How numbers are traced

1. Each number is recorded with its source and the passage it comes from, or with the formula that gives it. One read
   from a picture names that picture instead. A yearly growth rate is worked out by hand, and the agent is told to say
   so.
2. Slides refer to that record. Most quantities typed by hand as digits in the text fail the
   check.
3. The scripts look up each quote again in the text of your files, and work out each formula again.
   A quote that is not found lowers the number's grade; it does not stop the deck.
4. After drawing, an audit reads the text of the finished slides. It fails most numbers in digits that are not on
   record, unless they look like a label, such as a year, or the spec declares them as something else.
5. The workbook lists every recorded number on the content and backup slides with its source and a grade: quoted, lower
   confidence, or estimated.

A deck that fails a check is saved as a draft, with a red tag on every slide.

Some limits to know. A number you gave in chat, or one read from a picture or from a web page that was not saved, is not
looked up again by a script. And the scripts trace figures; they do not judge whether the argument is right. Read it
before you present it.

## In numbers

Counted from the files in this repository by `tools/readme_numbers.py`.

<!-- numbers:start -->
| What | How many |
|---|---|
| Check rules | 40 |
| Slide components | 20 |
| Icons | 48 |
| Themes | 1 |
| Slides in the Nintendo Switch example | 17 |
| Numbers recorded with their source or formula in that example | 140 |
| Slides in the Nintendo strategy example | 12 |
| Slides in the Nintendo deep example | 22 |
| Slides in the restyled example | 10 |
| Slides in the Harbour Line demo | 19 |
<!-- numbers:end -->

## What it asks first

The skill tells the agent to get your yes every time before it:

- installs anything;
- searches the web or opens a page you have not already agreed to;
- starts a helper agent.

It also tells the agent never to put your own figures, text from your files, or the name of your company, client or deal
into a web search, unless you have said they are public. These are instructions to the agent, so keep your agent's own
permission prompts on as well.

The scripts themselves do not use the network.

## Not tested yet

Version 1.0.0 was built on a Mac with Claude Code. Its scripts are tested on Linux too: every change runs the tests
there, all but one, which needs the Arial of a Mac. Case mode was also tried in fresh Claude Code sessions on the Mac,
just before the first release. Strategy, quick, restyle and deep modes were not.

Nobody has checked the skill in any other agent, with an agent on Linux, on Windows at all, on a Python version that
[INSTALL.md](INSTALL.md) does not list as tested, in Keynote, with the workbook in Excel, or with Chinese, Japanese or
Korean text in PowerPoint. If you try one of these, please
[open an issue](https://github.com/joechrisnaldy/ultimate-consulting-deck-skills/issues) and say how it went.

## Credits

- [hire-your-mck](https://github.com/brianlee0113/hire-your-mck) by Brian Lee: this skill builds on it. The ideas
  of a traced source for every number, checks before drawing and stops for approval come from it, as do several of the
  rules and parts of the code.
- Slideworks: an inspiration for the visual style. None of its text, templates or files is included.
- [Lucide](https://lucide.dev): the icons.
- [Liberation Sans](https://github.com/liberationfonts/liberation-fonts): used to measure text.
- [pypdf](https://github.com/py-pdf/pypdf): reads PDF files.

[CREDITS.md](CREDITS.md) has the licences and the files each one touches.

Not affiliated with McKinsey, BCG, Bain or any consulting firm.

## Contributing

Bug reports, component requests and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says how, and
[CHANGELOG.md](CHANGELOG.md) says what changed.

## License

[MIT](LICENSE)
