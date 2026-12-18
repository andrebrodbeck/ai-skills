---
name: claude-bash-guard
description: Set up a PreToolUse hook that makes Claude Code ask before a Bash command runs git push, writes to files the user chose to protect (e.g. a manuscript's .tex files or a training script), or (optionally) runs anything that is not read-only on named remote hosts over ssh. Closes the gap that ask rules don't make Claude ask for in-place edits, moves and script writes, or for git -C push. Use it for requests like "make Claude ask before git push", "protect my manuscript from shell edits", "Claude edited my .tex file with sed", or "only read-only commands on the cluster nodes". Started by the user with /compchem:claude-bash-guard.
disable-model-invocation: true
---

# Bash write guard (setup)

Goal: after this setup, a Bash command that pushes with git, writes to a protected file, or changes something on a
cluster node over ssh brings up the normal permission prompt, with the reason, even in auto mode. Read-only commands
stay silent. For Claude Code only (the claude.ai skill upload rejects `disable-model-invocation`).

> **Preliminary, use with caution.** The guard reads shell commands with patterns, not a full shell parser. It
> catches the common forms, including wrappers such as `sudo`/`timeout`/`nohup` in front of commands, `&>`
> redirects, `git -C`, `find -delete` and writing forms of `sed`/`sort`/`uniq`/`awk` on remote hosts, but a
> determined or unusual command can still get past it. It reduces mistakes; it is not a security boundary.
> Run `scripts/test_guard_bash.py` after every change to the CONFIG block.

**Last checked** against the Claude Code docs and changelog on 2026-12-18 with Claude Code 2.1.352 (hooks,
permissions and auto mode pages).
Hook formats and permission rules change; step 0 checks them again.

## When to use

- Claude edited a manuscript or a script that running jobs depend on through the shell although a rule said not to.
- Before using auto mode with `git push` or other actions that should always need the user's OK.
- When ssh to cluster or GPU nodes is allowed or exempted from the sandbox, and only read-only commands there should
  run without asking.

Ask rules don't make Claude ask for in-place edits, moves or script writes through the shell, and `Bash(git push *)`
misses `git -C <dir> push`; the docs recommend a PreToolUse hook for such checks, and this skill sets one up that
answers "ask". Each protected file type costs a prompt per shell write to it, so protect only files where a silent
shell edit would hurt; by default only `git push` is guarded. Why each part is needed and which commands it catches:
[reference.md](reference.md).

Check first whether a built-in already does what the user wants:
- **Never change a file at all** (not even with a prompt): an Edit deny rule such as
  `"deny": ["Edit(//**/paper/*.tex)"]` blocks the Edit and Write tools and, per the docs, also redirects, `tee` and
  file commands Claude Code recognizes such as `sed`; check once with a dummy file that it stops `sed -i`. It is not
  a full boundary (a script that opens the file itself gets through), but needs no hook.
- **`.git`, `.claude`, `.vscode` and Claude's other protected paths** already prompt (or go to the auto mode
  classifier); don't add them to the guard.
- **Only plain `git push`**: `"ask": ["Bash(git push *)"]` is enough if `git -C` and `git -c` forms don't matter.

## Secrets

Step 5 reads the user's settings file, which can hold keys in an `env` block or `apiKeyHelper`. Everything printed
goes into the conversation (local transcript, sent to the model), so read it masked:

```bash
python3 -c "import json,os,sys
def m(x): return {k: ('***' if k in ('env', 'apiKeyHelper') else m(v)) for k, v in x.items()} if isinstance(x, dict) else [m(v) for v in x] if isinstance(x, list) else x
print(json.dumps(m(json.load(open(os.path.expanduser(sys.argv[1])))), indent=1))" ~/.claude/settings.json
```

Edit only the `hooks` and `permissions` parts; never print or rewrite the masked parts. If a secret was printed
anyway, say so and recommend rotating it.

## How to do it

Explain each step to the user before doing it, and get an OK before changing their settings.

**Existing setup first.** This skill often runs where Claude has already been set up. Look for existing PreToolUse
hooks (a guard of their own, or an older copy of this one), ask rules and a folder where the user already keeps hook
scripts (e.g. inside a private repo, so they are versioned); use that folder instead of `~/.claude/hooks/`, compare an
older copy with the skill's version before replacing it, and keep their own additions. When unclear, ask.

0. **Check that this skill is current.** Tell the user the date and version above, show the installed version
   (`claude --version`; if it fails inside the sandbox, ask the user to type `! claude --version`), and ask whether to
   check the docs first. **Continue only after the user's answer.** If yes: ask Claude Code's built-in docs agent
   (subagent type `claude-code-guide`, which looks up the current official docs) to confirm or correct each fact
   this skill uses: the PreToolUse hook input (`tool_name`, `tool_input.command`, `cwd`) and output
   (`permissionDecision: "ask"`), what "ask" does in auto mode, how protected paths such as `~/.claude` are handled
   in auto mode, which Bash writes Edit rules cover, and how
   `Bash(git push *)` matches. If that agent isn't available, start from the docs index
   `https://code.claude.com/docs/llms.txt` and find the pages on hooks and permissions there. Report each difference
   and follow the docs. Offer to update the skill in the group repo afterwards (skill `contribute-skill`).
1. **Collect suggestions, then ask.** Don't expect the user to know which files matter; propose a short list with a
   reason for each from their context. **Ask before reading:** first list the files and commands you plan to read or
   run (from the sources below), ask the user to approve the list (they can strike items), and read only what was
   approved. Sources:
   - *Rules they already wrote*: CLAUDE.md files (project, `~/.claude/CLAUDE.md`, `CLAUDE.local.md`) and existing
     permission rules: lines like "don't edit X", "only Edit/Write for Y", protected scripts, docs folders.
   - *What the repos contain*: file types and counts (`git ls-files | sed -n 's/.*\.//p' | sort | uniq -c | sort -rn
     | head`); a manuscript (`.tex`, `.bib`) is a typical candidate, notebooks (`.ipynb`) can be broken by shell
     edits; config or training scripts that job scripts call.
   - *Remote hosts*: CLAUDE.md files and job scripts; the `Host` lines of `~/.ssh/config` only with the user's OK
     (`grep -i '^Host ' ~/.ssh/config`, nothing else from that folder); the scheduler's status commands (`squeue`,
     `sinfo`, `qstat` are on the read-only list already).
   - *Generated output*: folders where their scripts write `.md` or `.tex` result tables (for `SAFE_OVERWRITE_RE`).
   If a source is missing, ask the user to point to one (the folder of their manuscript, a job script) instead of
   asking for extensions or host names directly. Mention the cost: one prompt per shell write to a protected file.
2. **Copy the scripts** from `${CLAUDE_SKILL_DIR}/scripts/` (`guard_bash.py`, `test_guard_bash.py`) to a stable place
   the user owns, e.g. `~/.claude/hooks/`. Don't point the hook into the plugin folder: its path changes with plugin
   updates. Hooks run outside the sandbox, so Claude must not be able to change the hook. `~/.claude` is a protected
   path: Claude's edits there prompt in the default and accept-edits modes; in auto mode the classifier decides, and
   since 2.1.346 it also checks Claude's edits to scripts that hooks run. A folder elsewhere (e.g. in a private repo,
   to version the script), or a user who wants more than the classifier in auto mode, needs a lock: an Edit deny
   rule plus `sandbox.filesystem.denyWrite` on the folder (skill `claude-sandbox-setup`, reference.md, "Exempted
   scripts and hooks"). Otherwise Claude could weaken the guard or run its own code
   unsandboxed through it.
3. **Edit the CONFIG block** at the top of the copied `guard_bash.py` with the chosen values: `PROTECTED_EXT` (e.g.
   `("tex",)`), `PROTECTED_NAMES` (e.g. `("train.py",)`), `GUARD_GIT_PUSH`, `REMOTE_HOSTS`, `SAFE_OVERWRITE_RE`.
   Add read-only programs the user runs on the nodes to `READONLY_REMOTE`.
4. **Test.** Add cases for the user's own files and hosts to the lists in the test file (the test switches its own
   example config on with `g.configure(...)`; add a block with the user's values), then run it with the Python that
   will run the hook:

   ```bash
   cd ~/.claude/hooks && python3 -I test_guard_bash.py
   ```

   It must end with `0 failures; end-to-end OK`. Show the user that line. The script needs Python 3.6 or newer and
   only the standard library. Which `python3` that is: `command -v python3`. If it lies in a folder Claude may write
   to (a conda env in the project or data folder, for instance), use a Python outside it, such as the system
   `/usr/bin/python3`, and write its absolute path in step 5 instead of `python3`.
5. **Register the hook** in `~/.claude/settings.json` (all projects) or a project's `.claude/settings.json`. Back up
   the file first and read it masked (see *Secrets*). Merge into an existing `hooks` block; don't replace it:

   ```json
   "hooks": {
     "PreToolUse": [
       {
         "matcher": "Bash",
         "hooks": [
           {"type": "command", "command": "python3 -I \"$HOME/.claude/hooks/guard_bash.py\"", "timeout": 10}
         ]
       }
     ]
   }
   ```

   If the user prefers to edit settings files themselves, show the block and let them paste it.
6. **Check live** after a restart of Claude Code (or `/hooks` to see that it is registered): ask Claude to run
   `git -C <some repo> push --dry-run`. A permission prompt starting with "Guard hook:" must appear (decline it). If
   file types are protected, also try `echo test > $TMPDIR/guard_test.<ext>`. Then `cat` of a protected file must run
   without a prompt.
7. **Pair it with ask rules** for the Edit and Write tools if the protected files should also ask there:

   ```json
   "permissions": { "ask": ["Edit(//**/*.tex)", "Bash(git push *)"] }
   ```

## Rules

- Never remove or weaken the user's existing hooks or permission rules while adding this one.
- When the hook asks for a command that should have been silent, add a test case first, then change the script.
- The hook fails open: on an internal error it stays silent and writes the error to `~/.claude/hooks/guard_bash.log`.
  A timeout doesn't block the call either (unless the hook entry sets `"onFailure": "block"`). Mention this, and that
  the log is worth a look if the guard seems to do nothing.
- To allow a new read-only remote program: add it to `READONLY_REMOTE` and a test case.

## Example

User: "Set up the bash guard." After the docs check, Claude asks to read the project's CLAUDE.md, the file-type
counts and the job scripts; after the OK it finds in CLAUDE.md ("the manuscript in
`paper/` is edited only by hand"), counts file types (`.py` 140, `.tex` 12, `.md` 9) and finds `ssh gpu1` in two job
scripts. It proposes: protect `.tex` (manuscript; about one prompt per shell edit of it), leave `.md` unprotected
(notes change often), guard `git push`, check ssh commands to `gpu1`. The user agrees; Claude copies and configures
the scripts, adds two test cases for `paper/main.tex` and `gpu1`, shows `0 failures; end-to-end OK`, and registers
the hook after the user's OK.
