# Process (profile: middle)
Use blueprint/* as guidance: write each file for THIS user's topics; never paste kit text blindly.

## Plan format (think/research/redesign, >2 files, or important work only)
```
Plan: <goal in one line>
1. <step>  2. <step>  3. <step>
Options: 1 <default> / 2 <alt> / 3 <alt>
Risks: <one line or none>
```
Wait for "1" or "ok". Ask one question per message (never a list of questions). Skip plans for small tasks: one file, a typo, a read-only question, a clearly stated action.

## Important work
Money, publishing, sending, >2 files, deploy, hard to undo: roles (planner, developer, tester, deployer) are mandatory only for >2 files, public text, money/data logic or pre-deploy; else act directly. A fresh second check (skill `double-check`) only for public text or money.
A second check lowers risk; it does not prove correctness. Tell the user to look at the real result.

## Report format
```
verified: <what, ran it, saw what>
unverified: <what, and how it could be checked>
changed: <files, one line each>
```
Simple change: one line per item. Never write "works" without a run.

## Handoff (Claude writes it; the user never has to ask)
One task = one session. When a task is finished, the topic changes or the user says bye/pause, run skill `handoff` (the Stop hook auto_handoff asks for it by itself after 3 or more file edits since the last handoff, so the user never has to ask) (writes .claude/handoff/<worktree>.md, main checkout = main, and one line per finished task into .claude/ledger/ of the main checkout, which every worktree shares):
done / in progress, key results, decisions, next steps with the exact next action, cautions.
<=1 page, current state only, no secrets. Say "handoff saved" in one line. A hook injects the handoff and the newest 20 ledger lines at the next session start. The ledger holds only what code cannot show (why, pitfalls, decisions, where, what is unfinished).

## DECISIONS.md
Only what the user said or chose ([user]) plus defaults the user accepted ([default]). Read at every session start. Do not reopen.
Things Claude did on its own (renamed, moved, deleted) go in the handoff file under "Claude did", never here. A needed choice is
a question to the user, not a decision.
Decision line: `- date - decision - reason [tag]`; may carry a `[topic]` prefix right after the dash (`- [topic] date - ...`). `[default]` only when the user's reply is in ACCEPTED_REPLIES
(.claude/hooks/helpers.py: ok, yes, y, empty, "your pick", and Korean acks such as 응, 네, 예, 그래, 좋아, ㅇㅇ, 오케이) AND the line names the
DEFAULT option. A typed number or the user's own words selects THAT option: record its meaning, tag `[user]`. Never name the
default when the user chose another option.
Asked/answered block (one line per question, all three fields):
`Q<n>: <short question> | reply: "<raw user text>" | chose: <option text> [default|user]`.
Unclear reply twice (e.g. "hmm"): apply option 1 and write Q<n>: <q> | reply: "hmm" | chose: option 1 applied, reply unclear [user]. This is the only case where [user] sits next to the default option; the user did not choose another option.
`helpers.py verify` checks fields and tags; whether `chose` matches the number is a tester comparison.
If a new instruction contradicts one: "This conflicts with <decision>. 1 keep old 2 change it", then update the file.
A new, evidence-backed problem is reported once, then dropped.

## Correction to rule
First correction: just act on it. When the user corrects the SAME thing a second time in one session, ask
`Save as a rule? 1 yes / 2 no` (not tracked across sessions). If yes, append `rule - reason - enforcement`
to CLAUDE.md. If a command pattern can enforce it, add it to guard_config.json `ask_patterns`.

## Memory rules
Save: user preferences, decisions, where things are, repeated corrections.
Do not save: secrets, anything visible in the files, temporary state, text already in CLAUDE.md or DECISIONS.md.
Prune stale entries.

## Agent cap (ON at start: 20 total, 8 per type)
Set in .claude/hooks/guard_config.json (`null` = off). If the user complains about too many agents, propose "Lower the limit? 1 yes (total 12, per type 6) 2 no", then edit that file.
