# BOOTSTRAP (for Claude: follow in order)

<KIT> = absolute path of this file's folder. <W> = absolute path of the work folder. <PY> = bare command from step 1. Use forward slashes; replace placeholders before running anything.
Write user-facing text in the user's language. If the user declines a write, stop, run verify, say which files are missing. Never report success.

## 1. Inspect (no questions yet)
- List <W> (top level only); read README, existing CLAUDE.md and .claude/ if present. Infer the domain; if unclear, say so.
- Interpreter: `python`, `python3`, `py -3` in order; take the first where `<cmd> -c "print(1)"` prints 1 (rejects the Windows Store stub). None: stop, tell the user to install Python.
- Git: `<PY> "<KIT>/payload/.claude/hooks/helpers.py" gitstate "<W>"` prints `repo` or `no repo here` (then `git init` after step 2; never ask). The only skip is `git` itself missing.

## 2. Probe (before generating anything)
Create <W>/.claude if needed, write `<W>/.claude/.probe` with the Write tool, then delete it.
If the mkdir or write is denied or something is in the way: STOP, generate NOTHING, say exactly one sentence (no list, no options) in the user's language, then wait: "I cannot create the .claude folder here (permission or something in the way), so please approve it and say ok."
Never rename or delete anything yourself; `rmdir` only an empty .claude the probe created. After the reply repeat the probe; if it fails again, stop with the same sentence.
Probe fails in headless acceptEdits mode; use interactive or auto mode. Approval prompt: untested.

## 3. Pick-turns (max 3; EXACTLY one question per message; no questionnaire)
Each turn: one short question, at most 3 numbered options, option 1 is `(default)`, and the line "pick a number or type your work". ok or empty = 1; a number = that option; free text = the user's own answer if concrete, else re-ask once, then apply 1 (record raw, [user]). Every re-ask counts in 'questions asked'. Never ask the user to name a skill, agent or command. Skip a turn step 1 already answered.
- Turn 1: "I think your work is X (and Y). 1 yes (default) 2 no, let me say it" then take their words as the domain.
- Turn 2: "What must never happen without asking you first? 1 all of these (default) 2 sending/publishing/spending 3 deleting files". Domain rules come from this answer (blueprint/principles.md).
- Turn 3: "How should reports look? 1 short, verified/unverified first (default) 2 detailed"
Profile 'middle' (blueprint/process.md). The reply language is the user's language: write it into RULES.md `language:`.

## 4. Generate (never overwrite; back up first)
Before writing: copy any existing target to `<name>.bak-<date>`. If a target exists, MERGE and keep the user's text. If ./SECRETS.local.md exists, do not copy or back it up with Bash (the hook denies it); leave it untouched and say so. Never create SECRETS content.
Copy the tree <KIT>/payload/ into <W> (Read + Write tools; copy files as is) in this order, so CLAUDE.md names only things that exist:
1. .claude/agents/*.md, .claude/skills/*/SKILL.md, .claude/hooks/* (all five hook files), .claude/handoff/.gitkeep, .claude/ledger/.gitkeep
2. .claude/CLAUDE.md, RULES.md (fill `{{LANGUAGE}}`), DECISIONS.md, .gitignore (merge: add missing lines)
3. CLAUDE.md LAST of the text files: fill `{{PROJECT}}`, `{{PURPOSE}}` and `{{DOMAIN_RULE}}` (from turn 2; delete the line if none). Must stay <=1800 chars AND <=5632 bytes (`<PY> .claude/hooks/helpers.py capcheck CLAUDE.md`). Existing CLAUDE.md: keep its rules, append only missing ones, say what changed.
4. Settings, after 1-3 exist (back up an existing settings.json first):
`<PY> "<KIT>/payload/.claude/hooks/helpers.py" merge "<KIT>/templates/settings.template.json" "<W>/.claude/settings.json" --hook-dir '$CLAUDE_PROJECT_DIR/.claude/hooks' --py "<PY>"` (literal `$CLAUDE_PROJECT_DIR`: the folder may move or be cloned)
Adds three hooks (guard, auto_handoff, handoff_inject), deny rules once, re-run safe, keeps other settings. Mid-session rule reload is UNVERIFIED: tell the user to restart.
5. Token savers, last (failure: say so, go on). Plugins P = `DietrichGebert/ponytail`, `JuliusBrussee/caveman`, N = name after /: `claude plugin marketplace add P --scope project`; `claude plugin install N@N --scope project`. graphify: skip if `<PY> -m graphify --help` works; else `<PY> -m pip install graphifyy`, `<PY> -m graphify install --platform claude` (shared ~/.claude/skills; say so). Restart needed.
Edit ./.gitignore with the Write/Edit tools, never Bash. Fill or delete every placeholder. Prefix DECISIONS lines with `[topic]` (`[all]` if common); format: blueprint/process.md. Topic folders are NOT created here (skill `new-topic` does that on request).

## 5. Show a diff-style summary (max 15 lines)
`+ created`, `~ merged`, `= kept untouched`, plus .bak files.

## 6. Verify
Run helpers.py `verify "<W>"`, then `selftest "<W>"` (must print `hook alive: <name>` for guard.py, auto_handoff.py and handoff_inject.py), both as `<PY> "<W>/.claude/hooks/helpers.py"`, then the rest of checks/selfcheck.md. On problems: fix once, rerun. Never claim success without output.

## 7. Report (exact shape)
```
verified: <what you ran and saw, incl. the verify and hook alive lines>
unverified: <e.g. hook behaviour in a fresh session>
next: <one line, e.g. restart the session so the hooks load>
questions asked: N
```
Add "self-check only"; tell the user in 3 lines what changes (docs/CHEATSHEET_KO.md).
Ask once: "Commit now (workspaces need a first commit)? 1 yes (default)". On yes: `git add CLAUDE.md RULES.md DECISIONS.md .gitignore .claude`, then commit "bootstrap" with the identity check of skill `new-topic` step 4; never push. On no: say no workspace works until a commit exists.

## While bootstrapping
- No real secrets read or created; no push, deploy or send.
- Allowed commands: read files, write the listed files, run hooks/test_guard.py, `wc`, `ls`, `mkdir`, `cp`/`copy` (non-secret files, incl. the .bak backup), `rm` of .claude/.probe and .claude/hooks/payload.tmp only, `claude plugin marketplace add|install`, `pip install graphifyy`, `rmdir`, `git check-ignore`, `git rev-parse|init|add|commit|config user.email`, interpreter probe, helpers.py.
- With SECRETS.local.md present, search with the Grep tool (with a path), never `grep -r .` or `cat *`.
