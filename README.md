# claude-starter-kit-ko

Starter kit for non-developers using Claude Code (Claude Pro, Windows). A Claude session reads this kit and builds a working structure in ONE project folder: rules, helper agents, skills, a safety hook, and automatic session handoff.

## Install (3 steps)
1. Download this repo (green Code button, Download ZIP) and unzip it. Or: `git clone <this repo URL>`.
2. Open Claude Code in the folder where you do your work.
3. Paste this command (replace the path with the unzipped kit folder):

```
Read <PATH TO KIT FOLDER>/BOOTSTRAP.md and follow it step by step to set up my work folder. Write everything for me in my own language. Ask me at most 3 short multiple-choice questions.
```

Claude asks at most 3 questions, creates the files, and checks its own work. Existing files are never overwritten (backups are made).

## Needs
- Windows, Claude Code, Python 3 (`py -3`). If Python is missing, tell Claude: "explain how to install Python step by step".

## What you get
- `CLAUDE.md` / `RULES.md`: short always-loaded rules.
- Safety hook: blocks secrets access, force push, and runaway agent spawning.
- Auto handoff: after 3+ file edits, Claude writes a handoff note; a new session in the same folder picks it up. One task = one session.
- Ledger: one line per finished task, readable by every session.

## Docs (Korean)
- `docs/CLAUDE_GUIDE_KO.pdf` full guide, `docs/CHEATSHEET_KO.md`, `docs/QA_KO.md`, plus a PDF guide for the desktop app in `docs/`.
- Self-test of the hook: `py -3 payload/.claude/hooks/test_guard.py` (expects `60/60 passed`).

## Limits
The safety hook blocks common risky paths only, not all. Keep important keys elsewhere. Use at your own risk.
