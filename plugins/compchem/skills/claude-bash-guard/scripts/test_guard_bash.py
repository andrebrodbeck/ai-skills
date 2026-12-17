"""Tests for guard_bash.py. Run from this folder: python3 -I test_guard_bash.py

Covers the shipped default (only git push guarded), protected extensions (.md/.tex) and file names, the optional ssh
check (REMOTE_HOSTS) and the optional safe-overwrite folder (SAFE_OVERWRITE_RE); all but the default are switched on
inside this test only.
If you change the CONFIG block, add cases for your own files and hosts.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard_bash as g  # noqa: E402

ASK = [
    "git push origin main",
    "git -C ~/repo push -u origin x",
    "cd docs && git push",
    "echo hi > notes.md",
    "echo hi >> docs/plan.md",
    "cat <<'EOF' > plans/x.md\nhello\nEOF",
    "printf x | tee -a README.md",
    "sed -i 's/a/b/' CHANGELOG.md",
    "sed -i.bak -e 's/a/b/' report/ch1.tex",
    "perl -pi -e 's/a/b/' x.md",
    "mv old.md new.md",
    "rm old.md",
    "cp /tmp/x docs/summary.md",
    "python3 -c \"open('a.md','w').write('x')\"",
    "python3 - <<'EOF'\nfrom pathlib import Path\nPath('x.md').write_text('y')\nEOF",
    "git checkout -- CHANGELOG.md",
    "dd if=/dev/zero of=x.tex bs=1 count=1",
    "echo x 1> y.md",
    # other redirect forms, git global options, wrappers (sudo, nohup), find, file operations in python
    "cmd &> notes.md",
    "cmd &>> notes.md",
    "cmd >& notes.md",
    "git -C repo checkout -- a.md",
    "git -c core.x=y restore a.md",
    "sudo -u someone rm a.md",
    "nohup rm a.md",
    "find . -name x.md -delete",
    "find . -name '*.md' -exec rm {} +",
    "python3 -c \"import os; os.remove('a.md')\"",
    "python3 -c \"import os; os.rename('a.md', 'b.md')\"",
    # compound commands: background &, subshell, if, braces, loops
    "sleep 1 & rm paper.tex",
    "(rm paper.tex)",
    "if true; then rm paper.tex; fi",
    "{ rm paper.tex; }",
    "while true; do rm paper.tex; done",
    "cp a.tex b.tex 2>/dev/null",
]
PASS = [
    "cat CHANGELOG.md",
    "grep -n '^#' summary.md",
    "sed -n '1,40p' plan.md",
    "head -5 x.md 2>&1",
    "ls *.md | wc -l",
    "cp CHANGELOG.md /tmp/backup_dir/",
    "git status --short",
    "git log --oneline | head",
    "python3 -c \"print(open('a.md').read())\"",
    "echo hi > /tmp/out.txt",
    "awk '/x/' a.md > out.txt",
    "git diff -- CHANGELOG.md",
    "git restore --staged CHANGELOG.md",
    "git add plans/x.md && git commit -m 'Add x.md'",
    "diff a.md b.md > /dev/null",
    "pushd /tmp && popd",
    "echo 'git pushes are guarded' > log.txt",
    "git stash push -m wip",
    "git commit -m 'push x'",
    "git log --grep push",
    "cmd 2>&1 | head",
    "sleep 1 & wait",
    "cmd > /tmp/log.txt 2>&1 &",
    "(cd /tmp && ls *.md)",
    "cp paper.tex /tmp/backup/ 2>/dev/null",
    "if true; then cat paper.tex; fi",
    # ssh is not checked while REMOTE_HOSTS is empty (the default)
    "ssh node1 'rm -rf /tmp/x'",
]

fail = 0


def check(ask, passes, label=""):
    global fail
    for c in ask:
        if not g.reasons_for(c):
            print("MISSED (should ask)%s: %r" % (label, c))
            fail += 1
    for c in passes:
        r = g.reasons_for(c)
        if r:
            print("FALSE POSITIVE%s: %r %s" % (label, c, r))
            fail += 1


# --- shipped default: no protected extensions, only git push --------------------------------------------------
DEFAULT_ASK = ["git push origin main", "git -C ~/repo push"]
DEFAULT_PASS = ["sed -i 's/a/b/' CHANGELOG.md", "echo hi > notes.md", "rm paper.tex", "cat README.md"]
check(DEFAULT_ASK, DEFAULT_PASS, " [default config]")

# --- with protected extensions .md and .tex ----------------------------------------------------------------------
g.configure(ext=("md", "tex"))
check(ASK, PASS)
n_ask, n_pass = len(ASK), len(PASS)

# --- protected file names -----------------------------------------------------------------------------------------
g.configure(ext=(), names=("train.py",))
check(["sed -i 's/a/b/' src/train.py", "echo x > train.py", "mv train.py old.py"],
      ["cat src/train.py", "python src/train.py --epochs 3", "cp src/train.py /tmp/", "echo hi > old_train.py",
       "rm my_train.py"], " [names]")
g.configure(ext=("md", "tex"), names=())

# --- optional ssh check -----------------------------------------------------------------------------------------
g.REMOTE_HOSTS = ("node1", "node2")
SSH_ASK = [
    "ssh node1 'cd ~/proj && screen -dmS run bash run.sh'",
    "ssh node1 'python ~/proj/train.py'",
    "ssh node2 'kill -TERM 12345'",
    "ssh node1 'pkill -TERM -f train'",
    "ssh node1 'rm -f /tmp/x.log'",
    "ssh node1 'tr \"\\r\" \"\\n\" < /tmp/a.log > /tmp/b.log'",
    "ssh node1 'nvidia-smi | tee /tmp/x.log'",
    "ssh node1 'screen -S q -X quit'",
    "ssh node1 'crontab -e'",
    "ssh node1 'sed -i s/a/b/ ~/x.txt'",
    "ssh node1 'find /tmp -name \"*.log\" -delete'",
    "ssh node1 'awk \"{system(\\\"rm x\\\")}\" f'",
    "ssh node1 'ulimit -n 4096'",
    "ssh node1",
    "ssh otherhost uptime",
    "ssh node1 'echo `id`'",
    "ssh node1 'ls $(rm -rf /tmp/x)'",
    "scp a.txt node1:/tmp/",
    "rsync -a dir/ node2:dir/",
    "ssh node1 'unbalanced",
    # wrappers around ssh, and writing forms of sed, sort, uniq, awk and find on the remote host
    "timeout 10 ssh node1 \"rm -rf x\"",
    "nohup ssh node1 rm x",
    "sudo ssh node1 rm x",
    "env ssh node1 rm x",
    "nice -n 5 ssh node1 rm x",
    "exec ssh node1 rm x",
    "echo node1 | xargs -I{} ssh {} rm x",
    "ssh node1 \"sed -ni s/a/b/p f\"",
    "ssh node1 \"sed -Ei s/a/b/ f\"",
    "ssh node1 \"sed --in-place=.bak s/a/b/ f\"",
    "ssh node1 \"sed 's/a/b/w out' f\"",
    "ssh node1 \"sed 's/a/b/e' f\"",
    "ssh node1 \"sed -n 'w out' f\"",
    "ssh node1 \"sort -o /etc/x f\"",
    "ssh node1 \"sort --output=/etc/x f\"",
    "ssh node1 \"uniq a b\"",
    "ssh node1 \"gawk -i inplace 1 f\"",
    "ssh node1 \"awk -f prog.awk f\"",
    "ssh node1 'awk \"{print | \\\"sh\\\"}\" f'",
    "ssh node1 \"find . -fprint0 x\"",
    "ssh node1 'ls >& out.txt'",
    # ssh run by a shell (bash -c, here-document), nested $(...), more writing forms, sudo shells
    "bash -c \"ssh node1 'rm -rf ~/x'\"",
    "sh -c 'ssh node1 rm x'",
    "bash <<EOF\nssh node1 'rm -rf ~/x'\nEOF",
    "ssh node1 'echo \"$(touch a $(ls))\"'",
    "ssh node1 \"sed 's/a/b/gw /tmp/out' f\"",
    "ssh node1 'sed s/x/y/ge f'",
    "ssh node1 'sed 1wfile f'",
    "ssh node1 'sed -f prog.sed f'",
    "ssh node1 'awk -iinplace {print} f'",
    "ssh node1 'awk -fprog.awk f'",
    "ssh node1 'nvidia-smi -q -f /tmp/out'",
    "echo 'rm -rf x' | ssh node1 sudo -s",
    "ssh node1 sudo -i",
]
SSH_PASS = [
    "ssh node1 nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv",
    "ssh node1 'screen -ls; uptime'",
    "ssh node1 'tail -40 /tmp/run.log | cut -c1-140'",
    "ssh node2 'grep -a -n \"start\" /tmp/x.log | tail -5'",
    "ssh node1 'ps -o pid,etime,args -p $(pgrep -d, -x sshd)'",
    "ssh node1 'tr \"\\r\" \"\\n\" < /tmp/train.log | grep -c Epoch'",
    "ssh node1 'for f in /tmp/a.log /tmp/b.log; do echo $f; tail -3 $f; done'",
    "ssh node1 'ls -la /tmp/run_* 2>/dev/null; date'",
    "ssh node2 'top -b -n 1 -o %CPU | head -15'",
    "ssh node1 'pgrep -u $(id -u) -f train'",
    "ssh node1 'crontab -l 2>/dev/null'",
    "ssh node1 'ulimit -n; nproc; free -g'",
    "ssh node1 'awk -F, \"{print \\$1}\" /tmp/x.csv | sort -n | uniq -c'",
    "ssh node1 'sed -n \"1,5p\" /tmp/x.log'",
    "ssh node1 'timeout 10 nvidia-smi'",
    "ssh node1 'until grep -q EXIT /tmp/x.log; do sleep 30; done'",
    "ssh node1 uptime 2>&1 | head -3",
    "ssh node2 'for p in 1 2; do ps -o etime= -p $p | cut -c1-20; done'",
    "ssh node1 \"TZ=UTC date -d '2025-01-01 12:00' '+%F %T %Z'\"",
    "ssh node2 'a=$(grep -a step /tmp/x.log | tail -1); echo $a'",
    "cat >> docs/log.txt <<'EOF'\nWe ran ssh node1 'rm x' yesterday, it's fine\nEOF",
    "ssh node1 'squeue -u $USER'",
    "ssh node1 'ls >& /dev/null'",
    "ssh node1 'ls 2>&1 | head'",
    "ssh node1 'sort -n /tmp/x | uniq -c'",
    "ssh node1 'uniq -c /tmp/x'",
    "ssh node1 'sed -n \"/error/p\" /tmp/x.log'",
    "ssh node1 'awk \"/a|b/\" /tmp/x'",
    "ssh node1 'timeout 5 tail -3 /tmp/x'",
    "ssh node1 'echo \"$(date)\"'",
    "ssh node1 'nvidia-smi -q'",
    "ssh node1 'sed -e s/a/b/g -e /^#/d /tmp/x'",
    "ssh node1 'sed -n \"/warn/,/end/p\" /tmp/x.log'",
    "cat > notes.txt <<EOF\nssh node1 rm x is how we did it\nEOF",
]
check(SSH_ASK, SSH_PASS, " [ssh]")
# an unquoted > after the host is a local redirect: no remote-write reason
r = g.reasons_for("ssh node1 ls > out.txt")
if any("remote host" in x for x in r):
    print("WRONG REASON [ssh]: local redirect reported as remote write: %s" % r)
    fail += 1
g.REMOTE_HOSTS = ()

# --- optional safe-overwrite folder -----------------------------------------------------------------------------
g.SAFE_OVERWRITE_RE = r"/results/[^/]+\.md$"
root = tempfile.mkdtemp()
res = os.path.join(root, "work", "task1", "results")
os.makedirs(res)


def sh(*a):
    subprocess.run(a, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


GIT_ID = ("-c", "user.email=t@example.com", "-c", "user.name=t")
sh("git", "init", "-q")
sh("git", *(GIT_ID + ("commit", "-q", "--allow-empty", "-m", "init")))
for name in ("clean.md", "changed.md"):
    with open(os.path.join(res, name), "w") as f:
        f.write("a\n")
sh("git", "add", "-A")
sh("git", *(GIT_ID + ("commit", "-q", "-m", "results")))
with open(os.path.join(res, "changed.md"), "a") as f:
    f.write("b\n")
with open(os.path.join(res, "untracked.md"), "w") as f:
    f.write("u\n")
work = os.path.dirname(res)
cases = [
    ("python s.py > results/new.md", work, False),
    ("python s.py > results/clean.md", work, False),
    ("python s.py 2> results/clean.md", work, False),
    ("python s.py | tee results/new.md", work, False),
    ("python s.py > results/changed.md", work, True),
    ("python s.py >> results/untracked.md", work, True),
    ("cd %s && python s.py > results/clean.md" % work, root, False),
    ("cd %s && python s.py > results/changed.md" % work, root, True),
    ("python s.py > notes.md", work, True),          # not in results/: still asks
    ("python s.py > %s/clean.md" % res, "/", False),  # absolute path
]
for c, cwd, should_ask in cases:
    r = g.reasons_for(c, cwd)
    if bool(r) != should_ask:
        print("SAFE-OVERWRITE CASE WRONG: %r cwd %s -> %s" % (c[:90], cwd, r))
        fail += 1
shutil.rmtree(root)
g.SAFE_OVERWRITE_RE = None


# --- end to end through stdin/stdout, as Claude Code calls it ---------------------------------------------------
def run(payload):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "guard_bash.py")],
                       input=json.dumps(payload).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode()


# the subprocess runs the script's own CONFIG (shipped default: only git push guarded)
rc, out = run({"tool_name": "Bash", "tool_input": {"command": "git -C repo push"}})
assert rc == 0 and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask", (rc, out)
rc, out = run({"tool_name": "Bash", "tool_input": {"command": "cat CHANGELOG.md"}})
assert rc == 0 and out == "", (rc, out)
rc, out = run({"tool_name": "Edit", "tool_input": {"file_path": "x.md"}})
assert rc == 0 and out == "", (rc, out)
# bad input: silent, exit 0, error logged (into a temporary HOME, so the real log stays clean)
tmp_home = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp_home, ".claude", "hooks"))
p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "guard_bash.py")], input=b"not json",
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, HOME=tmp_home))
assert p.returncode == 0 and p.stdout == b"", p
assert os.path.exists(os.path.join(tmp_home, ".claude", "hooks", "guard_bash.log")), "error was not logged"
shutil.rmtree(tmp_home)

print("default config: %d+%d; .md/.tex: %d ask + %d pass; names: 3+3; ssh: %d ask + %d pass; safe-overwrite: %d cases;"
      " %d failures; end-to-end OK"
      % (len(DEFAULT_ASK), len(DEFAULT_PASS), n_ask, n_pass, len(SSH_ASK), len(SSH_PASS), len(cases), fail))
sys.exit(1 if fail else 0)
