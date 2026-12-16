"""Tiny helpers used by the bootstrap and tests. Use absolute paths in the CLI.
CLI: helpers.py probe
       prints the first working interpreter command (python, python3, py -3); exit 1 if none
     helpers.py merge TEMPLATE SETTINGS --hook-dir DIR --py PY
       merges the template into SETTINGS (created if absent; back it up first): {{PY}} and {{HOOK_DIR}} in each hook
       command are replaced, deny rules added, deduped on the command string (an existing entry's matcher gains the
       template tokens), everything else kept; PY must be a bare command (a path with spaces exits 1)
     helpers.py capcheck FILE            -> checks the CLAUDE.md size caps
     helpers.py checktemplate TEMPLATE   -> kit-side check of settings.template.json
     helpers.py gitstate W               -> 'repo' (git top level equals W) or 'no repo here'
     helpers.py verify W                 -> one line per problem (exit 1) or one OK line (exit 0)
     helpers.py handoffname W            -> 'main' or the lowercase worktree folder name (.git is a file)
     helpers.py ledgeradd W TEXT         -> adds one finished-work entry file under the MAIN checkout's .claude/ledger/ (prints its path)
     helpers.py selftest W               -> runs each hook once, prints 'hook alive: <name>' per hook (exit 1 if any dead)
"""
import copy, fnmatch, json, os, re, subprocess, sys

MAX_CHARS, MAX_BYTES = 1800, 5632


def probe_interpreter(candidates, runner):
    """First candidate whose `<cmd> -c "print(1)"` prints exactly 1 (rejects the Windows Store stub)."""
    for cand in candidates:
        try:
            if runner(cand.split() + ["-c", "print(1)"]).strip() == "1":
                return cand
        except Exception:
            continue
    return None


def merge_settings(existing, template, py, hook_dir):
    """Add the template hooks and deny rules to existing settings; dedupe on the hook command string per event."""
    out = copy.deepcopy(existing)
    for event, entries in template.get("hooks", {}).items():
        pre = out.setdefault("hooks", {}).setdefault(event, [])
        have = {h.get("command") for e in pre for h in e.get("hooks", [])}
        for entry in entries:
            e = copy.deepcopy(entry)
            for h in e.get("hooks", []):
                h["command"] = h["command"].replace("{{PY}}", py).replace("{{HOOK_DIR}}", hook_dir)
            cmds = [h["command"] for h in e.get("hooks", [])]
            if not any(c in have for c in cmds):
                pre.append(e)
                have.update(cmds)
                continue
            # hook already present: widen its matcher to the union (e.g. an older install gains PowerShell)
            for old in pre:
                if any(h.get("command") in cmds for h in old.get("hooks", [])):
                    if old.get("matcher") in (None, "", "*"):
                        continue
                    toks = [t for t in (old.get("matcher") or "").split("|") if t]
                    toks += [t for t in (entry.get("matcher") or "").split("|") if t and t not in toks]
                    old["matcher"] = "|".join(toks)
    deny = out.setdefault("permissions", {}).setdefault("deny", [])
    deny.extend(d for d in template.get("permissions", {}).get("deny", []) if d not in deny)
    return out


def check_claude_md(text):
    """(ok, chars, bytes): both caps must hold."""
    n, b = len(text), len(text.encode("utf-8"))
    return n <= MAX_CHARS and b <= MAX_BYTES, n, b


def deny_matches(template, name):
    """True if any Read(...) deny glob in the template matches this bare file name."""
    for d in template.get("permissions", {}).get("deny", []):
        if d.startswith("Read(") and fnmatch.fnmatchcase(name, d[5:-1].split("/")[-1]):
            return True
    return False


REQUIRED = ["CLAUDE.md", "RULES.md", "DECISIONS.md", ".gitignore", ".claude/CLAUDE.md", ".claude/settings.json",
            ".claude/hooks/guard.py", ".claude/hooks/helpers.py", ".claude/hooks/guard_config.json",
            ".claude/hooks/test_guard.py", ".claude/hooks/handoff_inject.py", ".claude/hooks/auto_handoff.py", ".claude/skills/double-check/SKILL.md", ".claude/skills/handoff/SKILL.md",
            ".claude/skills/fact-check/SKILL.md", ".claude/skills/new-topic/SKILL.md"]


# The ONE list of replies that only accept the default option (process.md refers to it).
ACCEPTED_REPLIES = {"", "ok", "yes", "y", "your pick", "응", "네", "예", "그래", "좋아", "ㅇㅇ",
                    "오케이"}
QLINE = re.compile(r'^Q\d+:\s*([^|\s][^|]*?)\s*\|\s*reply:\s*"(.*)"\s*\|\s*chose:\s*(.+?)\s*\[(default|user)\]$')


def reply_is_accepted(raw):
    return raw.strip().lower().rstrip(".!~ ") in ACCEPTED_REPLIES


def _norm(p):
    p = os.path.normpath(os.path.realpath(p.strip()))
    return p.lower() if os.name == "nt" else p


def git_state(w):
    """'repo' only if git's top level equals w; a folder inside a parent repo (or no git) is 'no repo here'."""
    try:
        top = subprocess.run(["git", "-C", w, "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        return "repo" if top.returncode == 0 and _norm(top.stdout) == _norm(w) else "no repo here"
    except Exception:
        return "no repo here"


def _read(w, rel):
    try:
        return open(os.path.join(w, rel), encoding="utf-8-sig").read()
    except OSError:
        return ""


def verify(w):
    """List of problems found in a generated work folder (empty list = OK)."""
    bad = ["missing file: " + r for r in REQUIRED if not os.path.exists(os.path.join(w, r))]
    agents = os.path.join(w, ".claude", "agents")
    if not (os.path.isdir(agents) and any(f.endswith(".md") for f in os.listdir(agents))):
        bad.append("missing file: .claude/agents/<role>.md (none)")
    md = _read(w, "CLAUDE.md")
    for kind, name in re.findall(r"\b(skill|agent):?\s+`([\w-]+)`", md, re.I):
        rel = ".claude/skills/%s/SKILL.md" % name if kind.lower() == "skill" else ".claude/agents/%s.md" % name
        if not os.path.exists(os.path.join(w, rel)):
            bad.append("CLAUDE.md names %s `%s` but %s does not exist" % (kind, name, rel))
    if md and not check_claude_md(md)[0]:
        bad.append("CLAUDE.md over caps (%d chars, %d bytes)" % check_claude_md(md)[1:])
    if re.search(r"^language:\s*(?:\{\{.*)?$", _read(w, "RULES.md"), re.M) or "language:" not in _read(w, "RULES.md"):
        bad.append("RULES.md needs a filled `language:` line")
    if sum(len(_read(w, f).encode("utf-8")) for f in ("CLAUDE.md", "RULES.md", ".claude/CLAUDE.md")) > 9216:
        bad.append("always-loaded files (CLAUDE.md, RULES.md, .claude/CLAUDE.md) exceed 9 KB")
    for f in ("CLAUDE.md", "RULES.md", "DECISIONS.md"):
        t = _read(w, f)
        if re.search(r"\bEXAMPLE\b", t) or re.search(r"\{\{[^}]*\}\}", t):
            bad.append("%s still has an EXAMPLE or {{placeholder}}" % f)
    for line in _read(w, "DECISIONS.md").splitlines():
        if re.match(r"\s*[-*]\s", line) and not re.search(r"\[(default|user)\]$", line):
            bad.append("DECISIONS line without [default] or [user] tag: " + line.strip()[:60])
        if re.match(r"\s*[-*]\s+(?:\[[^\]]+\]\s+)?(?:\S+\s+-\s+)?(renamed|moved|deleted)\b", line, re.I):
            bad.append("DECISIONS holds a Claude action (belongs in the handoff file): " + line.strip()[:60])
        if re.match(r"\s*Q\d+:", line):
            m = QLINE.match(line.strip())
            if not m:
                bad.append("Q line needs question, reply: \"raw\", chose: text and a tag: " + line.strip()[:60])
            elif (reply_is_accepted(m.group(2)) and m.group(4) != "default") or (not reply_is_accepted(m.group(2)) and m.group(4) != "user"):
                bad.append("Q line tag does not match the raw reply: " + line.strip()[:60])
    if os.path.exists(os.path.join(w, ".gitignore")) and not secrets_ignored(w):
        bad.append(".gitignore does not ignore SECRETS.local.md")
    return bad, git_state(w)


def secrets_ignored(w, name="SECRETS.local.md"):
    """Ask git when it can answer (exit 0 or 1); otherwise read .gitignore (BOM, leading '/', globs tolerated)."""
    try:
        rc = subprocess.run(["git", "-C", w, "check-ignore", "-q", name], capture_output=True, timeout=20).returncode
        if rc in (0, 1):
            return rc == 0
    except Exception:
        pass
    try:
        lines = open(os.path.join(w, ".gitignore"), encoding="utf-8-sig").read().splitlines()
    except OSError:
        return False
    return any(p and not p.startswith(("#", "!")) and fnmatch.fnmatchcase(name, p.lstrip("/")) for p in (l.strip() for l in lines))


def probe_write(w, writer):
    """Probe step: writer(path) writes <w>/.claude/.probe. On denial remove the .claude folder only if we created it."""
    d, made = os.path.join(w, ".claude"), False
    if not os.path.isdir(d):
        os.makedirs(d)
        made = True
    p = os.path.join(d, ".probe")
    try:
        writer(p)
        os.remove(p)
        return True
    except Exception:
        if os.path.exists(p):
            os.remove(p)
        if made and not os.listdir(d):
            os.rmdir(d)
        return False


def config(hook_dir):
    try:
        with open(os.path.join(hook_dir, "guard_config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def project_dir(cwd):
    """Git top level of cwd (a linked worktree's own folder), else CLAUDE_PROJECT_DIR, else cwd."""
    cwd = cwd or os.environ.get("CLAUDE_PROJECT_DIR") or "."
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return cwd


def handoff_name(proj):
    """'main' for a normal checkout; the lowercase folder name when .git is a FILE (linked worktree)."""
    if os.path.isfile(os.path.join(proj, ".git")):
        return re.sub(r"[^\w.-]", "-", os.path.basename(os.path.normpath(proj)).lower())
    return "main"


def ledger_dir(proj):
    """.claude/ledger of the MAIN checkout (git common dir's parent), so every worktree reads and writes the same folder."""
    try:
        if not os.path.isfile(os.path.join(proj, ".git")):  # only a linked worktree redirects; a parent repo (e.g. the home folder) must not capture it
            return os.path.join(proj, ".claude", "ledger")
        r = subprocess.run(["git", "-C", proj, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=20)
        c = r.stdout.strip()
        if r.returncode == 0 and c and os.path.basename(os.path.normpath(c)) == ".git":
            proj = os.path.dirname(os.path.normpath(c))
    except Exception:
        pass
    return os.path.join(proj, ".claude", "ledger")


_LAST_NS = [0]


def ledger_add(proj, text):
    """One new file per entry (name = time + worktree), never edited. A shared append file lost about 20% of lines in a test with 6 writers."""
    import time
    d = ledger_dir(proj)
    os.makedirs(d, exist_ok=True)
    name = handoff_name(proj)
    line = "%s [%s] %s\n" % (time.strftime("%Y-%m-%d"), name, " ".join(text.split())[:400])
    ns = max(time.time_ns(), _LAST_NS[0] + 1)  # one clock read, strictly rising inside a process (the Windows clock is coarse and not always monotonic)
    _LAST_NS[0] = ns
    stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(ns // 10**9))
    for k in range(1000):  # another process in the same tick gets a counter instead of colliding
        p = os.path.join(d, "%s-%d-%d-%03d-%s.md" % (stamp, ns, os.getpid(), k, name))
        try:
            with open(p, "x", encoding="utf-8") as f:
                f.write(line)
            break
        except FileExistsError:
            continue
    return p


def ledger_tail(proj, n=20, cap=4000):
    """Newest n entries (oldest first), at most cap characters; '' if none."""
    d = ledger_dir(proj)
    fs = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith(".md"))[-n:]
    out = "".join(open(os.path.join(d, f), encoding="utf-8-sig").read()[:420].rstrip("\n") + "\n" for f in fs)
    return out[-cap:]


def selftest(w):
    """Run each hook once on a synthetic event; returns {name: True/False}. Cleans its own state files."""
    h, py, res = os.path.join(w, ".claude", "hooks"), sys.executable, {}

    def call(script, ev):
        r = subprocess.run([py, os.path.join(h, script)], input=json.dumps(ev), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=30, env=dict(os.environ, CLAUDE_AUTO_UPDATE="0"))
        return r.stdout
    res["guard.py"] = '"deny"' in call("guard.py", {"tool_name": "Bash", "tool_input": {"command": "git push --force"}, "cwd": w})
    res["auto_handoff.py"] = subprocess.run([py, os.path.join(h, "auto_handoff.py")], input=json.dumps({"cwd": w}), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30).returncode == 0
    proj = project_dir(w)  # the hook resolves the same way (git top level of cwd)
    hd = os.path.join(proj, ".claude", "handoff")
    f = os.path.join(hd, handoff_name(proj) + ".md")
    made_dir, made = not os.path.isdir(hd), not os.path.exists(f)
    if made:
        os.makedirs(hd, exist_ok=True)
        open(f, "w", encoding="utf-8").write("# selftest - probe\n")
    res["handoff_inject.py"] = "selftest" in call("handoff_inject.py", {"cwd": w}) or not made
    if made:
        os.remove(f)
    if made_dir:
        os.rmdir(hd)
    return res


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout


def _opt(a, name):
    return a[a.index(name) + 1]


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["probe"]:
        r = probe_interpreter(["python", "python3", "py -3"], _run)
        print(r or "")
        sys.exit(0 if r else 1)
    if a[:1] == ["merge"] and len(a) == 7:
        tpl_path, set_path = a[1], a[2]
        py = _opt(a, "--py")
        if " " in py and re.search(r"[\"'/\\]", py):
            # a quoted or spaced exe path at the start of a PowerShell command does not run without `&`
            sys.exit("error: --py must be a bare command (python, python3, py -3), not a path with spaces: " + py)
        hdir = _opt(a, "--hook-dir").replace("\\", "/").rstrip("/")
        try:
            cur = json.load(open(set_path, encoding="utf-8"))
        except FileNotFoundError:
            cur = {}
        res = merge_settings(cur, json.load(open(tpl_path, encoding="utf-8")), py, hdir)
        os.makedirs(os.path.dirname(os.path.abspath(set_path)), exist_ok=True)
        json.dump(res, open(set_path, "w", encoding="utf-8"), indent=2)
        print("merged; hooks in: " + hdir)
        sys.exit(0)
    if a[:1] == ["gitstate"] and len(a) == 2:
        print(git_state(a[1]))
        sys.exit(0)
    if a[:1] == ["handoffname"] and len(a) == 2:
        print(handoff_name(project_dir(a[1])))
        sys.exit(0)
    if a[:1] == ["ledgeradd"] and len(a) == 3:
        print(ledger_add(project_dir(a[1]), a[2]))
        sys.exit(0)
    if a[:1] == ["selftest"] and len(a) == 2:
        r = selftest(a[1])
        for k, v in r.items():
            print(("hook alive: " if v else "hook DEAD: ") + k)
        sys.exit(0 if all(r.values()) else 1)
    if a[:1] == ["verify"] and len(a) == 2:
        problems, state = verify(a[1])
        print("\n".join(problems) if problems else "OK: %d files present, caps hold, no placeholders, git: %s" % (len(REQUIRED), state))
        sys.exit(1 if problems else 0)
    if a[:1] == ["capcheck"] and len(a) == 2:
        ok, n, b = check_claude_md(open(a[1], encoding="utf-8").read())
        print("%s chars=%d bytes=%d (caps %d/%d)" % ("OK" if ok else "OVER", n, b, MAX_CHARS, MAX_BYTES))
        sys.exit(0 if ok else 1)
    if a[:1] == ["checktemplate"] and len(a) == 2:
        txt = open(a[1], encoding="utf-8").read()
        tpl = json.loads(txt)
        ok = "{{PY}}" in txt and "{{HOOK_DIR}}" in txt and "SessionStart" in txt and "Stop" in txt and not deny_matches(tpl, "TEMPLATE_secrets.md")
        print("template OK" if ok else "template BAD")
        sys.exit(0 if ok else 1)
    sys.exit("usage: see module docstring")
