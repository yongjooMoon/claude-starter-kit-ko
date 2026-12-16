"""Stop hook: after real work, make Claude save the handoff and a ledger line itself (the user never has to ask).
Work = Edit/Write/NotebookEdit calls of the MAIN session newer than this worktree's handoff file; at least
`auto_handoff_min_edits` (guard_config.json, default 3). Then it blocks the stop ONCE; Claude runs skill `handoff` and
stops again. No loop: stop_hook_active ends it, and a fresh handoff file leaves no stale edits.
Off switch: env CLAUDE_AUTO_HANDOFF=0. Fail-open but visible: errors go to auto_handoff_err.log and one systemMessage.
Also: once per session, when the context passes `context_warn_tokens` (guard_config.json, default 150000; a judgment value, not an
official limit), a systemMessage after the answer recommends a new session. It never blocks."""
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


def context_tokens(transcript):
    """Prompt size of the last main-session assistant turn (input + cache read + cache write); 0 if unknown."""
    with open(transcript, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 400000))
        lines = f.read().decode("utf-8", errors="replace").splitlines()
    for ln in reversed(lines):
        if '"usage"' not in ln:
            continue
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        u = (e.get("message") or {}).get("usage")
        if e.get("type") == "assistant" and not e.get("isSidechain") and isinstance(u, dict):
            return sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    return 0


def context_notice(ev, tp):
    """One systemMessage per session once the context is long: long chats cost more per request, so suggest a new session."""
    limit = int(helpers.config(HERE).get("context_warn_tokens", 150000))
    n = context_tokens(tp)
    if n < limit:
        return None
    sid = "".join(c for c in str(ev.get("session_id") or os.path.basename(tp)) if c.isalnum() or c in "-_")[:80]
    mark = os.path.join(HERE, "state", "ctx_" + sid)
    if os.path.exists(mark):
        return None
    os.makedirs(os.path.dirname(mark), exist_ok=True)
    open(mark, "w").write(str(n))
    return {"systemMessage": (
        "Context is about %dk tokens. Every request re-reads it, so a long chat costs more. Open a new session for the next task "
        "(say 'handoff' first if work is unfinished). / 컨텍스트가 약 %dk 토큰입니다. 대화가 길수록 요청마다 비용이 커지니 다음 작업은 "
        "새 세션에서 하세요 (작업이 남았으면 먼저 'handoff'라고 말하세요)." % (n // 1000, n // 1000))}


def run(ev):
    tp = ev.get("transcript_path") or ""
    if ev.get("stop_hook_active") or os.environ.get("CLAUDE_AUTO_HANDOFF") == "0":
        return context_notice(ev, tp) if tp and os.path.exists(tp) else None
    if not tp or not os.path.exists(tp):
        return None
    proj = helpers.project_dir(ev.get("cwd"))
    path = os.path.join(proj, ".claude", "handoff", helpers.handoff_name(proj) + ".md")
    since = os.path.getmtime(path) if os.path.exists(path) else 0
    n = edits_since(tp, since)
    if n < int(helpers.config(HERE).get("auto_handoff_min_edits", 3)):
        return context_notice(ev, tp)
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
