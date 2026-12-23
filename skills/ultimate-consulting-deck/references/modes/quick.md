# Quick mode

For one to five slides that stand on their own: a page for a meeting, a chart for someone else's deck, a summary of a
note. The deck is those slides and nothing else. It has no cover, executive summary, agenda, dividers or end slide.

```
python -I <skill>/scripts/new_spec.py --mode quick --slug <slug> [--slides 3]
```

## One message per slide

- Write the message before you choose anything else, as one sentence that says what the reader should think or do. It
  becomes the title.
- If the user gives a topic and no message, such as "a slide on our churn", offer two or three messages that the
  material supports, and let them pick. That is the one question worth asking at checkpoint 1.
- If one slide needs two messages, make two slides.
- Choose the component from the table in `style.md`, by what the title claims.

## What stays the same

- Every number is a data point with its source, and the workbook comes with the deck, even for one slide.
- Titles, highlights, source lines, the visual pass and the judged rules work as in any deck. G-04 gets `n/a` in
  any quick deck, which has no executive summary, and so do the other rules on the order of the slides when there is
  one slide. Say why in the note.
- An `options_matrix` prints the names in `registers.options`. List the options there, or it prints the ids.
- A web source needs the user's yes, recorded in `meta.research_approvals`.
- What the user gave you is a source of kind `user_provided`. Give it the `input_id` of its file, or none of its quotes
  is looked up.

## What is shorter

- Two checkpoints: scope (cp1) and delivery (cp3). There is no checkpoint 2, because there is no storyline to agree.
  With two slides or more, show the titles in the same message as the scope question.
- No ghost deck. Fill the slides, check, build and look.
- `meta.title` is not drawn, since there is no cover. Fill it in all the same: it heads `storyline.md`.
- `sections`, `storyline.exec_rows` and a slide's `section` stay out of the spec. The check refuses the first two,
  because a quick deck would leave them out without a word. `storyline.answer` is optional.

## When to leave quick mode

More than five slides, or slides that only make sense in one order, need a storyline: propose strategy mode. On a yes:

1. Scaffold the strategy deck under a new slug.
2. Copy `data.json` and the `inputs/` folder over, then `inputs`, `meta.names`, `meta.research_approvals` and
   `registers` from the old `deck.json`. If the new scaffold lists options, keep that list and put the real ones in it.
3. Write each finished slide over the scaffold slide whose job it does, and keep that slide's `section`. Do not copy the
   files across by name: both decks number theirs from `01.json`.

For a storyline with no slides, use strategy mode too, and stop at its checkpoint 2.
