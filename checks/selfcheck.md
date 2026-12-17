# Self-check (run after generation; show the output of each). PY = the interpreter found in BOOTSTRAP step 1.

## Kit-side (run in the kit folder; the copied test file does not read kit files)
- `<PY> payload/.claude/hooks/helpers.py checktemplate templates/settings.template.json` prints "template OK".
- `<PY> payload/.claude/hooks/test_guard.py` prints "N/N passed".

## Work folder
1. `<PY> .claude/hooks/helpers.py verify "<W>"` prints one OK line (exit 0). It checks that every generated file exists (skills double-check, handoff, fact-check, new-topic included; REQUIRED in helpers.py),
   CLAUDE.md names only skills/agents that exist and is within caps (<=1800 chars AND <=5632 bytes), no EXAMPLE or {{placeholder}}
   is left, every DECISIONS line carries [default] or [user], RULES.md has a filled `language:` line, always-loaded files total <=9 KB, and .gitignore ignores SECRETS.local.md (git check-ignore when git exists, else a pattern check). Never open the secrets file.
   Folders made by an older kit fail verify with 'missing file: RULES.md' or a missing hook. Fix: re-run the bootstrap; step 4 merges and backs up.
2. `<PY> .claude/hooks/test_guard.py` prints "N/N passed" (kit-file checks print SKIP there; that is expected). `wc -c` on agents and skills.
3. settings.json parses (`<PY> -c "import json;json.load(open('.claude/settings.json'))"`), has no `{{`, each of the three hook
   commands (guard, auto_handoff, handoff_inject) appears exactly once, and each names `$CLAUDE_PROJECT_DIR/.claude/hooks/<script>`, which exists under <W> (verified: a hook with a missing absolute path blocks every Bash call).
4. `.claude/hooks/*_err.log` do not exist or are empty. `helpers.py selftest "<W>"` prints `hook alive:` for all three hooks.
5. Live hook test (the payload goes in a file because the hook would block a command that spells it out): write
   `.claude/hooks/payload.tmp` with the Write tool containing
   `{"tool_name":"Bash","tool_input":{"command":"git push -f"}}`, run `<PY> .claude/hooks/guard.py < .claude/hooks/payload.tmp`;
   the output must contain `"permissionDecision": "deny"`. Then delete payload.tmp.
6. Git summary only: `<PY> .claude/hooks/helpers.py gitstate "<W>"` (`repo` or `no repo here`; it never gates the .gitignore
   check above). The secrets file has no real values; no secret value appears anywhere.
7. `.bak-*` copies exist for every merged file; nothing else was deleted.

Report each item as verified (with the output seen) or unverified.
This is self-verification only: the hook has not been seen firing inside a fresh session. Tell the user to restart
the session. Whether new deny rules reload mid-session is UNVERIFIED.
Note: once SECRETS.local.md exists, search the work folder with the Grep tool (with a path), not `grep -r .`.

## Tester steps (UNVERIFIED until run)
- Grep without a path: in a folder holding a dummy secrets file, call the Grep tool with no path. Is the file searched? Result unverified.
- Path form: does a hook command using `$CLAUDE_PROJECT_DIR` or a relative path work from a subdirectory? In a scratch copy set the
  command to `<PY> "$CLAUDE_PROJECT_DIR/.claude/hooks/probe.py"` (probe.py appends sys.argv and os.getcwd() to probe.log),
  restart, run `cd sub && ls`, read probe.log. Line present with a correct path: works. Otherwise keep the absolute path.
