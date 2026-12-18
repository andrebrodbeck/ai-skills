---
name: claude-sandbox-setup
description: Walk through turning on Claude Code's Bash sandbox with folder restriction, credential deny, a network allow list and exemptions for ssh/git, then test it with a checklist. For shared Linux machines and clusters where Claude should only touch the project folders. Use it for requests like "set up the sandbox", "restrict Claude to my project folders", "stop Claude from reading my ssh keys or API tokens", "fewer permission prompts but safe", or "sandboxed commands fail". Started by the user with /compchem:claude-sandbox-setup.
disable-model-invocation: true
---

# Sandbox and folder restriction (setup)

Goal: Bash commands run in an OS sandbox that can write only to the user's project folders, can't read credentials,
and can reach only listed hosts. The few commands that must leave the sandbox (ssh to cluster nodes, git over ssh)
are exempted by name. Commands inside the sandbox then run without permission prompts (in auto mode the classifier
still checks them, see step 4). For Claude Code only (the claude.ai skill upload rejects `disable-model-invocation`).

**Last checked** against the Claude Code docs and changelog on 2026-12-18 with Claude Code 2.1.352 (sandboxing,
settings and permissions pages; the credential defaults below need Claude Code 2.1.341 or newer). Settings keys and
defaults change often; step 0 checks them again. Why each part is needed, the test checklist and known snags are in
[reference.md](reference.md).

The built-in `/sandbox` command turns the sandbox on and picks its mode (auto-allow or regular prompts), saved to the
project's `.claude/settings.local.json`; its Config tab shows the settings in effect. This skill covers what `/sandbox`
doesn't: credentials, network hosts, exemptions, the folder restriction and a test checklist, in the user settings so
they hold in every project. A user who only wants the sandbox on in one project can just run `/sandbox`.

## When to use

- Setting up Claude Code on a shared Linux machine or cluster login node, where other users' files are readable.
- Before using auto mode or fewer permission prompts: the sandbox limits what a command can reach, whoever or
  whatever approved it.
- When sandboxed commands fail after setup (see the checklist and known snags in [reference.md](reference.md)).

Even with the sandbox on, the default read access is most of the computer. Since Claude Code 2.1.341 the sandbox
hides common credential folders (`~/.ssh`, `~/.aws`, `~/.config/gcloud`, `~/.gnupg` and a few more) from shell
commands, but not from Claude's Read tool, and not `~/.netrc`, Git-over-HTTPS, GitHub CLI or Docker credentials, or
environment variables. Those must be denied explicitly (details in [reference.md](reference.md)). A tool that needs
one of the hidden folders inside the sandbox gets it back through `sandbox.filesystem.allowRead` (step 2).

## Requirements

Linux and WSL2: bubblewrap (`bwrap`) and `socat` installed. macOS: built in (Seatbelt). Native Windows: no sandbox.
Check that the system has them (usually `ls -l /usr/bin/bwrap /usr/bin/socat`): since 2.1.346 Claude Code starts the
system's copies even if others (e.g. from a conda env) come first on `PATH`, so `which` can show one the sandbox won't
use. Only an admin can point it elsewhere (managed `sandbox.bwrapPath`, `sandbox.socatPath`). On a managed machine,
ask the admin to install them.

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
   (`claude --version`; if it fails inside the sandbox, ask the user to type `! claude --version`), and ask whether
   to check the docs first. **Continue only after the user's answer.** If yes: ask Claude Code's built-in docs agent
   (subagent type `claude-code-guide`, which looks up the current official docs) to confirm or correct each fact this
   skill uses: the sandbox keys and their nesting, the default read access and the list of credential locations
   hidden by default (and the version it needs), the credentials block and `sandbox.credentials.preset`, excluded
   commands, `autoAllowBashIfSandboxed` in auto mode, `allowUnsandboxedCommands` and `failIfUnavailable`,
   `blockReadsOutsideWorkingDirectories`/`blockWritesOutsideWorkingDirectories`, and how Read deny rules reach the
   sandbox. If that agent isn't available, start from the docs index `https://code.claude.com/docs/llms.txt` and find
   the pages on sandboxing, settings and permissions there. Report each difference and follow the docs. Offer to
   update the skill in the group repo afterwards (skill `contribute-skill`), so the next person gets the fix.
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
   restarted (step 6); until then a shell command such as `cat ~/.netrc` is not blocked, so don't inspect those
   files with Bash before the restart:

   ```json
   "permissions": { "deny": ["Read(~/.ssh/**)", "Read(~/.aws/**)", "Read(~/.netrc)", "Read(~/.git-credentials)"] },
   "sandbox": {
     "credentials": {
       "files": [{"path": "~/.netrc", "mode": "deny"}, {"path": "~/.git-credentials", "mode": "deny"}],
       "envVars": [{"name": "EXAMPLE_API_KEY", "mode": "deny"}]
     }
   }
   ```

   The `Read(...)` rules cover Claude's Read tool, which the sandbox never limits, so they include the folders the
   sandbox already hides. `sandbox.credentials` lists only what the sandbox doesn't hide by default: typically
   `~/.netrc` (also used by wandb and other Python tools), `~/.git-credentials`, tokens of tools the user named, and
   environment variables. On Claude Code older than 2.1.341 add `~/.ssh` and `~/.aws` there too. Each entry can break
   a tool that needs it inside the sandbox (e.g. GitHub CLI with `~/.config/gh`); ask before adding those. `mode` is
   `deny` (hidden) or `mask` (a placeholder that the sandbox proxy swaps for the real value on outbound requests; it
   needs `sandbox.network.tlsTerminate`, and Claude Code drops `mask` entries from project settings files).

   The other way round: if a tool must read one of the folders the sandbox hides by default (e.g. `~/.aws` for a
   cloud CLI run inside the sandbox), add that exact path to `sandbox.filesystem.allowRead` in the user settings.
   `sandbox.credentials.preset: "none"` turns the whole hidden list off; don't suggest it.
3. **Folder restriction** (permissions block). `additionalDirectories` adds working directories besides the one
   Claude starts in; `blockReadsOutsideWorkingDirectories` needs Claude Code v2.1.257 or newer,
   `blockWritesOutsideWorkingDirectories` v2.1.314:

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
     "allowUnsandboxedCommands": false,
     "failIfUnavailable": true,
     "network": { "allowedDomains": ["github.com", "api.github.com", "pypi.org", "files.pythonhosted.org"] },
     "excludedCommands": ["ssh <node1> *", "git push *", "git fetch *", "git pull *"]
   }
   ```

   `allowUnsandboxedCommands: false` turns off the retry outside the sandbox that Claude can otherwise ask for when a
   command fails in it; without it, one click on such a prompt runs the command with full access. Commands that really
   need to leave the sandbox then go into `excludedCommands`, or the user runs them with the `!` prefix.
   `failIfUnavailable: true` makes Claude Code refuse to start when the sandbox can't run (e.g. `bwrap` missing after
   an update) instead of silently running without it. The docs' example admin policy sets both; explain them and let
   the user choose.

   `autoAllowBashIfSandboxed: true` approves sandboxed commands without a prompt in the default and accept-edits
   modes. In auto mode it no longer does (since 2.1.345): the classifier checks sandboxed commands like any other, and
   an ask rule on all of `Bash` asks for them too. The sandbox still limits what an approved command can reach.

   Further filesystem keys sit under `sandbox.filesystem` (`allowWrite`, `denyWrite`, `allowRead`, `denyRead`).
   A project's `.claude/settings.local.json` with `"sandbox": {"enabled": false}` overrides the user setting in that
   project; look for one.
5. **Exemptions, and what they cost.** Plain ssh can't leave the sandbox, and git over ssh needs `~/.ssh`, which the
   sandbox hides. Hence the exclusions. An excluded command runs with **full access**, so:
   - Exempt exact patterns (`ssh <node1> *`), not `ssh *`.
   - A call leaves the sandbox only if every command in it matches. A redirect to a file, a `cd` or `$(...)` keeps it
     sandboxed, so `ssh node1 uptime > out.txt` fails inside the sandbox. Run exempted commands as plain calls.
   - Pair ssh exemptions with a check of what runs remotely: the skill `claude-bash-guard` has an optional read-only
     list for named hosts.
   - For a recurring read-only check (GPU status, job queues on several nodes), a script the user writes, exempted
     and allowed by its absolute path, is narrower than an ssh exemption. It then runs outside the sandbox without a
     prompt, so Claude must not be able to change it or anything it runs: see "Exempted scripts and hooks" in
     [reference.md](reference.md).
6. **Restart Claude Code** and run the test checklist in [reference.md](reference.md). Show the command and output
   for each line. When a command fails, check the known snags there.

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
