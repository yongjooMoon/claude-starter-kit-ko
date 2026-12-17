"""Run: python test_guard.py  (plain python, no pytest). Needs only guard.py and helpers.py next to it.
Checks that read kit files (templates/, blueprint/, BOOTSTRAP.md) print SKIP when the kit root is absent (installed copy)."""
import json, os, shutil, subprocess, sys, tempfile, time, types

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers

TMP = tempfile.mkdtemp()
shutil.copy(os.path.join(HERE, "guard.py"), TMP)
WITH = tempfile.mkdtemp()   # cwd holding a dummy secrets file
open(os.path.join(WITH, "SECRETS.local.md"), "w").close()
WITHOUT = tempfile.mkdtemp()


class Skip(Exception):
    pass


def run(event, cfg=None):
    with open(os.path.join(TMP, "guard_config.json"), "w") as f:
        json.dump(cfg or {}, f)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, os.path.join(TMP, "guard.py")], input=json.dumps(event),
                       capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else "allow"


def bash(c, cwd=None):
    return {"tool_name": "Bash", "tool_input": {"command": c}, "cwd": cwd or WITHOUT}


def ps(c, cwd=None):
    return {"tool_name": "PowerShell", "tool_input": {"command": c}, "cwd": cwd or WITHOUT}


def agent(sess, t="reviewer"):
    return {"tool_name": "Agent", "session_id": sess, "tool_input": {"subagent_type": t}}


def expect(cmds, want, cfg=None, cwd=None):
    bad = [(c, g) for c, g in ((c, run(bash(c, cwd), cfg)) for c in cmds) if g != want]
    assert not bad, "want %s, got %s" % (want, bad)


def kit_root():
    d = HERE
    for _ in range(4):
        if os.path.exists(os.path.join(d, "BOOTSTRAP.md")):
            return d
        d = os.path.dirname(d)
    raise Skip("not inside the kit")


def kit_file(*p):
    f = os.path.join(kit_root(), *p)
    if not os.path.exists(f):
        raise Skip(f)
    return f


def test_push_global_opts_deny_force():
    expect(["git -C /a push -f", "git -c x=1 push --force", "git --no-pager push -f", "git push origin +main",
            "git push --delete origin b", "git push -fu origin main", "git push --force-with-lease",
            "git --git-dir=/a/.git push -f", "git push origin main && git push -f"], "deny")


def test_push_plain_ask():
    expect(["git push origin main", "git -C /a push", "cd x && git -C /a push origin main",
            "git add . && git push", "git push -u origin main"], "ask")


def test_push_wrappers_ask():
    expect(["(git push)", 'bash -c "git push origin main"', "GIT_TRACE=1 git push", "env X=1 git push"], "ask")
    expect(["(git push -f)", 'bash -c "git push -f origin main"', "GIT_TRACE=1 git push -f"], "deny")


def test_push_force_variants():
    expect(["git push origin :main", "git push --mirror", "git push --prune", "git push --force=x", "git push -fu",
            "git push +main", "git push -d origin b"], "deny")


def test_push_deny_beats_ask():
    expect(["git push origin main && cat .env"], "deny")


def test_commit_message_plus_token_not_denied():
    expect(['git commit -m "add push button +1 vote"', 'git commit -m "push :now"', "git commit -m 'push +x'"], "ask")
    expect(['git commit -m "x" && git push +main', 'git commit -m "push" && git push origin main -f'], "deny")


def test_ask_text():
    r = subprocess.run([sys.executable, os.path.join(TMP, "guard.py")], input=json.dumps(bash("git commit -m 'push'")),
                       capture_output=True, text=True, encoding="utf-8")
    assert "Command mentions git push" in r.stdout, r.stdout


def test_secret_bash_deny():
    expect(["cat .env", "cat .env.local", "python -c \"open('SECRETS.local.md')\"", "cat SECRETS.md",
            "cat SECRETS.local.md", "type .\\SECRETS.local.md", 'Get-Content "C:/w/SECRETS.local.md"',
            "grep KEY SECRETS.local.md", "echo hi; cat ./SECRETS.local.md", "ls $(cat SECRETS.local.md)",
            "python - <<EOF\nopen('SECRETS.local.md')\nEOF"], "deny")


def test_envrc_deny():
    expect(["cat .envrc"], "deny")


def test_policy_file_allow():
    expect(["cat docs/secrets-policy.md", "cat process.env.txt"], "allow")


def test_glob_read_deny():
    expect(["cat *", "grep -r KEY .", "grep -rn x .", "rg KEY .", "head -5 *", "cat -n *"], "deny", cwd=WITH)
    expect(["cat *", "grep -r KEY .", "rg KEY ."], "allow", cwd=WITHOUT)
    expect(["cat notes.md", "ls *"], "allow", cwd=WITH)


def test_secret_grep_glob_deny():
    for ev in ({"tool_name": "Grep", "tool_input": {"glob": "SECRETS*", "pattern": "k"}},
               {"tool_name": "Grep", "tool_input": {"path": "SECRETS.local.md", "pattern": "k"}},
               {"tool_name": "Read", "tool_input": {"file_path": "C:/w/SECRETS.local.md"}},
               {"tool_name": "Read", "tool_input": {"file_path": "C:/w/.env"}}):
        assert run(ev) == "deny", ev


def test_secret_safe():
    expect(["git check-ignore SECRETS.local.md", "ls", "wc -c CLAUDE.md", "echo see SECRETS.local.md",
            "git commit -m 'cat SECRETS.local.md'", 'git commit -m "x; cat SECRETS.local.md"',
            "echo SECRETS.local.md >> .gitignore", "cat <<EOF\ncat SECRETS.local.md\nEOF", "grep -r foo *.md",
            "node -e \"process.env.HOME\"", "cat templates/TEMPLATE_secrets.md", "cat .env.example"], "allow")


def test_template_not_denied():
    expect(["cat templates/TEMPLATE_secrets.md"], "allow")
    assert run({"tool_name": "Read", "tool_input": {"file_path": "kit/templates/TEMPLATE_secrets.md"}}) == "allow"
    tpl = json.load(open(kit_file("templates", "settings.template.json"), encoding="utf-8"))
    assert not helpers.deny_matches(tpl, "TEMPLATE_secrets.md")
    assert helpers.deny_matches(tpl, "SECRETS.local.md") and helpers.deny_matches(tpl, ".env.local")


def test_no_false_positive():
    # Changed in round 2: the push rule is one word scan, so any text holding `git` and `push` now asks
    # (echo, commit message, `git stash push`, `git log --grep=push`). Accepted over-asking; no push words stays allow.
    expect(["git status", "git log --oneline -f", "git commit -m 'fix'", "cat <<EOF\ngit push --force\nEOF"], "allow")
    expect(['echo "run git push later"', "git stash push -m x", "git log --grep=push"], "ask")
    assert run({"tool_name": "Read", "tool_input": {"file_path": "C:/w/notes.md"}}) == "allow"


def test_ask_patterns():
    expect(["deploy.sh prod"], "allow")
    expect(["./deploy.sh prod"], "ask", {"ask_patterns": ["deploy"]})
    expect(["echo 'deploy'"], "allow", {"ask_patterns": ["deploy"]})


def test_agent_caps():
    off = [run(agent("s1"), {}) for _ in range(20)]
    tot = [run(agent("s2", "t%d" % i), {"agent_cap_total": 3}) for i in range(5)]
    per = [run(agent("s3"), {"agent_cap_per_type": 2}) for _ in range(4)]
    assert set(off) == {"allow"}
    assert tot == ["allow"] * 3 + ["deny"] * 2
    assert per == ["allow", "allow", "deny", "deny"]
    assert run(agent("s3", "planner"), {"agent_cap_per_type": 2}) == "allow"


def test_interpreter_probe():
    stub = "Python was not found; run without arguments to install from the Microsoft Store"
    runner = lambda cmd: stub if cmd[0] == "python" else ("1\n" if cmd[:2] == ["py", "-3"] else "")
    assert helpers.probe_interpreter(["python", "python3", "py -3"], runner) == "py -3"
    assert helpers.probe_interpreter(["python"], lambda c: stub) is None

    def boom(c):
        raise FileNotFoundError
    assert helpers.probe_interpreter(["python3"], boom) is None


def test_failopen_logs():
    r = subprocess.run([sys.executable, os.path.join(TMP, "guard.py")], input="not json", capture_output=True, text=True)
    assert r.returncode == 0 and not r.stdout.strip()
    assert os.path.exists(os.path.join(TMP, "guard_err.log"))
    assert run({"tool_name": "Bash", "tool_input": None}) == "allow"


EXTRA = []


def make_w(**over):
    """Minimal fixture of a fully generated work folder; over={relpath: text or None(delete)} adjusts it."""
    w = tempfile.mkdtemp()
    EXTRA.append(w)
    files = {r: "x\n" for r in helpers.REQUIRED}
    files.update({"CLAUDE.md": "# P\n- Plan, then skill `double-check`.\n- agent `reviewer`\n",
                  "RULES.md": "# RULES\nlanguage: English\n", ".gitignore": "SECRETS*\n.env*\n",
                  "DECISIONS.md": "# DECISIONS\n- 2026-01-01 - use A - simple [default]\n- 2026-01-02 - use B - my call [user]\n",
                  ".claude/agents/reviewer.md": "---\nname: reviewer\n---\n"})
    files.update(over)
    for rel, txt in files.items():
        if txt is None:
            continue
        p = os.path.join(w, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(txt)
    return w


def test_verify_ok_full_build():
    w = make_w()
    bad, state = helpers.verify(w)
    assert bad == [] and state == "no repo here", bad
    r = subprocess.run([sys.executable, os.path.join(HERE, "helpers.py"), "verify", w], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("OK"), r.stdout


def test_verify_missing_file():
    w = make_w(**{".claude/settings.json": None, ".claude/skills/handoff/SKILL.md": None})
    r = subprocess.run([sys.executable, os.path.join(HERE, "helpers.py"), "verify", w], capture_output=True, text=True)
    assert r.returncode == 1 and "settings.json" in r.stdout and "handoff" in r.stdout, r.stdout


def test_verify_dangling_ref():
    bad, _ = helpers.verify(make_w(**{"CLAUDE.md": "- skill `ghost` and agent `nobody`\n"}))
    assert any("`ghost`" in b for b in bad) and any("`nobody`" in b for b in bad), bad


def test_verify_placeholders():
    for f, t in (("RULES.md", "language: English\n{{fill}}\n"), ("DECISIONS.md", "- EXAMPLE: a - b [user]\n"),
                 ("CLAUDE.md", "# P {{name}}\n")):
        bad, _ = helpers.verify(make_w(**{f: t}))
        assert any(f in b and "placeholder" in b for b in bad), (f, bad)


def test_verify_caps():
    bad, _ = helpers.verify(make_w(**{"CLAUDE.md": "a" * 1801}))
    assert any("over caps" in b for b in bad), bad


def test_decisions_tags():
    bad, _ = helpers.verify(make_w(**{"DECISIONS.md": "- 2026-01-01 - use A - simple\n- 2026-01-02 - B - c [maybe]\n"}))
    assert sum("tag" in b for b in bad) == 2, bad
    with open(kit_file("blueprint", "process.md"), encoding="utf-8") as f:
        assert "[default]" in f.read()
    t = open(kit_file("payload", "DECISIONS.md"), encoding="utf-8").read()
    assert "EXAMPLE" not in t and not [l for l in t.splitlines() if l.startswith("- ")]


def test_handoff_skill_format():
    t = open(os.path.join(HERE, "..", "skills", "handoff", "SKILL.md"), encoding="utf-8").read() \
        if os.path.exists(os.path.join(HERE, "..", "skills", "handoff", "SKILL.md")) else open(kit_file("payload", ".claude", "skills", "handoff", "SKILL.md"), encoding="utf-8").read()
    assert "# <name> - <one-line topic>" in t and ".claude/handoff/<name>.md" in t


def test_git_state():
    if not shutil.which("git"):
        raise Skip("git not installed")
    parent = tempfile.mkdtemp()
    EXTRA.append(parent)
    inner = os.path.join(parent, "inner")
    os.makedirs(inner)
    own = os.path.join(parent, "own")
    os.makedirs(own)
    for d in (parent, own):
        subprocess.run(["git", "init", "-q", d], capture_output=True, check=True)
    assert helpers.git_state(parent) == "repo"
    assert helpers.git_state(own) == "repo"
    assert helpers.git_state(inner) == "no repo here"
    assert helpers.git_state(os.path.join(parent, "missing")) == "no repo here"
    assert helpers.git_state(WITHOUT) == "no repo here"
    bad, state = helpers.verify(make_w())
    assert state == "no repo here"


def test_gitignore_in_parent_repo():
    if not shutil.which("git"):
        raise Skip("git not installed")
    parent = tempfile.mkdtemp()
    EXTRA.append(parent)
    sub = os.path.join(parent, "sub")
    os.makedirs(sub)
    subprocess.run(["git", "init", "-q", parent], capture_output=True, check=True)
    for text, want in (("SECRETS*\n", True), ("*.local.md\n", True), ("OTHER\n", False)):
        open(os.path.join(sub, ".gitignore"), "w").write(text)
        assert helpers.secrets_ignored(sub) is want, text


def _no_git():
    def boom(*a, **k):
        raise FileNotFoundError("git")
    return types.SimpleNamespace(run=boom)


def _with_gitignore(text):
    w = tempfile.mkdtemp()
    EXTRA.append(w)
    open(os.path.join(w, ".gitignore"), "w", encoding="utf-8", newline="").write(text)
    return w


def test_gitignore_no_git():
    real, helpers.subprocess = helpers.subprocess, _no_git()
    try:
        assert helpers.secrets_ignored(_with_gitignore("SECRETS*\n"))
        assert not helpers.secrets_ignored(_with_gitignore("OTHER\n"))
        assert not helpers.secrets_ignored(tempfile.mkdtemp())
    finally:
        helpers.subprocess = real


def test_gitignore_variants():
    real, helpers.subprocess = helpers.subprocess, _no_git()
    try:
        for ok in ("SECRETS*", "/SECRETS*", "*.local.md", "SECRETS.local.md", "﻿SECRETS*", "# c\r\nSECRETS*\r\n.env*"):
            assert helpers.secrets_ignored(_with_gitignore(ok)), ok
        for no in ("# SECRETS*", "!SECRETS*", "secrets-policy.md", "*.txt", ""):
            assert not helpers.secrets_ignored(_with_gitignore(no)), no
    finally:
        helpers.subprocess = real


def test_decisions_bullets():
    ok = "- a - b [default]\n* a - b [user]\n  - a - b [user]\n"
    assert helpers.verify(make_w(**{"DECISIONS.md": ok}))[0] == []
    for line in ("* a - b", "  - a - b", "- a - b [user] ", "- a - b [default] x"):
        bad, _ = helpers.verify(make_w(**{"DECISIONS.md": line + "\n"}))
        assert any("tag" in b for b in bad), line


def test_ref_case_insensitive():
    bad, _ = helpers.verify(make_w(**{"CLAUDE.md": "- Skill `ghost1`, Agent: `ghost2`, SKILL: `double-check`\n"}))
    assert any("`ghost1`" in b for b in bad) and any("`ghost2`" in b for b in bad), bad
    assert not any("double-check" in b for b in bad), bad


def test_example_word_boundary():
    assert helpers.verify(make_w(**{"DECISIONS.md": "- EXAMPLES of x - y [user]\n"}))[0] == []
    bad, _ = helpers.verify(make_w(**{"DECISIONS.md": "- EXAMPLE: x - y [user]\n"}))
    assert any("placeholder" in b for b in bad), bad


def test_probe_cleanup():
    def denied(p):
        raise PermissionError(p)
    w = tempfile.mkdtemp()
    EXTRA.append(w)
    assert helpers.probe_write(w, denied) is False and not os.path.exists(os.path.join(w, ".claude"))
    assert helpers.probe_write(w, lambda p: open(p, "w").close()) is True
    assert os.path.isdir(os.path.join(w, ".claude")) and not os.listdir(os.path.join(w, ".claude"))
    assert helpers.probe_write(w, denied) is False and os.path.isdir(os.path.join(w, ".claude"))  # not created by probe: kept


def test_payload_tmp_allowed():
    assert "payload.tmp" in open(kit_file("BOOTSTRAP.md"), encoding="utf-8").read()
    expect(["rm .claude/hooks/payload.tmp"], "allow")


def test_no_orca():
    kit_file("docs")
    word = "or" + "ca"
    root = kit_root()
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            if n == "test_guard.py" or n.endswith(".pyc"):
                continue
            if n in ("ORCA_GUIDE_KO.pdf", "ORCA_GUIDE_KO.md", "CLAUDE_GUIDE_KO.md") and os.path.basename(d) == "docs":
                continue  # owner decision 2026-12-10: the Korean guide may name the app
            t = open(os.path.join(d, n), encoding="utf-8", errors="replace").read().lower()
            assert word not in t, os.path.join(d, n)


def test_one_question_rule_present():
    for rel, phrase in (("blueprint/process.md", "one question per message"), ("START_HERE.md", "one question per message"),
                        ("BOOTSTRAP.md", "one question per message"), ("docs/CHEATSHEET_KO.md", "한 번에 하나씩")):
        assert phrase in open(kit_file(*rel.split("/")), encoding="utf-8").read(), rel


def _q(line):
    return helpers.verify(make_w(**{"DECISIONS.md": line + "\n"}))[0]


def test_tag_default_set():
    assert _q('Q1: scope? | reply: "응" | chose: all [default]') == []
    assert _q('Q1: scope? | reply: "ok" | chose: all [default]') == []
    assert _q('Q1: scope? | reply: "" | chose: all [default]') == []
    assert any("tag" in b for b in _q('Q1: scope? | reply: "ok" | chose: all [user]'))
    assert any("tag" in b for b in _q('Q1: scope? | reply: "1" | chose: all [default]'))
    assert _q('Q1: scope? | reply: "2" | chose: some [user]') == []
    assert _q('Q1: scope? | reply: "do it my way" | chose: mine [user]') == []


def test_qa_block_fields():
    for line in ('Q1: scope? | chose: all [user]', 'Q1: scope? | reply: "2" [user]', 'Q1: scope? | reply: "2" | chose: some',
                 'Q1: | reply: "2" | chose: some [user]'):
        assert _q(line) != [], line


def test_decisions_no_claude_actions():
    for line in ("- renamed .claude to .claude.old - tidy [user]", "- 2026-01-01 - moved x - y [default]",
                 "- Deleted the stray file - y [user]"):
        assert any("Claude action" in b for b in _q(line)), line
    assert _q("- 2026-01-01 - use A - renamed later is fine [user]") == []


def test_decisions_topic_prefix_claude_action():
    assert any("Claude action" in b for b in _q("- [blog] 2026-12-05 - deleted old draft [default]"))


def test_probe_sentence_single():
    t = open(kit_file("BOOTSTRAP.md"), encoding="utf-8").read()
    assert "exactly one sentence" in t and "no list" in t


def test_headless_note():
    t = open(kit_file("BOOTSTRAP.md"), encoding="utf-8").read()
    assert "headless acceptEdits" in t and "untested" in t


def test_settings_merge_idempotent():
    tpl = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "{{PY}} x"}]}]},
           "permissions": {"deny": ["Bash(sudo *)", "Read(**/SECRETS*)"]}}
    cur = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "other"}]}]},
           "permissions": {"deny": ["Bash(sudo *)"], "allow": ["Read"]}}
    cmd = 'python x'
    once = helpers.merge_settings(cur, tpl, "python", "/p")
    assert once == helpers.merge_settings(once, tpl, "python", "/p")
    assert once["model"] == "x" and once["permissions"]["allow"] == ["Read"]
    assert sum(h["command"] == cmd for e in once["hooks"]["PreToolUse"] for h in e["hooks"]) == 1
    assert len(once["hooks"]["PreToolUse"]) == 2 and once["permissions"]["deny"].count("Bash(sudo *)") == 1
    assert helpers.merge_settings({}, tpl, "python", "/p")["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == cmd


def test_powershell_rules():
    for c in ("Get-Content SECRETS.local.md", "gc .\\.env", "Select-String k SECRETS.local.md", "git push --force"):
        assert run(ps(c)) == "deny", c
    assert run(ps("sls x *", WITH)) == "deny"
    assert run(ps("git push")) == run(bash("git push")) == "ask"
    assert run(ps("Get-Content README.md")) == "allow"


def test_settings_merge_widens_matcher():
    tpl = json.load(open(kit_file("templates", "settings.template.json"), encoding="utf-8"))
    cmd = 'python "/p/guard.py"'
    cur = {"hooks": {"PreToolUse": [{"matcher": "Bash|Read|Grep|NotebookRead|Agent|Task",
                                     "hooks": [{"type": "command", "command": cmd}]}]}}
    once = helpers.merge_settings(cur, tpl, "python", "/p")
    m = once["hooks"]["PreToolUse"][0]["matcher"].split("|")
    assert "PowerShell" in m and "Write" in m and len(m) == len(set(m)) and len(once["hooks"]["PreToolUse"]) == 1, m
    assert set(once["hooks"]) == {"PreToolUse", "Stop", "SessionStart"}
    assert helpers.merge_settings(once, tpl, "python", "/p") == once
    assert "PowerShell(git push --force *)" in once["permissions"]["deny"]


def test_merge_rejects_spaced_py_path():
    d = tempfile.mkdtemp()
    EXTRA.append(d)
    tp = os.path.join(d, "t.json")
    json.dump({"hooks": {"PreToolUse": []}}, open(tp, "w"))
    base = [sys.executable, os.path.join(HERE, "helpers.py"), "merge", tp, os.path.join(d, "s.json"), "--hook-dir", d, "--py"]
    assert subprocess.run(base + ['"C:/Program Files/Python/python.exe"'], capture_output=True).returncode != 0
    assert subprocess.run(base + ["py -3"], capture_output=True).returncode == 0


def test_round2_case_glob_backtick():
    assert run(bash("cat secrets.local.md")) == "deny"
    for c in ("cat Secrets.Local.md", "cat secrets.json", "cat .ENV.local"):
        assert run(bash(c)) == "deny", c
    assert run(ps("Get-Content secrets.local.md")) == "deny"
    assert run({"tool_name": "Read", "tool_input": {"file_path": "C:/w/secrets.local.md"}}) == "deny"
    assert run(bash("cat secrets_template.md")) == "allow"
    assert run(ps("Get-Content .\\*", WITH)) == "deny"
    assert run(bash("cat ./*", WITH)) == "deny"
    assert run(bash("cat ./*", WITHOUT)) == "allow"
    assert run(ps("git push origin main `\n --force")) == "deny"


def test_merge_keeps_catchall_matcher():
    cmd = 'python "/p/guard.py"'
    tpl = {"hooks": {"PreToolUse": [{"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": '{{PY}} "{{HOOK_DIR}}/guard.py"'}]}]}}
    for m in ("", "*", None):
        e = {"hooks": [{"type": "command", "command": cmd}]}
        if m is not None:
            e["matcher"] = m
        out = helpers.merge_settings({"hooks": {"PreToolUse": [e]}}, tpl, "python", "/p")
        assert out["hooks"]["PreToolUse"][0].get("matcher") == m, m


def test_merge_py_path_without_space():
    d = tempfile.mkdtemp()
    EXTRA.append(d)
    tp, sp = os.path.join(d, "t.json"), os.path.join(d, "s.json")
    json.dump({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "{{PY}} x"}]}]}}, open(tp, "w"))
    base = [sys.executable, os.path.join(HERE, "helpers.py"), "merge", tp, sp, "--hook-dir", d, "--py"]
    assert subprocess.run(base + ["C:/Python312/python.exe"], capture_output=True).returncode == 0
    assert "C:/Python312/python.exe" in json.load(open(sp))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert subprocess.run(base + ['"C:/Program Files/Python/python.exe"'], capture_output=True).returncode != 0


def test_claude_md_caps():
    assert helpers.check_claude_md("a" * 1800)[0]
    assert not helpers.check_claude_md("a" * 1801)[0]
    assert helpers.check_claude_md("\uac00" * 1800)[0]          # 5400 bytes
    assert not helpers.check_claude_md("\U0001F600" * 1500)[0]  # 1500 chars but 6000 bytes


def test_skill_pointer_line():
    txt = open(kit_file("payload", "CLAUDE.md"), encoding="utf-8").read()
    assert "Use a skill when its description matches the task." in txt


def test_runs_standalone():
    if os.environ.get("GUARD_TEST_NESTED"):
        raise Skip("nested run")
    d = tempfile.mkdtemp()
    for n in ("guard.py", "helpers.py", "test_guard.py", "guard_config.json", "handoff_inject.py", "auto_handoff.py"):
        if os.path.exists(os.path.join(HERE, n)):
            shutil.copy(os.path.join(HERE, n), d)
    env = dict(os.environ, GUARD_TEST_NESTED="1", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, os.path.join(d, "test_guard.py")], capture_output=True, text=True, env=env, cwd=d)
    shutil.rmtree(d, ignore_errors=True)
    assert r.returncode == 0 and " passed" in r.stdout.splitlines()[-1], r.stdout[-300:] + r.stderr[-300:]


def _git(*a, cwd):
    subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), capture_output=True, check=True)


def test_guard_default_config():
    c = json.load(open(os.path.join(HERE, "guard_config.json"), encoding="utf-8"))
    assert c["agent_cap_total"] == 20 and c["agent_cap_per_type"] == 8 and c["context_warn_tokens"] == 150000
    assert [run(agent("c1"), c) for _ in range(9)] == ["allow"] * 8 + ["deny"]
    assert [run(agent("c2", "t%d" % i), c) for i in range(21)] == ["allow"] * 20 + ["deny"]


def test_locked_file_deny():
    d = tempfile.mkdtemp()
    EXTRA.append(d)
    open(os.path.join(d, "PREREG_a.md"), "w").close()
    open(os.path.join(d, "PREREG_a.md.sha256"), "w").close()
    open(os.path.join(d, "free.md"), "w").close()
    for tool in ("Edit", "Write", "MultiEdit"):
        assert run({"tool_name": tool, "cwd": d, "tool_input": {"file_path": "PREREG_a.md"}}) == "deny", tool
    assert run({"tool_name": "Edit", "cwd": d, "tool_input": {"file_path": os.path.join(d, "PREREG_a.md.sha256")}}) == "deny"
    assert run({"tool_name": "Edit", "cwd": d, "tool_input": {"file_path": os.path.join(d, "free.md")}}) == "allow"
    assert run({"tool_name": "Write", "cwd": d, "tool_input": {"file_path": "new.md"}}) == "allow"


def test_handoff_path_main_and_worktree():
    if not shutil.which("git"):
        raise Skip("git not installed")
    base = tempfile.mkdtemp()
    EXTRA.append(base)
    main = os.path.join(base, "Proj")
    os.makedirs(main)
    subprocess.run(["git", "init", "-q", main], capture_output=True, check=True)
    open(os.path.join(main, "a.txt"), "w").close()
    _git("add", ".", cwd=main)
    _git("commit", "-q", "-m", "c", cwd=main)
    wt = os.path.join(base, "Feature-X")
    _git("worktree", "add", "-q", wt, "-b", "fx", cwd=main)
    sub = os.path.join(wt, "sub")
    os.makedirs(sub)
    assert helpers.handoff_name(helpers.project_dir(main)) == "main"
    assert helpers.handoff_name(helpers.project_dir(wt)) == "feature-x"
    assert helpers.handoff_name(helpers.project_dir(sub)) == "feature-x"
    assert helpers.handoff_name(WITHOUT) == "main"
    # injection: own file wins; missing file lists the others' titles
    sys.path.insert(0, HERE)
    import handoff_inject
    os.makedirs(os.path.join(main, ".claude", "handoff"))
    open(os.path.join(main, ".claude", "handoff", "main.md"), "w").write("# main - topic A\nNext: do A\n")
    assert "Next: do A" in handoff_inject.build(main)
    assert handoff_inject.build(sub) is None
    os.makedirs(os.path.join(wt, ".claude", "handoff"))
    shutil.copy(os.path.join(main, ".claude", "handoff", "main.md"), os.path.join(wt, ".claude", "handoff", "main.md"))
    out = handoff_inject.build(wt)
    assert "No handoff for this worktree (feature-x)" in out and "main.md: # main - topic A" in out, out
    open(os.path.join(wt, ".claude", "handoff", "feature-x.md"), "w").write("# feature-x - B\nNext: do B\n")
    assert "Next: do B" in handoff_inject.build(wt)


def test_ledger_shared_across_worktrees_and_concurrent():
    import handoff_inject
    d = tempfile.mkdtemp()
    EXTRA.append(d)
    main = os.path.join(d, "main")
    os.makedirs(main)
    _git("init", "-q", cwd=main)
    _git("commit", "-q", "--allow-empty", "-m", "i", cwd=main)
    wt = os.path.join(d, "wt-a")
    _git("worktree", "add", "-q", wt, "-b", "a", cwd=main)
    assert os.path.normcase(helpers.ledger_dir(wt)) == os.path.normcase(os.path.join(main, ".claude", "ledger"))
    assert os.path.normcase(helpers.ledger_dir(main)) == os.path.normcase(helpers.ledger_dir(wt))
    p1 = helpers.ledger_add(wt, "combo box added   to search"+chr(10)+"screen; why: filter by region")
    p2 = helpers.ledger_add(main, "orders api paging")
    assert os.path.dirname(p1) == os.path.dirname(p2) and p1 != p2, (p1, p2)
    t = helpers.ledger_tail(main)
    assert "[wt-a] combo box added to search screen" in t and "[main] orders api paging" in t, t
    for i in range(30):
        helpers.ledger_add(main, "e%d" % i)
    lines = helpers.ledger_tail(wt).splitlines()
    assert len(lines) == 20 and lines[-1].endswith("e29"), lines[-3:]
    out = handoff_inject.build(wt)                       # ledger is injected even with no handoff file
    assert out and "Finished-work ledger" in out and "e29" in out, out
    nogit = os.path.join(d, "plain")
    os.makedirs(nogit)
    assert os.path.normcase(helpers.ledger_dir(nogit)) == os.path.normcase(os.path.join(nogit, ".claude", "ledger"))
    # six processes writing at once lose nothing (a shared append file lost about 20% in a manual test)
    code = "import sys; sys.path.insert(0, sys.argv[1]); import helpers; [helpers.ledger_add(sys.argv[2], 'p%s-%d' % (sys.argv[3], i)) for i in range(40)]"
    ps = [subprocess.Popen([sys.executable, "-c", code, HERE, wt if k % 2 else main, str(k)]) for k in range(6)]
    assert all([p.wait() == 0 for p in ps]), "writer process failed"
    assert len(os.listdir(helpers.ledger_dir(main))) == 2 + 30 + 240, len(os.listdir(helpers.ledger_dir(main)))


def test_context_notice_once_per_session():
    import auto_handoff, tempfile
    d = tempfile.mkdtemp()
    tp = os.path.join(d, "t.jsonl")
    def line(tok, side=False):
        return json.dumps({"type": "assistant", "isSidechain": side, "message": {"usage": {"input_tokens": 10, "cache_read_input_tokens": tok, "cache_creation_input_tokens": 5}}}) + "\n"
    open(tp, "w").write(line(1000) + line(900000, side=True))
    ev = {"transcript_path": tp, "session_id": "ctxtest-" + os.path.basename(d), "cwd": d}
    assert auto_handoff.context_tokens(tp) == 1015 and auto_handoff.context_notice(ev, tp) is None   # short; subagent turn ignored
    open(tp, "a").write(line(200000))
    out = auto_handoff.context_notice(ev, tp)
    assert out and "200k" in out["systemMessage"] and auto_handoff.context_notice(ev, tp) is None     # warns once only
    os.remove(os.path.join(HERE, "state", "ctx_" + ev["session_id"]))


def test_graphify_cli_version_parse():
    import handoff_inject
    assert handoff_inject._first_ver("graphify 0.9.130\n  warning: x 1.2\n") =="0.9.130" and handoff_inject._first_ver("") is None


def test_merge_keeps_project_dir_variable():
    tpl = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "{{PY}} \"{{HOOK_DIR}}/x.py\""}]}]}}
    out = helpers.merge_settings({}, tpl, "python", "$CLAUDE_PROJECT_DIR/.claude/hooks")
    assert out["hooks"]["Stop"][0]["hooks"][0]["command"] == 'python "$CLAUDE_PROJECT_DIR/.claude/hooks/x.py"'


def test_updates_off_switch():
    import handoff_inject
    os.environ["CLAUDE_AUTO_UPDATE"] = "0"
    try:
        assert handoff_inject.updates() == []
    finally:
        del os.environ["CLAUDE_AUTO_UPDATE"]


def test_auto_handoff_blocks_once_after_work():
    import auto_handoff
    d = tempfile.mkdtemp()
    EXTRA.append(d)
    os.makedirs(os.path.join(d, ".claude", "hooks"))
    shutil.copy(os.path.join(HERE, "guard_config.json"), os.path.join(d, ".claude", "hooks"))
    _git("init", "-q", cwd=d)
    now = time.time() - 500
    tp = os.path.join(d, "t.jsonl")

    def write(calls, side=False):
        with open(tp, "w", encoding="utf-8") as f:
            for i, (name, fp, t) in enumerate(calls):
                f.write(json.dumps({"type": "assistant", "isSidechain": side, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t)),
                                    "message": {"content": [{"type": "tool_use", "id": "i%d" % i, "name": name, "input": {"file_path": fp}}]}}) + "\n")
    ev = {"cwd": d, "transcript_path": tp}
    write([("Edit", "a.py", now + 1), ("Write", "b.py", now + 2)])
    assert auto_handoff.run(ev) is None                              # 2 edits < default 3
    write([("Edit", "a.py", now + 1), ("Write", "b.py", now + 2), ("Edit", "c.py", now + 3)])
    out = auto_handoff.run(ev)
    assert out and out["decision"] == "block" and "skill `handoff`" in out["reason"] and "3 file edits" in out["reason"], out
    assert auto_handoff.run(dict(ev, stop_hook_active=True)) is None  # never twice in a row
    write([("Edit", "a.py", now + 1)] * 5, side=True)
    assert auto_handoff.run(ev) is None                              # subagent edits do not count
    write([("Edit", ".claude/handoff/main.md", now + 1), ("Write", ".claude/ledger/x.md", now + 2), ("Edit", "a.py", now + 3)])
    assert auto_handoff.run(ev) is None                              # handoff and ledger writes do not count
    write([("Edit", "a.py", now + 1), ("Write", "b.py", now + 2), ("Edit", "c.py", now + 3)])
    hp = os.path.join(d, ".claude", "handoff", "main.md")
    os.makedirs(os.path.dirname(hp), exist_ok=True)
    open(hp, "w").write("# main - t\n")
    assert auto_handoff.run(ev) is None                              # handoff newer than the edits
    os.utime(hp, (now - 50, now - 50))
    assert auto_handoff.run(ev) is not None                          # older handoff: stale again
    os.environ["CLAUDE_AUTO_HANDOFF"] = "0"
    try:
        assert auto_handoff.run(ev) is None
    finally:
        del os.environ["CLAUDE_AUTO_HANDOFF"]
    r = subprocess.run([sys.executable, os.path.join(HERE, "auto_handoff.py")], input="not json", capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert r.returncode == 0 and "systemMessage" in r.stdout        # bad input is visible, not a crash
    if os.path.exists(os.path.join(HERE, "auto_handoff_err.log")):
        os.remove(os.path.join(HERE, "auto_handoff_err.log"))


def test_selftest_all_hooks_alive():
    w = tempfile.mkdtemp()
    EXTRA.append(w)
    hd = os.path.join(w, ".claude", "hooks")
    os.makedirs(hd)
    for n in ("guard.py", "helpers.py", "handoff_inject.py", "auto_handoff.py", "guard_config.json"):
        shutil.copy(os.path.join(HERE, n), hd)
    assert helpers.selftest(w) == {"guard.py": True, "auto_handoff.py": True, "handoff_inject.py": True}


def test_payload_sizes():
    root = os.path.join(kit_root(), "payload")
    sz = lambda *p: os.path.getsize(os.path.join(root, *p))
    md = open(os.path.join(root, "CLAUDE.md"), encoding="utf-8").read()
    assert helpers.check_claude_md(md)[0]
    assert sz("CLAUDE.md") + sz("RULES.md") + sz(".claude", "CLAUDE.md") <= 9216
    assert sz("RULES.md") < 2600 and sz(".claude", "CLAUDE.md") < 1300
    assert not os.path.exists(os.path.join(root, "HANDOFF.md"))


tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
passed = 0
for n, f in tests:
    try:
        f()
        passed += 1
        print("PASS " + n)
    except Skip as e:
        passed += 1
        print("SKIP %s (%s)" % (n, e))
    except Exception as e:
        print("FAIL %s: %s" % (n, repr(e)[:300]))
for d in [TMP, WITH, WITHOUT] + EXTRA:
    shutil.rmtree(d, ignore_errors=True)
print("%d/%d passed" % (passed, len(tests)))
sys.exit(0 if passed == len(tests) else 1)
