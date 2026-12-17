#!/usr/bin/env python3
"""Claude Code PreToolUse hook for the Bash tool: ask before a shell command writes to a protected file, pushes with
git, or (optional) runs something that is not read-only on a remote host over ssh.

Why: permission rules such as `Edit(//**/*.tex)` in `permissions.ask` are made for the Edit and Write tools. The
docs say shell redirects, `tee` targets and recognized file commands such as `sed` are checked against Edit allow and
deny rules, not that ask rules apply to them; so no rule makes Claude ask before in-place edits (`sed -i`), `mv`,
`rm`, `cp` onto a file or script writes (`python -c "open(..., 'w')"`). A written rule like "never edit the
manuscript through Bash" in CLAUDE.md is not enforced, and `Bash(git push *)` misses `git -C dir push`. This hook answers "ask" for such commands, so the normal
permission prompt appears, also in auto mode.

Heuristic on purpose: a false positive costs one click, a miss is what you have without the hook. On an internal
error it stays silent (exit 0) and appends the error to ~/.claude/hooks/guard_bash.log. The ssh check fails closed:
a remote command it can't parse asks.

Configure the CONFIG block below. Standard library only; runs with Python 3.6 or newer.
Test: python3 -I test_guard_bash.py (from this folder).
"""
import json
import os
import re
import sys
import time

# ----------------------------------------------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------------------------------------------
# File extensions whose files are edited only with Edit/Write (a Bash write asks), e.g. ("tex",). Empty by default:
# every extension listed here costs a prompt for each shell write to such a file.
PROTECTED_EXT = ()
# Exact file names (any folder) that are protected as well, e.g. ("train.py",) for a script running jobs depend on.
PROTECTED_NAMES = ()
# Ask before any `git ... push`.
GUARD_GIT_PUSH = True
# Hosts reached by `ssh <host> '<command>'` whose commands are checked against READONLY_REMOTE. Empty = ssh check off.
# With hosts listed: a read-only command stays silent, anything else asks; ssh to any other host, interactive ssh,
# scp, rsync and sftp ask too.
REMOTE_HOSTS = ()
# Optional regex for paths where generated output may overwrite a protected file without asking, but only if nothing
# can be lost: the file is new, or git tracks it with no uncommitted changes. Example: r"/results/[^/]+\.md$".
# None = off.
SAFE_OVERWRITE_RE = None
# Programs that only read. Flag limits for sed, find, screen, crontab, top, awk and ulimit are checked below.
READONLY_REMOTE = set("""
grep egrep fgrep zgrep tail head cat tac zcat cut tr echo printf sleep date ps pgrep ls wc sort uniq nproc uptime
nvidia-smi free df du hostname whoami id uname stat file which readlink realpath basename dirname diff lscpu
test [ true false : awk gawk sed find top screen crontab ulimit cd paste seq squeue sinfo sacct qstat
""".split())
# ----------------------------------------------------------------------------------------------------------------

PATH_RE = REDIRECT_RE = FD_REDIRECT_RE = None


def configure(ext=None, names=None):
    """(Re)build the path patterns from PROTECTED_EXT and PROTECTED_NAMES (or the given values)."""
    global PROTECTED_EXT, PROTECTED_NAMES, PATH_RE, REDIRECT_RE, FD_REDIRECT_RE
    if ext is not None:
        PROTECTED_EXT = tuple(ext)
    if names is not None:
        PROTECTED_NAMES = tuple(names)
    never = r"(?!x)x"  # matches nothing, for an empty list
    name_alt = "|".join(re.escape(n) for n in PROTECTED_NAMES) or never
    ext_alt = "|".join(re.escape(e) for e in PROTECTED_EXT) or never
    # A path token that ends in a protected extension or is a protected file name (optionally quoted). A name must
    # be the whole last path component: train.py and src/train.py match, old_train.py does not.
    path = (r"""['"]?([^\s'";|&<>()]*\.(?:%s)|(?<![^\s'"=<>|;&(])(?:[^\s'";|&<>()]*/)?(?:%s))['"]?"""
            r"""(?=$|[\s;|&)'"])""") % (ext_alt, name_alt)
    PATH_RE = re.compile(path)
    # > f.tex, >> f.tex, >| f.tex, &> f.tex, &>> f.tex, >& f.tex (not 2>&1, not <)
    REDIRECT_RE = re.compile(r"(?:(?<![0-9&<])(?:>>?|>\|)|&>>?|>&)\s*" + path)
    FD_REDIRECT_RE = re.compile(r"\b[0-9]>>?\s*" + path)              # 1> f.tex


configure()

# git, then its global options (-C dir, -c key=value, --git-dir=..., -p), then the subcommand push
PUSH_RE = re.compile(r"\bgit(?:\s+(?:-[Cc]\s+\S+|--[a-z-]+(?:=\S+)?|-[a-zA-Z]))*\s+push\b")
TEE_RE = re.compile(r"\btee\b((?:\s+-[a-zA-Z-]+)*)((?:\s+[^\s;|&]+)+)")
INPLACE_RE = re.compile(r"\b(?:sed|perl|gawk|awk)\b[^;|&\n]*?\s-(?:[a-zA-Z]*i\b|-in-place)")
PY_WRITE_RE = re.compile(r"""open\([^)]*['"](?:w|a|r\+|wb|ab|w\+|a\+)['"]|\.write_text\(|\.write_bytes\(|"""
                         r"""shutil\.(?:copy|move|rmtree)|os\.(?:remove|unlink|rename|replace|truncate)\(|"""
                         r"""\.unlink\(|\.rename\(""")
# Commands that run the next word as a program, with their options that take a value.
WRAPPER_OPTS = {
    "sudo": set("-u -g -h -p -C -D -r -t -U -T".split()), "doas": set(["-u"]), "env": set(["-u", "-C"]),
    "nohup": set(), "nice": set(["-n"]), "ionice": set("-c -n -p".split()), "timeout": set(["-s", "-k"]),
    "stdbuf": set("-i -o -e".split()), "exec": set(["-a"]), "command": set(), "time": set(["-o", "-f"]),
    "setsid": set(), "xargs": set("-I -n -P -d -E -L -s -a".split()), "builtin": set(),
}
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
GIT_GLOBAL_WITH_ARG = set(["-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"])


def strip_wrappers(words):
    """Drop leading VAR=value words and wrapper commands (sudo -u x, timeout 10, nice -n 5, env A=b, xargs -I{})."""
    i = 0
    while i < len(words):
        w = words[i]
        if ASSIGN_RE.match(w):
            i += 1
            continue
        prog = os.path.basename(w)
        if prog not in WRAPPER_OPTS:
            break
        i += 1
        while i < len(words) and (words[i].startswith("-") or (prog == "env" and ASSIGN_RE.match(words[i]))):
            opt = words[i]
            i += 2 if (opt in WRAPPER_OPTS[prog] and "=" not in opt) else 1
        if prog == "timeout" and i < len(words):
            i += 1  # the duration
    return words[i:]


def git_subcommand(args):
    """(subcommand, its args) after git's global options, e.g. ['-C', 'r', 'checkout', 'x'] -> ('checkout', ['x'])."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_GLOBAL_WITH_ARG else 1
    return (args[i], args[i + 1:]) if i < len(args) else ("", [])


# Split a command line into simple commands: at && || ; | newline, a single & (background, not 2>&1 or &>), ( and ).
SEGMENT_SPLIT = re.compile(r"\s*(?:&&|\|\||;|\||\n|(?<![>&0-9])&(?![>&])|\(|\))\s*")
# Shell words that start a compound command; the command after them is what runs.
KEYWORDS = set("if then else elif do while until { ! time".split())
REDIR_WORD_RE = re.compile(r"^(?:[0-9]*(?:>>?|>\||<|>&|<&)|&>>?)(.*)$")


def plain_args(args):
    """Arguments without redirects (2>/dev/null, > out, <in), so args[-1] is the real last argument."""
    out, i = [], 0
    while i < len(args):
        m = REDIR_WORD_RE.match(args[i])
        if m:
            i += 1 if m.group(1) else 2  # "2>/dev/null" is one word, "> out" two
            continue
        out.append(args[i])
        i += 1
    return out
CD_RE = re.compile(r"(?:^|[;&|(]\s*)cd\s+(['\"]?)([^\s;&|'\"]+)\1")


def protected_paths(text):
    return [m.group(1) for m in PATH_RE.finditer(text)]


def _cwd_at(cmd, pos, cwd):
    """Working directory at position pos of cmd, following the `cd` commands before it."""
    d = cwd or os.getcwd()
    for m in CD_RE.finditer(cmd[:pos]):
        d = os.path.normpath(os.path.join(d, os.path.expanduser(m.group(2))))
    return d


def _safe_overwrite_state(path, cwd):
    """None if SAFE_OVERWRITE_RE doesn't apply; 'safe' if the file is new or git-clean; else a short reason."""
    if not SAFE_OVERWRITE_RE:
        return None
    full = os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))
    if not re.search(SAFE_OVERWRITE_RE, full):
        return None
    if not os.path.exists(full):
        return "safe"
    import subprocess
    d, f = os.path.split(full)
    try:
        tracked = subprocess.run(["git", "-C", d, "ls-files", "--error-unmatch", f], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, timeout=5).returncode == 0
        if not tracked:
            return "would overwrite %s (exists, not in git)" % path
        clean = subprocess.run(["git", "-C", d, "diff", "--quiet", "HEAD", "--", f], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5).returncode == 0
        return "safe" if clean else "would overwrite %s (has uncommitted changes)" % path
    except Exception:
        return "would overwrite %s (git state unknown)" % path


def _redirect_reasons(cmd, cwd):
    out = []
    targets = [(m.start(), m.group(1)) for rx in (REDIRECT_RE, FD_REDIRECT_RE) for m in rx.finditer(cmd)]
    for m in TEE_RE.finditer(cmd):
        targets += [(m.start(), p) for p in protected_paths(m.group(2))]
    for pos, path in targets:
        state = _safe_overwrite_state(path, _cwd_at(cmd, pos, cwd))
        if state is None:
            out.append("shell redirect or tee into a protected file")
        elif state != "safe":
            out.append(state)
    return out


def reasons_for(cmd, cwd=None):
    """All reasons to ask for this command ([] = stay silent)."""
    out = []
    if GUARD_GIT_PUSH and PUSH_RE.search(cmd):
        out.append("git push")
    out.extend(_redirect_reasons(cmd, cwd))
    for seg in SEGMENT_SPLIT.split(cmd):
        words = seg.split()
        while words and words[0] in KEYWORDS:  # then rm x, do rm x, { rm x
            words = words[1:]
        words = strip_wrappers(words)  # skip env assignments and wrappers such as sudo -u x, nohup, timeout 10
        if not words:
            continue
        prog = os.path.basename(words[0])
        args = words[1:]
        if not protected_paths(" ".join(args)):
            continue
        targets = plain_args(args)
        if INPLACE_RE.search(seg):
            out.append("in-place edit (%s -i) of a protected file" % prog)
        elif prog in ("mv", "rm", "truncate", "shred", "unlink"):
            out.append("%s on a protected file" % prog)
        elif prog in ("cp", "install", "rsync", "ln") and targets and protected_paths(targets[-1]):
            out.append("%s onto a protected file" % prog)
        elif prog == "dd" and any(a.startswith("of=") and protected_paths(a[3:]) for a in args):
            out.append("dd onto a protected file")
        elif prog == "git" and git_subcommand(args)[0] in ("checkout", "restore", "rm", "mv") \
                and "--staged" not in args:
            out.append("git %s on a protected file" % git_subcommand(args)[0])
        elif prog == "find" and any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir") for a in args):
            out.append("find -delete/-exec on protected files")
    # python / perl / node / ruby one-liners or heredocs that write and name a protected file
    if re.search(r"\b(?:python[0-9.]*|perl|node|ruby)\b", cmd) and protected_paths(cmd) and PY_WRITE_RE.search(cmd):
        out.append("script that writes and names a protected file")
    out.extend(remote_reasons(cmd))
    seen = []
    for r in out:
        if r not in seen:
            seen.append(r)
    return seen


# ----------------------------------------------------------------------------------------------------------------
# Commands on remote hosts (ssh, scp, rsync)
# ----------------------------------------------------------------------------------------------------------------
STRUCTURE = set("for in do done while until if then else elif fi break continue { } ! case esac".split())
SHELL_OPS = set([";", "&&", "||", "|", "&", "(", ")", "\n", ";;", "|&"])
REDIR_OPS = set([">", ">>", ">|", "&>", "&>>", ">&"])
SSH_OPTS_WITH_ARG = set("-b -c -D -E -e -F -I -i -J -L -l -m -O -o -p -Q -R -S -W -w".split())
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\2(?=\n|$)", re.S)


def _tokens(s):
    # Python 3.6 shlex: whitespace_split=True would keep "-ls;" as one token, so split on punctuation instead and
    # widen wordchars so ordinary arguments (a,b  %CPU  key=v  $VAR) stay one token.
    import shlex
    lx = shlex.shlex(s, posix=True, punctuation_chars=True)
    lx.commenters = ""
    lx.wordchars += ",%:@+=[]{}^#!$\\"
    out = []
    for t in lx:
        if t and all(ch in "();<>|&\n" for ch in t):  # shlex groups runs of punctuation: split into operators
            while t:
                for op in (">>", "&&", "||", ";;", "|&", "&>", ">&", ">|", "<<", ";", "&", "|", "(", ")", "<", ">",
                           "\n"):
                    if t.startswith(op):
                        out.append(op)
                        t = t[len(op):]
                        break
        else:
            out.append(t)
    return out


def _segments(tokens):
    seg = []
    for t in tokens:
        if t in SHELL_OPS:
            if seg:
                yield seg
            seg = []
        else:
            seg.append(t)
    if seg:
        yield seg


def _substitutions(word):
    """The outermost $( ... ) parts of a word, found by counting parentheses; None if one is unbalanced."""
    out, i = [], 0
    while True:
        start = word.find("$(", i)
        if start < 0:
            return out
        level, j = 1, start + 2
        while j < len(word) and level:
            level += {"(": 1, ")": -1}.get(word[j], 0)
            j += 1
        if level:
            return None
        out.append(word[start + 2:j - 1])  # nested $( inside is checked when this part is parsed
        i = j


def _sed_writes(script):
    """True if a sed script writes a file (w, W, s///w) or runs a command (e, s///e)."""
    for m in re.finditer(r"s(.)((?:\\.|(?!\1).)*)\1((?:\\.|(?!\1).)*)\1([a-zA-Z0-9]*)", script):
        if re.search(r"[wWe]", m.group(4)):
            return True
    rest = re.sub(r"s(.)(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1[a-zA-Z0-9]*", " ", script)  # drop s commands
    rest = re.sub(r"y(.)(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1", " ", rest)                  # and y commands
    rest = re.sub(r"/(?:\\.|[^/])*/", " ", rest)                                            # and /regex/ addresses
    return bool(re.search(r"(?:^|[;{}\s0-9$!,])[wWe]", rest))


def _remote_problems(remote, depth=0):
    """Reasons why a remote command is not plainly read-only ([] = fine)."""
    if depth > 3:
        return ["nested too deeply"]
    if "`" in remote or "<<" in remote:
        return ["backticks or here-document"]
    try:
        raw = _tokens(remote)
    except ValueError:
        return ["could not parse the remote command"]
    probs = []
    toks = []  # unquoted $( ... ): check the inner part on its own, keep the outer command whole
    i = 0
    while i < len(raw):
        if raw[i].endswith("$") and i + 1 < len(raw) and raw[i + 1] == "(":
            level, j = 1, i + 2
            while j < len(raw) and level:
                level += {"(": 1, ")": -1}.get(raw[j], 0)
                j += 1
            if level:
                return ["unbalanced $( in the remote command"]
            probs += _remote_problems(" ".join(raw[i + 2:j - 1]), depth + 1)
            toks.append(raw[i][:-1] + "SUBST")
            i = j
            continue
        toks.append(raw[i])
        i += 1
    for seg in _segments(toks):
        words = list(seg)
        for w in words:  # command substitutions inside a quoted word, e.g. "$(nvidia-smi ...)", also nested
            inners = _substitutions(w)
            if inners is None:
                probs.append("unbalanced $( in a quoted word")
            for inner in inners or []:
                probs += _remote_problems(inner, depth + 1)
        i = 0
        clean = []
        while i < len(words):  # redirects: only to /dev/null or fd duplication
            w = words[i]
            if w in REDIR_OPS:
                if clean and clean[-1] in ("0", "1", "2"):
                    clean.pop()
                tgt = words[i + 1] if i + 1 < len(words) else ""
                if not (tgt == "/dev/null" or re.match(r"^(?:[0-9]+-?|-)$", tgt)):  # a file, not an fd
                    probs.append("writes to a file on the remote host (%s %s)" % (w, tgt))
                i += 2
                continue
            if w == "<":
                i += 2
                continue
            clean.append(w)
            i += 1
        words = [w for w in clean if w != "$"]
        while words and (words[0] in STRUCTURE or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])):
            if words[0] in ("for", "case"):
                words = []
                break
            words = words[1:]
        before = words
        words = strip_wrappers(words)
        if not words:
            if any(os.path.basename(w) in WRAPPER_OPTS for w in before):
                probs.append("%s without a command (e.g. sudo -s runs a shell)" % before[0])  # fail closed
            continue
        prog = os.path.basename(words[0])
        args = words[1:]
        short = [a for a in args if re.match(r"^-[a-zA-Z]", a)]  # short-option groups such as -ni, -Ei
        operands = [a for a in args if not a.startswith("-")]
        if prog not in READONLY_REMOTE:
            probs.append("not on the read-only list: %s" % prog)
        elif prog == "sed" and (any("i" in a[1:] for a in short) or any(a.startswith("--in-place") for a in args)):
            probs.append("sed -i")
        elif prog == "sed" and (any("f" in a[1:] for a in short) or any(a.startswith("--file") for a in args)):
            probs.append("sed -f (script from a file)")
        elif prog == "sed" and any(_sed_writes(a) for a in operands):
            probs.append("sed script that writes a file (w) or runs a command (e)")
        elif prog == "nvidia-smi" and any(a.startswith(("-f", "--filename", "-pm", "--persistence-mode", "-r",
                                                         "--gpu-reset", "-c", "--compute-mode", "-pl",
                                                         "--power-limit", "-ac", "-rac", "-lgc", "-rgc", "-e",
                                                         "--ecc-config", "-am", "-caa"))
                                          for a in args):
            probs.append("nvidia-smi that writes a file or changes GPU settings")
        elif prog == "sort" and (any(a.startswith("-o") or ("o" in a[1:] and not a.startswith("--")) for a in short)
                                 or any(a.startswith("--output") for a in args)):
            probs.append("sort -o writes a file")
        elif prog == "uniq" and len([a for k, a in enumerate(args) if not a.startswith("-")
                                     and not (k and args[k - 1] in ("-f", "-s", "-w"))]) >= 2:
            probs.append("uniq with an output file")
        elif prog == "find" and any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0",
                                          "-fprintf", "-fls") for a in args):
            probs.append("find with -delete/-exec/-fprint")
        elif prog in ("awk", "gawk") and any(a.startswith(("-i", "-f", "-E", "--include", "--file", "--exec"))
                                             for a in args):
            probs.append("awk with -i/-f (in-place edit or a program file)")
        elif prog == "screen" and not (args and args[0] in ("-ls", "-list")):
            probs.append("screen other than -ls")
        elif prog == "crontab" and args != ["-l"]:
            probs.append("crontab other than -l")
        elif prog == "top" and "-b" not in args:
            probs.append("top without -b")
        elif prog in ("awk", "gawk") and any("system(" in a or re.search(r"print[^;]*>", a) or "| getline" in a
                                             or re.search(r"printf?[^;}]*\|", a) or re.search(r"\"\s*\|", a)
                                             or "|&" in a for a in args):
            probs.append("awk that writes or runs commands")
        elif prog == "ulimit" and any(re.match(r"^\d+$|unlimited", a) for a in args):
            probs.append("ulimit change")
    return probs


def remote_reasons(cmd):
    """Reasons to ask for ssh/scp/rsync/sftp (only when REMOTE_HOSTS is set)."""
    if not REMOTE_HOSTS or not re.search(r"\b(ssh|scp|rsync|sftp)\b", cmd):
        return []
    out = []
    # A here-document body is text, unless a shell or interpreter reads it as a script (bash <<EOF ... EOF).
    for m in HEREDOC_RE.finditer(cmd):
        line_before = cmd[:m.start()].split("\n")[-1]
        if re.search(r"(?:^|[\s;&|(])(?:ba|z|da|k|c|tc)?sh\b|\bpython[0-9.]*\b|\bperl\b|\bruby\b|\bnode\b",
                     line_before) and re.search(r"\b(ssh|scp|rsync|sftp)\b", m.group(0)):
            out.append("ssh/scp/rsync inside a here-document run by a shell or interpreter")
    local = HEREDOC_RE.sub(lambda m: " " + m.group(3), cmd)
    if not re.search(r"\b(ssh|scp|rsync|sftp)\b", local):
        return out
    try:
        toks = _tokens(local)
    except ValueError:
        return out + ["ssh command that could not be parsed"]
    remote_progs = ("ssh", "scp", "rsync", "sftp")
    shells = ("sh", "bash", "zsh", "dash", "ksh", "csh", "tcsh", "eval", "su", "parallel")
    for seg in _segments(toks):
        words = strip_wrappers(list(seg))  # timeout 10 ssh ..., sudo ssh ..., nohup ssh ...
        if not words:
            continue
        prog = os.path.basename(words[0])
        if prog in ("scp", "rsync", "sftp"):
            out.append("%s copies files to or from another machine" % prog)
            continue
        if prog != "ssh":
            # fail closed: ssh/scp/rsync/sftp as a later word of another command (xargs ssh, a wrapper not known here)
            hidden = [w for w in words[1:] if os.path.basename(w) in remote_progs]
            if hidden:
                out.append("%s run through %s" % (os.path.basename(hidden[0]), prog))
            elif prog in shells and any(re.search(r"\b(ssh|scp|rsync|sftp)\b", w) for w in words[1:]):
                out.append("ssh/scp/rsync inside a command string run by %s" % prog)  # bash -c "ssh node1 ..."
            continue
        for k, w in enumerate(words):  # an unquoted > file after the host is a LOCAL redirect, not part of the remote
            if w in REDIR_OPS or w == "<":
                words = words[:k]
                break
        i = 1
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in SSH_OPTS_WITH_ARG else 1
        if i >= len(words):
            out.append("ssh without a host")
            continue
        host = words[i].split("@")[-1]
        remote = " ".join(words[i + 1:])
        if host not in REMOTE_HOSTS:
            out.append("ssh to a host not in REMOTE_HOSTS: %s" % host)
        elif not remote.strip():
            out.append("interactive ssh login to %s" % host)
        else:
            probs = _remote_problems(remote)
            if probs:
                out.append("ssh %s: %s" % (host, "; ".join(sorted(set(probs)))))
    return out


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return 0
        cmd = (data.get("tool_input") or {}).get("command") or ""
        why = reasons_for(cmd, data.get("cwd"))
        if not why:
            return 0
        msg = "Guard hook: " + "; ".join(why) + ". Protected files are edited with Edit/Write; pushes need your OK."
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": msg,
        }}))
        return 0
    except Exception as e:  # fail open, but leave a trace
        try:
            log = os.path.expanduser("~/.claude/hooks/guard_bash.log")
            with open(log, "a") as f:
                f.write("%s %r\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), e))
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
