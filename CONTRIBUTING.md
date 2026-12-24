# Contributing

Thank you for helping. Reports of what went wrong are the most useful thing you can send.

## Report a bug or ask for something

[Open an issue](https://github.com/joechrisnaldy/ultimate-consulting-deck-skills/issues) for a bug, a slide component
you miss, or a theme you would like. For a bug, please add:

- the agent and its version, your operating system, and the last line `check_env.py` prints;
- what you asked for, and what happened instead;
- the finding or error, copied in full apart from anything confidential.

Do not attach a confidential case or deck. A small made-up example that shows the same problem is better.

If you tried the skill in an agent that [INSTALL.md](INSTALL.md) marks "untested", say how it went, good or bad.

## Send a change

Pull requests are welcome. For anything larger than a small fix, open an issue first so we can agree on it.

1. Set up a virtual environment outside the repository, with Python 3.10 to 3.14, the skill's packages and the ones for
   tests:

   ```bash
   python3 -I -m venv ~/.venvs/ucd-dev
   ~/.venvs/ucd-dev/bin/python -I -m pip install -r skills/ultimate-consulting-deck/requirements.txt
   ~/.venvs/ucd-dev/bin/python -I -m pip install -r requirements-dev.txt
   ```

2. Write a test that fails, then the change that makes it pass.
3. Run all the tests. One of them needs Python 3.10 as well: set `UCD_PY310` to its path if it is not found.

   ```bash
   ~/.venvs/ucd-dev/bin/python -I -m pytest -q
   ```

4. Open the pull request. GitHub runs the tests on Linux with Python 3.10, 3.13 and 3.14, all but one, which needs the
   Arial of a Mac. If a run fails, open its log: near the end, each line that starts with `FAILED` names a test and what
   went wrong. A run also fails when a second test is skipped. The tests of a first pull request wait for a maintainer
   to start them.

Use only made-up companies and figures in tests and in demo content. Do not copy text or templates from a consulting
firm or a paid product.

## Add a component

A component draws one kind of slide body, such as a table or a waterfall chart. Look first at a small one, `icon_rows`:
the steps below name its files. In the paths, `ucd/` stands for `skills/ultimate-consulting-deck/scripts/ucd/`.

1. **The fields.** Write `ucd/spec/schema/body/KIND.json`: which fields the body has, and which it needs. See
   `ucd/spec/schema/body/icon_rows.json`.
2. **The drawing.** Write `ucd/components/KIND.py` with a `render` function, a `ghost` function for a slide that is only
   planned, and a `COMPONENT`. The first paragraph of its docstring becomes its text in the guide. Use colour roles,
   such as `structure`, never a colour code, and call `ctx.warn_fit` when the content is too tall for its box. See
   `ucd/components/icon_rows.py`; `ucd/components/base.py` explains the rest.
3. **An example.** Write `ucd/components/examples/KIND.json`. Its `{tokens}` are data points of
   `tests/fixtures/base-case/data.json`.
4. **The list.** Add the component to `ucd/components/__init__.py`. If its slide is an exhibit with little text, add the
   kind to `EXHIBIT_KINDS` in `ucd/checks/rules_storyline.py` too, or a check may call the slide too empty.
5. **The test bodies.** Copy the example of step 3, unchanged, to `tests/fixtures/components/KIND/filled/body.json`; a
   test compares the two. Put an unfinished body in `tests/fixtures/components/KIND/ghost/body.json`. In
   `tests/test_components.py`, add the kind to `BUDGETS` with the number of texts it may draw in the highlight colour.
   If a field holds a code that the slide does not show as written, such as the name of an icon, add the field to
   `CODES` there. Write a test for what is special about your component.
6. **The guide and the README's numbers.** Write both again:

   ```bash
   ~/.venvs/ucd-dev/bin/python -I tools/docs_components.py
   ~/.venvs/ucd-dev/bin/python -I tools/readme_numbers.py --write README.md
   ```

7. **Look at it.** Use the component on a slide of a copy of `tests/fixtures/base-case`, build the deck, draw it and
   look at the picture. The tests cannot tell whether a slide looks good.

   ```bash
   cp -R tests/fixtures/base-case /tmp/try-spec
   ~/.venvs/ucd-dev/bin/python -I skills/ultimate-consulting-deck/scripts/build.py /tmp/try-spec --out /tmp/try.pptx
   ~/.venvs/ucd-dev/bin/python -I skills/ultimate-consulting-deck/scripts/qa_render.py /tmp/try.pptx --out /tmp/try-pictures
   ```

Put that picture in the pull request.

## Add a theme

A theme is one file of colours: `skills/ultimate-consulting-deck/assets/themes/jc.json` is the only one so far.

1. Copy it to a new name in the same folder, such as `forest.json`, and set `name` in it to `forest`.
2. Change the colours. Keep every role and the font: the checks measure text in Arial.
3. Check that text stays readable in each pair of colours the slides use for it, and that the highlight does not look
   like good, bad or caution:

   ```bash
   ~/.venvs/ucd-dev/bin/python -I tools/theme_check.py skills/ultimate-consulting-deck/assets/themes/forest.json
   ```

4. Build the demo in it, draw it and look at the pictures. The names along the axis of a chart stay black in every
   theme:

   ```bash
   ~/.venvs/ucd-dev/bin/python -I skills/ultimate-consulting-deck/scripts/build.py examples/demo-harbour-line/spec --theme forest --out /tmp/forest.pptx
   ~/.venvs/ucd-dev/bin/python -I skills/ultimate-consulting-deck/scripts/qa_render.py /tmp/forest.pptx --out /tmp/forest-pictures
   ```

5. Some pages say that `jc` is the only theme. Name yours here, in `README.md` under "The look", and in three guides
   that the agent reads: `skills/ultimate-consulting-deck/references/workflow.md`,
   `skills/ultimate-consulting-deck/references/defaults.md` and
   `skills/ultimate-consulting-deck/references/spec-guide.md`. Write the README's numbers again, then run all the tests:

   ```bash
   ~/.venvs/ucd-dev/bin/python -I tools/readme_numbers.py --write README.md
   ```

Do not copy the colours of a real consulting firm.
