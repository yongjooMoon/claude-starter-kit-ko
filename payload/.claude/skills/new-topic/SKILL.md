---
name: new-topic
description: Use when the user says "add topic X". Creates a topic folder with its own CLAUDE.md and RULES.md; changes no existing file except DECISIONS.md.
---
A topic = a root folder holding CLAUDE.md. Topic folders exist only after this skill runs; the root CLAUDE.md has no per-topic row. Separation is by instruction only (nothing blocks reading other folders).
Slug = short lowercase a-z0-9-, never starting with `secrets` or `env` (the guard blocks those names). Never move, rename or delete the user's existing files.
1. Original folder only: run `git rev-parse --show-toplevel`. If `<top>/.git` is a FILE, this is a linked worktree: create nothing; tell the user to run "add topic X" in the original project folder. Folder: continue. No git repo: continue, skip the commit step.
2. Create (each is read only when the topic is named):
   - ./<slug>/CLAUDE.md, <=800 bytes: `# <slug>: <purpose>`, what lives here, the line `Read RULES.md here; root ../CLAUDE.md also applies.`
   - ./<slug>/RULES.md: 3-6 one-line rules `rule - reason - enforcement` for this topic only; never copy root rules.
   - No skills folder now: create `./<slug>/.claude/skills/<name>/SKILL.md` (<=15 lines) only when the user repeats a procedure. No agents here.
   - Collision: a plain FILE named <slug> exists -> use `<slug>-area` and say so. ./<slug>/ exists -> keep its files, add only what is missing; back up any changed file as `<name>.bak-<date>`.
3. Append to ./DECISIONS.md: `- [<slug>] <date> - topic folder <slug>/ added [user]`.
4. Recommend, one line, only if the topic matches (UNVERIFIED benefit; install only on yes, one at a time; never install unasked):
   - code: `graphify` (code map, fewer file reads; copy ~/.claude/skills/graphify, needs the graphify CLI), `caveman:surgical-patch`
   - design/UI: `ui-ux-pro-max`, `apple-design`; charts: `dataviz`
   - research/papers: `scientific-thinking-literature-review`, `scientific-thinking-scholar-evaluation`
   - public text: `fact-check`, `double-check` (already here); no match: recommend nothing.
5. Run `git status --short` and show it. Ask once: "Commit now so new workspaces see it? 1 yes (default)". On yes: `git -C "<top>" add <folder>/ DECISIONS.md`, then `git config user.email`. Address printed: `git commit -m "add topic <slug>"`. Nothing printed: `git -c user.name=Claude -c user.email=c@local commit -m "add topic <slug>"`. Never push.
6. Run `<PY> "<top>/.claude/hooks/helpers.py" verify "<top>"` (<PY> = interpreter in the hook command of .claude/settings.json). Then one line to the user: after yes, open a new workspace for the topic; after no, commit first (workspaces see only committed files).
