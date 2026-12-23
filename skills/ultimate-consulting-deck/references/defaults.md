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
| `cp1-mode` | Which mode? | `case` when the material is a case with questions. With no question in it, propose the questions you would frame it as, as `SKILL.md` says. If nobody can answer, stop and say which later mode it fits. |
| `cp1-audience` | Who reads it, and what do they decide? | The person or board the case names, deciding the case's main question. If it names nobody, the company's leadership. |
| `cp1-length` | How long? | The table below. |
| `cp1-outside-data` | May outside facts be used? | No. The case only, with a placeholder where a needed figure is missing. |
| `cp1-theme` | Which theme? | `jc`, the only one in this version. |

Default length, counting the cover, executive summary, agenda, dividers and end slide:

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

A short case gives a short deck. Do not pad it to reach a number.

## Checkpoint 2: storyline

| Id | Question | Default |
|---|---|---|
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
