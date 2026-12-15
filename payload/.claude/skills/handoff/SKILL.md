---
name: handoff
description: Write this worktree's handoff file and one finished-work ledger line. Use when a task is done, when the topic changes, or when the user says they are leaving.
---
1. File = `.claude/handoff/<name>.md`. Get <name> with `<PY> .claude/hooks/helpers.py handoffname "<project folder>"` (lowercase worktree folder name; the main checkout is `main`; <PY> = interpreter in the hook command of .claude/settings.json).
2. Overwrite it (create the folder if needed), <=1 page, current state only, no secrets. First line exactly `# <name> - <one-line topic>`.
3. Then add only the sections that have content: Done / in progress, Key results, Claude did (anything done on its own, e.g. renamed a file), Next steps (exact next action), Cautions. Prefix bullets with [topic] ([all] if common). Verify repo state with git before writing; mark unverified items.
4. The file is committed with the repo. Private notes go in `.claude/handoff/<name>.local.md` (git-ignored, never injected).
5. Ledger: for each task finished in this session run `<PY> .claude/hooks/helpers.py ledgeradd "<project folder>" "<one line>"` (<=400 chars). Write only what the code cannot show: why it was done, a pitfall, a decision, the file or symbol to look at, what is unfinished. Never what the code already says. It writes one new file in the main checkout's `.claude/ledger/`, shared by every worktree; the next session gets the newest 20 lines injected.
6. Tell the user in one line that it is saved and to open a new session.
