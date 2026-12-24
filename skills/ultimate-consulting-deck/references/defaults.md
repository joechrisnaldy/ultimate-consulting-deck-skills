# Defaults

Use these when you cannot ask the user, or when the user leaves a question to you. Record each default you take, and
list it in the final message in plain words.

## How to record a checkpoint

Each checkpoint in `qa.checkpoints` holds one field: `answer` or `default_id`, never both.

```json
"checkpoints": {
  "cp1": {"default_id": "cp1-audience, cp1-length"},
  "cp2": {"answer": "Titles agreed after moving the price check forward"}
}
```

- The user settled everything: write `answer`, in a few words.
- You took one default or more: write `default_id` with their ids, separated by commas, even if the user answered the
  other questions of that round. The build copies these ids into `defaults_applied`, so none is forgotten.

Never write `answer` for something the user did not say.

## Checkpoint 1: scope

| Id | Question | Default |
|---|---|---|
| `cp1-mode` | Which mode? | `case` when the material is a case with questions, `restyle` when the user wants an old deck rebuilt, `quick` when they ask for one to five slides, `deep` when the question is open and claims must be tested to answer it, else `strategy`. |
| `cp1-storyline` | Strategy: which storyline? | The type whose reader must do what this reader must do, from the table in `strategy.md`. If nothing says what they must do, `decision` when the material names options, else `strategy`. |
| `cp1-question` | Deep: what exactly is the question, and what is left out? | The wording the material supports best, at the level its reader can decide on. |
| `cp1-message` | Quick: what must each slide say? | The strongest message the material proves. |
| `cp1-old-deck` | Restyle: hidden slides, the order, pictures of charts? | Leave hidden slides out, with the reason in the map. Keep the old order. Keep a picture as a picture. |
| `cp1-audience` | Who reads it, and what do they decide? | The person or board the material names, deciding its main question. If it names nobody, the company's leadership. |
| `cp1-length` | How long? | Case: the table below. Strategy: 8 to 13 content slides, starting from those of the storyline. Deep: the 12 to 16 content slides of the scaffold, 22 to 28 slides in all. Quick: one slide. Restyle: as many content slides as the old deck, plus one for each slide too full to read. |
| `cp1-outside-data` | May outside facts be used? | No. The user's material only, with a placeholder where a needed figure is missing. |
| `cp1-theme` | Which theme? | `jc`, the only one in this version. |

Default length of a case deck, counting the cover, executive summary, agenda, dividers and end slide:

| Questions | Slides per question | Deck |
|---|---|---|
| 1 | 4 | 9 |
| 2 | 4 | 14 |
| 3 | 4 | 19 |
| 4 | 3 | 20 |
| 5 | 3 | 24 |
| 6 | 2 | 22 |
| 7 to 9 | 2 | 25 to 31; say so in the final message |

`new_spec.py` takes at most 9 questions: the executive summary has no room for more, so the deck could never be final.
Merge questions that share an answer, or make two decks, and say so in the final message.

The storylines start with 8 to 10 content slides, so a strategy deck is 12 to 14 slides with the cover, executive
summary, agenda and end slide, and at most 17 before you ask what can go to the backup. A quick deck has one slide,
unless the user asks for more, up to five.

Short material gives a short deck. Do not pad it to reach a number.

## Checkpoint 2: storyline

A quick deck has no checkpoint 2, so leave `cp2` out.

| Id | Question | Default |
|---|---|---|
| `cp2-tree` | Deep: are these the right branches and claims? | Go ahead with the tree you recommend, cut branches included. |
| `cp2-storyline` | Is the story right? | Go ahead with the storyline as drafted, after your own titles-only read finds no gap. |

## Checkpoint 3: delivery

| Id | Question | Default |
|---|---|---|
| `cp3-delivery` | Deliver now, or wait for missing figures? | Deliver now. Open placeholders stay marked on their slides and are listed in the final message. |

## Actions that need a yes

With nobody to give a yes, the answer to each of these is no:

- **Installing a package:** stop, and give the exact command to run.
- **Searching the web or fetching a page:** do without, and use placeholders.
- **Starting a helper agent:** do the work yourself.

Name in the final message anything you held back for this reason.
