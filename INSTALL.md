# Install

The skill is one folder, `ultimate-consulting-deck`. You put it where your agent looks for skills. The agent then guides
you through the rest.

The skill was tried in fresh sessions of Claude Code on a Mac, in case mode only, with the versions just before 0.1.0.
Every other agent below is untested, and its folder comes from its maker's documentation, read on 22 December 2026. The
scripts themselves are tested on macOS and Linux, not on Windows.

## What you need

- **Python 3.10 to 3.14**, tested with 3.10, 3.13 and 3.14. Check with `python3 --version`. If yours is older or newer,
  get 3.14 from [python.org](https://www.python.org/downloads/).
- **Five Python packages:** python-pptx, XlsxWriter, lxml, pillow and typing-extensions. You do not have to install them
  yourself: the agent asks for your yes, then puts them in a folder of their own.
- **LibreOffice and pdftoppm, if you want the agent to see the slides.** The deck builds without them, but the agent
  cannot look at the result. Get LibreOffice from
  [libreoffice.org](https://www.libreoffice.org/download/). `pdftoppm` is part of
  [Poppler](https://poppler.freedesktop.org/). On a Mac with [Homebrew](https://brew.sh):

  ```bash
  brew install --cask libreoffice
  ```

  ```bash
  brew install poppler
  ```

  On Ubuntu:

  ```bash
  sudo apt-get install libreoffice-impress libreoffice-calc poppler-utils fonts-liberation
  ```

## Claude Code

1. Download
   [ultimate-consulting-deck.zip](https://github.com/joechrisnaldy/ultimate-consulting-deck-skills/releases/latest/download/ultimate-consulting-deck.zip)
   and unzip it. Use the `ultimate-consulting-deck` folder that has `SKILL.md` directly inside.
2. Move that folder into `~/.claude/skills/`, where `~` is your user folder. If there is no `skills` folder there, make
   it first. On a Mac, if it is in your Downloads folder:

   ```bash
   mkdir -p ~/.claude/skills && mv ~/Downloads/ultimate-consulting-deck ~/.claude/skills/
   ```

3. Start a new session in the folder that holds your files, and ask for a deck. The first time, the agent checks your
   Python and asks before it installs the packages.

To use it in one project only, put the folder in that project's `.claude/skills/` instead (Anthropic, n.d.-b).

## Other agents on your computer

The steps are the same; only the folder differs.

| Agent | For all your projects | For one project | Status | Source |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | Case mode tried, just before 0.1.0 | Anthropic, n.d.-b |
| Codex | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | OpenAI, n.d.-b |
| GitHub Copilot CLI | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | GitHub, n.d.-b |
| GitHub Copilot in VS Code | `~/.copilot/skills/` | `.github/skills/` | Untested; reports welcome | Microsoft, 2026 |
| Grok Build desktop app (formerly Cursor) | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | SpaceXSI, 2026a, 2026b |
| Devin Desktop (formerly Windsurf) | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | Cognition, n.d.-a, n.d.-b |
| Gemini CLI (replaced by Antigravity CLI for the unpaid tier and Google One) | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | Google, 2026 |
| Google Antigravity app and CLI | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | Google, n.d. |
| OpenCode | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | OpenCode, n.d. |
| Amp | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | Amp, n.d. |
| goose | `~/.agents/skills/` | `.agents/skills/` | Untested; reports welcome | Agentic AI Foundation, n.d. |

Some of these agents read other folders as well; see their own pages.

Do you use Claude Code and others that read `~/.agents/skills/`? Keep the only copy there, with none in
`~/.claude/skills/`, and link to it from Claude Code, which follows such a link (Anthropic, n.d.-b):

```bash
mkdir -p ~/.claude/skills && ln -s ~/.agents/skills/ultimate-consulting-deck ~/.claude/skills/
```

An agent that runs commands in a sandbox may block the download of the packages. Codex, for example, has network access
off by default (OpenAI, n.d.-a). Approve that one command, or install the packages yourself first.

## Agents in the cloud

A cloud agent does not see the folders on your computer. Put the skill folder in your repository and commit it. All of
these are untested; reports welcome.

- **Claude Code in the cloud:** `.claude/skills/` (Anthropic, n.d.-a)
- **Codex Cloud:** `.agents/skills/` (OpenAI, n.d.-b, n.d.-c)
- **GitHub Copilot cloud agent:** `.github/skills/` (GitHub, n.d.-a)

The packages must be there too, or the agent needs network access to install them.

## Claude and ChatGPT apps

Untested; reports welcome.

- **Claude:** turn on code execution in the settings, then open Plugins, Add, Upload plugin, and upload the ZIP file
  itself, not the unzipped folder. If your browser already unzipped it, compress the folder again first. If your sidebar
  still shows Customize, open Customize, Skills, and create a skill by uploading the file (Anthropic, n.d.-d).
- **ChatGPT:** on some workspace plans, open Plugins, Skills, Add, and upload it from your computer. The workspace's
  settings decide whether you can (OpenAI, n.d.-d).

Developers can also upload it to the Claude API (Anthropic, n.d.-e) or give it to a Claude Managed Agent (Anthropic,
n.d.-c). The API has no network access and installs no packages while it runs (Anthropic, n.d.-e), so check first that
every package is there.

## Update or remove

To update, delete the old `ultimate-consulting-deck` folder and put the new one in its place. If you made the link
above, do this in `~/.agents/skills/` and leave the link. The skill writes your decks to the folder you work in, never
into its own, so nothing of yours is lost.

To remove it, delete that folder, and the link if you made one. If you let the agent install the packages, delete the
folder it named for them as well.

## If something goes wrong

- **The agent does not know the skill.** Check that `SKILL.md` sits directly inside `ultimate-consulting-deck`, not one
  folder deeper, and start a new session.
- **A package will not install.** Check your own Python; the last line gives its version and which packages it is
  missing. Packages the agent put in a folder of their own do not show there:

  ```bash
  python3 -I ~/.claude/skills/ultimate-consulting-deck/scripts/check_env.py
  ```

- **Anything else.** [Open an issue](https://github.com/joechrisnaldy/ultimate-consulting-deck-skills/issues); see
  [CONTRIBUTING.md](CONTRIBUTING.md) for what to include.

## References

Agentic AI Foundation. (n.d.). *Agent skills*. goose. Retrieved December 22, 2026, from
https://goose-docs.ai/docs/guides/context-engineering/using-skills

Amp. (n.d.). *Skills*. Amp Docs. Retrieved December 22, 2026, from https://ampcode.com/docs/customize/skills

Anthropic. (n.d.-a). *Configure cloud environments*. Claude Code Docs. Retrieved December 22, 2026, from
https://code.claude.com/docs/en/cloud-environments

Anthropic. (n.d.-b). *Extend Claude with skills*. Claude Code Docs. Retrieved December 22, 2026, from
https://code.claude.com/docs/en/skills

Anthropic. (n.d.-c). *Skills*. Claude Platform Docs. Retrieved December 22, 2026, from
https://platform.claude.com/docs/en/managed-agents/skills

Anthropic. (n.d.-d). *Use skills in Claude*. Claude Help Center. Retrieved December 22, 2026, from
https://support.claude.com/en/articles/12512180-using-skills-in-claude

Anthropic. (n.d.-e). *Using Agent Skills with the API*. Claude Platform Docs. Retrieved December 22, 2026, from
https://platform.claude.com/docs/en/build-with-claude/skills-guide

Cognition. (n.d.-a). *Devin Desktop FAQ*. Devin Docs. Retrieved December 22, 2026, from
https://docs.devin.ai/desktop/devin-desktop-faq

Cognition. (n.d.-b). *Devin Local customizations*. Devin Docs. Retrieved December 22, 2026, from
https://docs.devin.ai/desktop/devin-local/customizations

GitHub. (n.d.-a). *Adding agent skills for GitHub Copilot*. GitHub Docs. Retrieved December 22, 2026, from
https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills

GitHub. (n.d.-b). *Adding agent skills for GitHub Copilot CLI*. GitHub Docs. Retrieved December 22, 2026, from
https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills

Google. (n.d.). *Agent skills*. Google Antigravity Docs. Retrieved December 22, 2026, from
https://antigravity.google/docs/skills

Google. (2026, April 30). *Agent skills*. Gemini CLI. https://geminicli.com/docs/cli/skills/

Microsoft. (2026, December 15). *Agent skills reference*. Visual Studio Code.
https://code.visualstudio.com/docs/agents/reference/agent-skills-reference

OpenAI. (n.d.-a). *Agent approvals & security*. ChatGPT Learn. Retrieved December 22, 2026, from
https://learn.chatgpt.com/docs/agent-approvals-security

OpenAI. (n.d.-b). *Build skills*. ChatGPT Learn. Retrieved December 22, 2026, from
https://learn.chatgpt.com/docs/build-skills

OpenAI. (n.d.-c). *Cloud environments*. ChatGPT Learn. Retrieved December 22, 2026, from
https://learn.chatgpt.com/docs/environments/cloud-environments

OpenAI. (n.d.-d). *Skills in ChatGPT*. OpenAI Help Center. Retrieved December 22, 2026, from
https://help.openai.com/en/articles/20001066-skills-in-chatgpt

OpenCode. (n.d.). *Skills*. Retrieved December 22, 2026, from https://opencode.ai/docs/skills/

SpaceXSI. (2026a, November 23). *Agent skills*. SpaceXSI Docs.
https://docs.grok.com/build/agents-window/skills

SpaceXSI. (2026b, November 30). *Cursor is now Grok Build*. Grok.
https://grok.com/news/cursor-is-now-grok-build
