# {{PROJECT}}: {{PURPOSE}}
@RULES.md
## Hard stops
- Commit, push, deploy, send, publish, pay or delete only when I ask in that message; never force-push.
- No guessing. Reports start `verified: X (ran it, saw Y); unverified: Z`.
- Never print, copy or open ./SECRETS.local.md or .env files; say which key is missing.
- {{DOMAIN_RULE}}
## Working rules
- Read code before editing; one cause at a time; run existing tests; never weaken or delete a test.
- Use a skill when its description matches the task.
- Read ./DECISIONS.md at session start; flag once if I contradict it.
- Agents `planner`, `developer`, `reviewer`, `tester`, `deployer` (in that order) are mandatory ONLY for >2 files, public-facing text, money/data logic, or pre-deploy. Otherwise act directly; small edits yourself.
- Review: one fresh reviewer; a second (skill `double-check`) only for public text or money. Max 2 review rounds. Run the whole test suite once, at the end.
- Reviewer or tester FAIL: send the evidence to the planner, then developer, reviewer, tester again; max 3 rounds.
## Session hygiene
- One task = one session; the same task continues here (`/compact` if long). Task done or topic change: run skill `handoff` (handoff + one ledger line), tell me in one line to open a new session.
- Resume an agent only if it is small and the follow-up is the same narrow task.
- Read the injected ledger before searching code for earlier work.
- If graphify-out/GRAPH_REPORT.md exists, read it first.
## Topics
- When I name a topic X: read X/CLAUDE.md and X/RULES.md first, apply only that topic's rules, read no other topic folder. This is an instruction, not a block: nothing stops reading other folders. Unknown X: ask me to say "add topic X".
- "add topic X": skill `new-topic`, in the main project folder only.
