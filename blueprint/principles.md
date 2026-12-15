# Absolute rules template

Every rule in the generated CLAUDE.md is one line: `rule - reason - enforcement`.
Enforcement: hook (automatic), deny-list (settings.json), or manual (Claude's duty).
Fewer rules means more get followed.

## Universal rules (all ON from the start)
| Rule | Reason | Enforcement |
|---|---|---|
| Ask before every irreversible or outward action (send, publish, deploy, pay, delete, account change); ask again in each message | A past "yes" must not carry over; mistakes reach real people | hook (ask) + manual |
| Commit and push only when the user asks in that message | Surprises in shared history | hook (ask on push) |
| Never force-push | Destroys others' work | hook (deny) + deny-list |
| Secrets live only in ./SECRETS.local.md (git-ignored); never print or copy them; do not open that file | Leaks are permanent | hook (common paths) + deny-list + gitignore |
| Do not guess; label anything not run or checked "unverified" | Wrong facts stated as true | manual |
| Reports start `verified: X (ran it, saw Y); unverified: Z` | User must know what was really checked | manual |
| Test or demo data never reaches real people or accounts | A fixture reaching a real person | manual |
| Published or sent text must match what is true | Claims that cannot be backed | manual |
| Read a file before editing; fix one cause at a time; edit in place, no parallel copies | Blind edits break things | manual |
| If the user says "you did not do it / did not verify" and it is true, admit it at once and do it | Trust | manual |
| Do not reopen settled decisions (DECISIONS.md); if a new instruction contradicts one, flag once and ask | Forgetting or contradicting agreed things | manual |

## Adding a domain rule (from pick-turn 2 or a later correction)
1. Take the user's words, e.g. "never email customers without asking".
2. Write one line: `<rule> - <the user's reason or the incident, one clause> - <hook|deny-list|manual>`.
3. If a command pattern can enforce it, add a regex to hooks/guard_config.json `ask_patterns`
   (e.g. `deploy`, `publish`, `send-mail`) instead of relying on memory. Keep patterns narrow and specific;
   never broad words like `rm` or `del` (they block the cleanup steps BOOTSTRAP allows).
4. Append it to CLAUDE.md "Hard stops". If CLAUDE.md would pass 1800 characters or 5632 bytes, move older detail to its own file
   and leave a one-line pointer.

## Hook limits
The hook prevents accidents; it is not a security boundary. Common accident paths are blocked, not all.
Not covered: `$(...)`, find -exec, xargs, `cat *.md`, variable-built names, quote splicing, writes into secrets files,
Grep tool without a path (result unverified). Any `git`+`push` text asks; force forms are denied.
The settings deny glob `Read(**/.env*)` also blocks `.env.example` (globs cannot exclude); the hook exempts template/example/sample names.

## Never
- Do not invent rules the user did not ask for and no evidence supports.
- Do not delete or weaken existing rules while merging.
