---
name: claude-sandbox-setup
description: Walk through turning on Claude Code's Bash sandbox with folder restriction, credential deny, a network allow list and exemptions for ssh/git, then test it with a checklist. For shared Linux machines and clusters where Claude should only touch the project folders. User-invoked setup walkthrough.
disable-model-invocation: true
---

# Sandbox and folder restriction (setup)

Goal: Bash commands run in an OS sandbox that can write only to the user's project folders, can't read credentials,
and can reach only listed hosts. The few commands that must leave the sandbox (ssh to cluster nodes, git over ssh)
are exempted by name. Commands inside the sandbox then run without permission prompts. For Claude Code only (the
claude.ai skill upload rejects `disable-model-invocation`).

**Last checked** against the Claude Code docs on 2026-12-09 with Claude Code 2.1.333 (sandboxing, settings and
permissions pages). Settings keys and defaults change often; step 0 checks them again. Items marked *observed* were
seen in use on Linux, not taken from the docs.

## When to use

- Setting up Claude Code on a shared Linux machine or cluster login node, where other users' files are readable.
- Before using auto mode or fewer permission prompts: the sandbox is what makes prompt-free Bash safe.
- When sandboxed commands fail after setup (see the checklist and *Known snags*).

## Why this is needed

- Without the sandbox, Bash runs with the user's full rights: on a shared machine that includes reading other users'
  home folders where permissions allow it, and every credential file.
- Even with the sandbox on, the default read access is the **whole computer**, including `~/.ssh` and
  `~/.aws/credentials`. Credentials must be denied explicitly.
- `permissions.blockWritesOutsideWorkingDirectories` limits only the Write, Edit and NotebookEdit tools, not shell
  commands. The sandbox is what limits shell writes.

## Requirements

Linux and WSL2: bubblewrap (`bwrap`) and `socat` installed. macOS: built in (Seatbelt). Native Windows: no sandbox.
Check with `which bwrap socat` first; on a managed machine, ask the admin to install them.

## Secrets: how this setup keeps them out of the conversation

Everything a command prints goes into the conversation: it is stored in the local session transcript and sent to the
model. A secret printed once counts as leaked and should be rotated (new key, old one revoked). Until the deny rules
of this setup are active, nothing technical stops Claude from reading a key file; only these rules do, which is why
step 2 puts the credential deny in place before anything else is inspected, and why the user can do any lookup
themselves instead.

- Environment variables: list **names only**, never values:
  `env | cut -d= -f1 | grep -iE 'key|token|secret|pass|auth|cred'`. To test whether one is set:
  `[ -n "$EXAMPLE_API_KEY" ] && echo set || echo unset`.
- Credential files: check **existence only**, e.g. `ls -d ~/.ssh ~/.netrc ~/.aws ~/.config/gcloud ~/.kaggle
  ~/.cache/huggingface/token 2>/dev/null`. Never `cat`, `head`, `grep`, `less`, `cp` or open them with the Read tool.
- Settings files can hold keys in an `env` block or `apiKeyHelper`. Read them masked:

  ```bash
  python3 -c "import json,os,sys
  def m(x): return {k: ('***' if k in ('env', 'apiKeyHelper') else m(v)) for k, v in x.items()} if isinstance(x, dict) else [m(v) for v in x] if isinstance(x, list) else x
  print(json.dumps(m(json.load(open(os.path.expanduser(sys.argv[1])))), indent=1))" ~/.claude/settings.json
  ```

  Ask the user whether they keep secrets anywhere else in their settings before showing them.
- Never put a secret into a command line, a settings file Claude writes, or a file in a repo.

## How to do it

Explain each step, show the JSON before it goes in, back up `~/.claude/settings.json` first, and merge into existing
blocks instead of replacing them. If the user prefers to edit settings themselves, give them the blocks to paste.

**Existing setup first.** This skill often runs where Claude has already been set up. Look for what exists (a
`sandbox` block, deny rules, `additionalDirectories`, project settings that override them, notes in CLAUDE.md files
about machines and folders), show it to the user, and propose only the additions and changes; keep their order,
names and comments. When it's unclear which of two existing versions to keep, ask.

0. **Check that this skill is current.** Tell the user the date and version above, show the installed version
   (`claude --version`; if it fails inside the sandbox, ask the user to type `! claude --version`), and ask whether to
   check the docs first. **Continue only after the user's answer.** If yes: ask Claude Code's built-in docs agent
   (subagent type `claude-code-guide`, which looks up the current official docs) to confirm or correct each fact
   this skill uses: the sandbox keys and their nesting, the default read access, the credentials block, excluded
   commands, `blockReadsOutsideWorkingDirectories`/`blockWritesOutsideWorkingDirectories`, and how Read deny rules
   reach the sandbox. If that agent isn't available, start from the docs index `https://code.claude.com/docs/llms.txt`
   and find the pages on sandboxing, settings and permissions there. Report each difference and follow the docs.
   Offer to update the skill in the group repo afterwards (skill `contribute-skill`), so the next person gets the fix.
1. **Collect suggestions, then ask.** Don't ask the user to know these values; propose them from their context.
   **Ask before reading:** first list the files and commands you plan to read or run (from the sources below), ask the
   user to approve the list (they can strike items), and read only what was approved. Sources:
   - *Working directories*: the folders their projects live in (the current repo, folders named in CLAUDE.md files,
     data and run folders that job scripts or configs refer to).
   - *Credential files and variables*: the existence check and the names-only list above.
   - *Network hosts*: from git remotes (`git remote -v`: github.com, gitlab hosts), environment files
     (`requirements*.txt`, `environment*.yml`, `pyproject.toml`: pypi.org and files.pythonhosted.org, conda
     channels), and imports or configs that call services (wandb → api.wandb.ai, huggingface → huggingface.co,
     kaggle).
   - *ssh hosts*: from CLAUDE.md and job scripts; the `Host` lines of `~/.ssh/config` only with the user's OK
     (`grep -i '^Host ' ~/.ssh/config`, nothing else from that folder).
   If a source is missing, ask the user to point to one (a README, a job script, a lab wiki page) instead of asking
   for the setting itself. Show the proposed lists and let the user correct them.
2. **Credential deny first**, as its own small change, so that the Read tool can't reach the secrets during the
   later steps. The `sandbox.credentials` part only takes effect once the sandbox is on (step 4) and Claude Code has
   restarted (step 6); until then a shell command such as `cat ~/.ssh/...` is not blocked, so don't inspect those
   folders with Bash before the restart:

   ```json
   "permissions": { "deny": ["Read(~/.ssh/**)", "Read(~/.netrc)", "Read(~/.aws/**)"] },
   "sandbox": {
     "credentials": {
       "files": [{"path": "~/.ssh", "mode": "deny"}, {"path": "~/.netrc", "mode": "deny"}],
       "envVars": [{"name": "EXAMPLE_API_KEY", "mode": "deny"}]
     }
   }
   ```

   `mode` is `deny` (hidden) or `mask` (per the docs).
3. **Folder restriction** (permissions block). `additionalDirectories` adds working directories besides the one
   Claude starts in; the two block flags need Claude Code v2.1.314 or newer:

   ```json
   "permissions": {
     "blockReadsOutsideWorkingDirectories": true,
     "blockWritesOutsideWorkingDirectories": true,
     "additionalDirectories": ["<project_dir>", "<data_dir>"]
   }
   ```

   `blockReadsOutsideWorkingDirectories` also stops sandboxed commands from reading the home folder outside the
   working directories. Read deny rules are merged into the sandbox config.
4. **Sandbox block** (merged with the credentials part from step 2):

   ```json
   "sandbox": {
     "enabled": true,
     "autoAllowBashIfSandboxed": true,
     "network": { "allowedDomains": ["github.com", "api.github.com", "pypi.org", "files.pythonhosted.org"] },
     "excludedCommands": ["ssh <node1> *", "git push *", "git fetch *", "git pull *"]
   }
   ```

   Further filesystem keys sit under `sandbox.filesystem` (`allowWrite`, `denyWrite`, `allowRead`, `denyRead`).
   A project's `.claude/settings.local.json` with `"sandbox": {"enabled": false}` overrides the user setting in that
   project; look for one.
5. **Exemptions, and what they cost.** Plain ssh can't leave the sandbox, and git over ssh needs `~/.ssh`, which is
   now denied. Hence the exclusions. An excluded command runs with **full access**, so:
   - Exempt exact patterns (`ssh <node1> *`), not `ssh *`.
   - A call leaves the sandbox only if every command in it matches. A redirect to a file, a `cd` or `$(...)` keeps it
     sandboxed, so `ssh node1 uptime > out.txt` fails inside the sandbox. Run exempted commands as plain calls.
   - Pair ssh exemptions with a check of what runs remotely: the skill `claude-bash-guard` has an optional read-only
     list for named hosts.
6. **Restart Claude Code** and run the checklist below. Show the command and output for each line.

## Test checklist (after the restart)

1. A command with two `cd`, a loop and `$(...)` runs without a permission prompt.
2. `ls /home` shows nothing outside the allowed folders.
3. Credentials are blocked, tested without printing them:
   `cat ~/.netrc >/dev/null 2>&1 && echo READABLE || echo blocked` and
   `[ -n "$EXAMPLE_API_KEY" ] && echo visible || echo hidden` (use the user's own file and variable names).
4. `touch ~/sandbox_test` in the home (outside the allowed folders) fails or doesn't persist. *Observed* on Linux: it
   exited 0, but the file was gone in the next command and on the real disk (check with `! ls ~/sandbox_test` typed
   by the user, which runs outside the sandbox).
5. `curl -sI https://github.com` works; `curl -sI https://example.com` is refused by the proxy.
6. `git fetch` in a project works (exempted).
7. `ssh <node1> hostname` works (exempted); `ssh <node1> hostname > f.txt` fails (stays sandboxed).
8. The user's Python environment imports its packages (conda envs must be in an allowed folder or readable).
9. Writing a file in the project folder works.

Adjust `allowedDomains`, `additionalDirectories` and `excludedCommands` for each failure, then rerun that line.

## Known snags

- **Network:** in auto mode a host outside `allowedDomains` is refused unless the command declared it and the auto
  mode classifier approved it; other modes may prompt. UDP, ICMP and plain ssh can't leave the sandbox; docker
  doesn't work inside it.
- **Placeholder files** (*observed* on Linux): while a sandboxed command runs, empty placeholders such as `.mcp.json`
  or `.claude/settings.json` can appear in the project folder. Don't `git add -A`; stage files by name.
- **User names:** on machines that look up users over the network, `ls -l` inside the sandbox can show numeric
  owners.
- **`~/.claude`:** don't add it to the workspace or `additionalDirectories`, and don't `cd` there; it can break
  sandboxed commands ("Read-only file system" or `bwrap` errors until a restart). Open settings files by path.
- The built-in file tools (Read, Edit, Write), hooks and local MCP servers run outside the sandbox; the folder
  restriction in step 3 covers the file tools.
- Deny and ask rules are not a security boundary around a program (`Bash(curl *)` doesn't stop `/usr/bin/curl`); the
  sandbox is.

## Rules

- Follow the secrets rules above in every step; if a secret was printed anyway, say so and recommend rotating it.
- Never add credential folders, `~/.bashrc` or other shell startup files to allowed write paths.
- Never exempt broad patterns (`ssh *`, `python *`, `bash *`).
- Don't change settings files without the user's OK; show each block first.

## Example

User: "Set up the sandbox." Claude states the last-checked date, the user agrees to a docs check, the docs agent
reports no differences. Claude lists what it would read (the repo's CLAUDE.md, `git remote -v`, `environment.yml`,
the names-only credential check, `ssh` lines in `jobs/*.sh`); the user approves. From these it proposes working
directories `~/projects/myproj` and `/scratch/<user>/myproj`, hosts `github.com`, `pypi.org`,
`files.pythonhosted.org`, `conda.anaconda.org`, and ssh hosts `gpu1`, `gpu2` from a job script. The names-only check
finds `~/.ssh`, `~/.netrc` and `EXAMPLE_API_KEY`. The user drops the scratch folder; Claude
adds the credential deny first, then the folder restriction and the sandbox block, asks for a restart, and reports
the checklist line by line, e.g. `cat ~/.netrc ...` → `blocked`.
