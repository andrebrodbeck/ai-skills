# Bash write guard: reference

Background and the list of caught commands for the `claude-bash-guard` skill.

## Why this is needed

- Permission rules such as `"ask": ["Edit(//**/*.tex)"]` are made for the Edit and Write tools. The docs say Bash
  output redirects and `tee` targets are checked against Edit *allow and deny* rules; they don't say the same for
  *ask* rules. In-place edits (`sed -i`, `perl -pi`), `mv`, `rm`, `cp` onto a file, `git checkout -- file` and a
  `python -c` that opens the file for writing are not covered by any rule.
- A rule in CLAUDE.md ("never edit the manuscript with sed") is prose. It is followed most of the time, not always.
- `Bash(git push *)` doesn't match `git -C <dir> push` (stated in the docs).
- With ssh to cluster nodes allowed, any command can run there with the user's full rights.
- In auto mode a hook's "ask" sends the call to the permission prompt instead of the classifier (hooks docs).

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
