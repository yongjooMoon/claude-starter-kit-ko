"""Stop hook: after real work, make Claude save the handoff and a ledger line itself (the user never has to ask).
Work = Edit/Write/NotebookEdit calls of the MAIN session newer than this worktree's handoff file; at least
`auto_handoff_min_edits` (guard_config.json, default 3). Then it blocks the stop ONCE; Claude runs skill `handoff` and
stops again. No loop: stop_hook_active ends it, and a fresh handoff file leaves no stale edits.
Off switch: env CLAUDE_AUTO_HANDOFF=0. Fail-open but visible: errors go to auto_handoff_err.log and one systemMessage."""
import sys, json, os, time, calendar

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers

EDIT_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")
SKIP = ("/.claude/handoff/", "/.claude/ledger/", "/.claude/hooks/state/")


def edits_since(transcript, since):
    """Edit calls of the main session after `since` (epoch seconds), not counting the handoff and ledger files themselves."""
    seen = set()
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for ln in f:
            if '"tool_use"' not in ln:
                continue
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("type") != "assistant" or e.get("isSidechain"):
                continue
            ts = e.get("timestamp")
            try:
                t = calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) if ts else 0
            except (ValueError, TypeError):
                t = 0
            if t and t <= since:
                continue
            for c in (e.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in EDIT_TOOLS:
                    inp = c.get("input") or {}
                    p = str(inp.get("file_path") or inp.get("notebook_path") or "").replace("\\", "/").lower()
                    if not any(s in "/" + p for s in SKIP):
                        seen.add(c.get("id") or (c["name"], p, ln[:40]))
    return len(seen)


def run(ev):
    if ev.get("stop_hook_active") or os.environ.get("CLAUDE_AUTO_HANDOFF") == "0":
        return None
    tp = ev.get("transcript_path") or ""
    if not tp or not os.path.exists(tp):
        return None
    proj = helpers.project_dir(ev.get("cwd"))
    path = os.path.join(proj, ".claude", "handoff", helpers.handoff_name(proj) + ".md")
    since = os.path.getmtime(path) if os.path.exists(path) else 0
    n = edits_since(tp, since)
    if n < int(helpers.config(HERE).get("auto_handoff_min_edits", 3)):
        return None
    return {"decision": "block", "reason": (
        "Auto-handoff (hook; the user did not ask): %d file edits since the last handoff. Before you stop, run skill `handoff` "
        "(it saves the handoff file and one ledger line per finished task). Then say in ONE line, in the user's language, that it is saved. "
        "Do not start new work." % n)}


if __name__ == "__main__":
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        out = run(json.load(sys.stdin))
        if out:
            print(json.dumps(out))
    except Exception as e:
        try:
            open(os.path.join(HERE, "auto_handoff_err.log"), "a", encoding="utf-8").write(repr(e) + "\n")
        except Exception:
            pass
        print(json.dumps({"systemMessage": "auto_handoff hook failed (%r); automatic handoff is off. See auto_handoff_err.log." % e}))
