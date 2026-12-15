"""Generic PreToolUse guard: accident prevention, not a security boundary. Fails open (errors go to guard_err.log).
Reads the tool event as JSON on stdin; answers with a permissionDecision on stdout.
Rules:
  push  raw command text has the words `git` and `push` -> ask; plus a force form (--force*, --mirror, --prune,
        --delete, -d, -f or any short bundle with f/d, +ref, :ref) -> deny. Over-asks on `echo git push` (accepted).
  secrets  a Bash/PowerShell token or Read/Grep path/glob whose basename starts with SECRETS, or (any case) is secrets / secrets. / secrets_ / .env -> deny
        (names containing template/example/sample are exempt; ls/test/wc/git check-ignore/echo/printf/git commit may mention).
        Also readers (cat type gc more less head tail grep rg select-string sls) given `*`, `.`, `./*` or `./` (either slash) when the cwd holds such a file.
  locked  Edit/Write/NotebookEdit/MultiEdit on a file that has a `<file>.sha256` sibling (or is one) -> deny.
  agent spawn cap from guard_config.json (default 20 total / 8 per type; null = off); ask_patterns = regex list that asks.
NOT covered: locked files edited via Bash (sed -i, > file), $(ls), find -exec, xargs, `cat *.md`, variable-built names, quote splicing, writes into secrets files,
  Grep tool without a path (unverified).
  Lowercase names like secrets-prod.md or mysecrets.md are not matched.
"""
import sys, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SAFE_NAME = re.compile(r"template|example|sample", re.I)
SECRET_RE = re.compile(r"^(secrets([._]|$)|\.env)", re.I)
CANT_READ = {"ls", "test", "wc"}
MENTION = {"echo", "printf"}
READERS = {"cat", "type", "gc", "get-content", "more", "less", "head", "tail", "grep", "rg", "select-string", "sls"}
FORCE = re.compile(r"--force|--mirror|--prune|--delete|(?<![\w-])-[A-Za-z]*[fd][A-Za-z]*(?=[\s\"')]|$)|(?<=\s)\+\S|(?<=\s):\S")
REAL_PUSH = re.compile(r"\bgit\b[^;&|\n\"']*?\bpush\b", re.I)
SUBST =re.compile(r"\$\(|`")


def decide(kind, why):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": kind,
                                             "permissionDecisionReason": why}}))
    sys.exit(0)


def config():
    try:
        with open(os.path.join(HERE, "guard_config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def mask_seps(c):
    """Replace ; & | newline inside quotes with a space so quoted text is not split into segments."""
    out, q = [], None
    for ch in c:
        if q:
            if ch == q:
                q = None
            out.append(" " if ch in ";&|\n" else ch)
        else:
            if ch in "\"'":
                q = ch
            out.append(ch)
    return "".join(out)


def no_heredoc(c):
    """Drop heredoc bodies only when the command is cat/tee (text written to a file)."""
    def f(m):
        head = m.group(1).split()
        return m.group(1) + m.group(3) if head and head[0] in ("cat", "tee") else m.group(0)
    return re.sub(r"^([^\n]*?)<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?\n\s*\2\b", f, c, flags=re.S | re.M)


def is_secret_name(p):
    n = os.path.basename(p.replace("\\", "/"))
    return (n.startswith("SECRETS") or bool(SECRET_RE.match(n))) and not SAFE_NAME.search(n)


def has_secret_token(s):
    return any(is_secret_name(t) for t in re.findall(r"[^\s\"'`=,;:()<>|&]+", s))


def cwd_has_secret(cwd):
    try:
        return any(is_secret_name(n) for n in os.listdir(cwd or "."))
    except OSError:
        return False


def bash_rules(c, cwd, out):
    c = re.sub(r"`\r?\n", " ", c)
    c1 = no_heredoc(c)
    if re.search(r"\bgit\b", c1, re.I) and re.search(r"\bpush\b", c1, re.I):
        # real push = `git ... push` with no quote between; FORCE is checked only on the rest of that segment
        real = [m for m in REAL_PUSH.finditer(c1) if FORCE.search(re.match(r"[^;&|\n]*", c1[m.end():]).group(0))]
        if real:
            out.append(("deny", "No force, mirror, prune, delete or +/: refspec push."))
        else:
            out.append(("ask", "Command mentions git push. If you asked for a push in this message, approve."))
    for s in [x.strip() for x in re.split(r"[;&|\n]+", mask_seps(c1)) if x.strip()]:
        w = s.split()
        first = re.sub(r"\.exe$", "", os.path.basename(w[0].replace("\\", "/")).lower())
        has_sub = bool(SUBST.search(s))
        harmless = (first in CANT_READ or first in MENTION or (first == "git" and ("check-ignore" in w or "commit" in w))) \
            and not has_sub
        if not harmless and has_secret_token(s):
            out.append(("deny", "Secrets file: do not read or copy it. Say which key is missing instead."))
        args = [a for a in w[1:] if not a.startswith("-")]
        if first in READERS and args and args[-1].strip("\"'").replace("\\", "/") in ("*", ".", "./*", "./", "./.") and cwd_has_secret(cwd):
            out.append(("deny", "This folder holds a secrets file and the command would read everything in it."))
        bare = re.sub(r"\"[^\"]*\"|'[^']*'", '""', s).lower()
        for pat in config().get("ask_patterns") or []:
            if re.search(pat, bare):
                out.append(("ask", "Outward or irreversible action (matches '%s'): confirm with the user in this message." % pat))


def agent_cap(session, stype):
    cfg = config()
    total, per = cfg.get("agent_cap_total"), cfg.get("agent_cap_per_type")
    if total is None and per is None:
        return
    st = os.path.join(HERE, "state", "spawns_%s.json" % re.sub(r"[^\w-]", "", session or "x"))
    try:
        with open(st, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    n_all, n_type = sum(d.values()), d.get(stype, 0)
    # ponytail: lock-free read-modify-write; parallel spawns can undercount slightly, add a lock if exact caps matter
    if (total is not None and n_all >= int(total)) or (per is not None and n_type >= int(per)):
        decide("deny", "Agent cap reached (%d total, %d of type %s; caps %s/%s). List agents and reuse one by message, "
                       "or ask the user to raise guard_config.json." % (n_all, n_type, stype, total, per))
    d[stype] = n_type + 1
    os.makedirs(os.path.dirname(st), exist_ok=True)
    with open(st, "w", encoding="utf-8") as f:
        json.dump(d, f)


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    ev = json.load(sys.stdin)
    tool, inp = ev.get("tool_name", ""), ev.get("tool_input") or {}
    if tool in ("Bash", "PowerShell"):
        out = []
        bash_rules(inp.get("command", ""), ev.get("cwd"), out)
        for kind in ("deny", "ask"):
            for k, why in out:
                if k == kind:
                    decide(k, why)
    elif tool in ("Read", "Grep", "NotebookRead"):
        for key in ("file_path", "path", "notebook_path", "glob"):
            v = inp.get(key) or ""
            if v and is_secret_name(v):
                decide("deny", "Secrets file: do not read it. Say which key is missing instead.")
    elif tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        p = inp.get("file_path") or inp.get("notebook_path") or ""
        if p and not os.path.isabs(p):
            p = os.path.join(ev.get("cwd") or ".", p)
        if p and (p.endswith(".sha256") or os.path.exists(p + ".sha256")):
            decide("deny", "Hash-locked file (has a .sha256 sibling): do not edit it. Ask the user.")
    elif tool in ("Agent", "Task"):
        agent_cap(ev.get("session_id"), inp.get("subagent_type") or "general")


try:
    main()
except SystemExit:
    raise
except Exception as e:
    try:
        with open(os.path.join(HERE, "guard_err.log"), "a", encoding="utf-8") as f:
            f.write(repr(e) + "\n")
    except Exception:
        pass
