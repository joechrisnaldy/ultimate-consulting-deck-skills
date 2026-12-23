# Contributing

Thank you for helping. This is an early version, so reports of what went wrong are the most useful thing you can send.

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

4. If you changed a component, run `tools/docs_components.py`; it writes the guide to all of them.

Use only made-up companies and figures in tests and in demo content. Do not copy text or templates from a consulting
firm or a paid product.

Step-by-step guides for adding a component or a theme come with version 1.0.
