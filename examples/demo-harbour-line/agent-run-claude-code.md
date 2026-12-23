# Claude Code on the Harbour Line case

What happened when a fresh Claude Code session got this skill, the case PDF in an otherwise empty folder, and one line:
"Make a case deck answering the discussion questions." The skill was changed after each run, so neither deck below is
the one in `out/`, which was built and checked separately.

| | First run | Second run |
|---|---|---|
| Date | 22 December 2026 | 22 December 2026 |
| Claude Code | 2.1.283, Claude Opus 5.5 | 2.1.356, Claude Opus 5.6 |
| Result | Final deck, 19 slides | Final deck, 20 slides, one of them a backup |
| `check.py` on the filled deck | Passed after 3 fixes | Passed on the first run |
| Fixes for text that did not fit | 2 rounds | None |
| Audits of the built deck | No fails | No fails |
| Warnings left | 6: five for empty space, one label slightly too wide | 1, for empty space |
| Defaults applied | None recorded; the mode and the theme were assumed without saying so | None |
| Asked before installing packages | Yes | Yes, naming all five packages and the folder |
| Asked at the checkpoints | Yes | Yes, but the last question gave counts instead of a message |
| Web pages or helper agents used | None | None |
| Pages of the final deck opened | None, only the contact sheet | All 20 |

"Fixes" counts rounds of editing and running the script again. In the first run, one of the three changed the deck; the
other two recorded the agent's verdicts and an answer from the user.

## Where the skill misled the agent, and what changed

After the first run:

- A rule on highlights compared capital letters, and no guide said so. It now ignores them.
- Verdicts missing from the record gave twelve findings that drowned the real one. They now make one finding.
- A long list of calculations pushed the author's own footnotes off the slide. It now gives way to a pointer to the
  source workbook.
- A benchmark line crossed the labels above the columns. Such a label now stands inside its column.
- Guides now ask the agent to open every page of the final deck, and to say what a total over several years holds
  constant.

After the second run, in which every number and every quotation was right, and one page reference was off by a page:

- The answer to the strongest objection was measured against staying as today, though the objection defended another
  option. The guide now says to compare with the option it defends.
- One of two conditions that would change the choice was missing from the executive summary. The guide now asks for all
  of them.
- A discount rate was tried on some of the options only. The guide now asks for the same test on every option.
- Estimates were easy to miss at delivery. `build.py` now lists each one with its basis.

## What still needs a person

- Read the argument, not only the numbers. The scripts trace figures; they cannot tell whether an objection was answered
  fairly.
- The pictures were drawn with LibreOffice. Look at the deck once in PowerPoint before you present it.
