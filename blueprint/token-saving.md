# Token saving

Every always-loaded file is paid for in every session. Keep them small.

## Size targets
- CLAUDE.md <= 1800 characters and <= 5632 bytes. handoff file <= 1 page. DECISIONS.md: one line each, prune old ones.
- Each agent file: ~10 lines. Each skill file: ~10-15 lines.
- Total always-loaded text (CLAUDE.md + anything it imports): aim for <= 6KB.

## Rules
1. Conditional detail goes in a separate file; CLAUDE.md keeps a one-line pointer saying when to read it.
2. State each rule once. Do not repeat rule text across CLAUDE.md, agents and skills; point instead.
3. Never read a whole folder or big file. Use grep, head, tail, or read a line range.
4. Do not read DECISIONS.md more than once per session (the handoff is injected at start).
5. Sub-agent prompts name exact files; reports are <=400 words.
6. Reuse an agent by message instead of spawning a new one (each spawn re-reads everything).
7. Dated logs and old results go to an archive file that is not auto-loaded.
8. When a task is done or the topic changes, run skill `handoff` and tell the user to open a new session. Same task, long chat: `/compact`. There is no token limit rule: the unit is the task.

## Measure
- `wc -c CLAUDE.md RULES.md DECISIONS.md .claude/agents/*.md .claude/skills/*/SKILL.md` (bytes; ~4 bytes per token for English).
- Over target: move detail out behind a pointer, delete duplicates, shorten examples.
