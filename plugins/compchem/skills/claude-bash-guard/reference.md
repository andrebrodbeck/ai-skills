# Bash write guard: reference

Background and the list of caught commands for the `claude-bash-guard` skill.

## Why this is needed

- Permission rules such as `"ask": ["Edit(//**/*.tex)"]` are made for the Edit and Write tools. The docs say Bash
  output redirects and `tee` targets are checked against Edit *allow and deny* rules, and Read and Edit *deny* rules
  also apply to file commands Claude Code recognizes (such as `cat`, `head`, `tail`, `sed`); they don't say the same
  for *ask* rules. So a deny rule
  should block `sed -i` on a file (test it once), but no rule makes Claude *ask* before `sed -i`, `perl -pi`, `mv`, `rm`, `cp` onto a
  file, `git checkout -- file` or a `python -c` that opens the file for writing. Use a deny rule when the file must
  never change, this guard when a change is fine after a look.
- A rule in CLAUDE.md ("never edit the manuscript with sed") is prose. It is followed most of the time, not always.
- `Bash(git push *)` doesn't match `git -C <dir> push` (stated in the docs).
- With ssh to cluster nodes allowed, any command can run there with the user's full rights.
- In auto mode a hook's "ask" sends the call to the permission prompt instead of the classifier (hooks docs). The
  exceptions are writes to protected paths and requests to run outside the sandbox, which the classifier can still
  deny before any prompt.

A hook runs on every Bash call and can answer "ask". It is a heuristic: it catches the usual forms, not every possible
one (a script file that writes a protected file without naming it on the command line is not seen). Each protected
file type costs a prompt for every shell write to it, so protect only files where a silent shell edit would hurt;
by default only `git push` is guarded.

## What it catches

Shipped default: `git push`, `git -C repo push`, `cd x && git push` ask; nothing else.
With `PROTECTED_EXT = ("tex",)`: `echo x > paper.tex`, `sed -i ... paper.tex`, `tee -a x.tex`, `mv a.tex b.tex`,
`rm x.tex`, `cp f sections/x.tex`, `git checkout -- x.tex`, `python3 -c "open('a.tex','w')..."` ask; `cat`, `grep`,
`sed -n`, `head` on .tex files, `cp x.tex /backup/`, `git add`/`commit`/`diff` stay silent.
With `REMOTE_HOSTS` set: `ssh node1 'tail -f log | grep x'`, `nvidia-smi`, `squeue`, `screen -ls` stay silent;
`ssh node1 'python train.py'`, `kill`, `rm`, `screen -dmS`, redirects to files, `scp`, `rsync`, ssh to unlisted
hosts and interactive logins ask.
