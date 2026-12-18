---
name: claude-auto-mode-rules
description: Set up or review Claude Code's auto mode for research work on shared machines, starting from the built-in /auto-mode-setup and adding what it doesn't cover - a checked repo visibility, rules about other users' jobs and GPUs, a human checkpoint before pushes, and the "$defaults" check - then checking the result with `claude auto-mode config` and `critique`. Use it for requests like "set up auto mode", "write my auto mode rules", "auto mode blocked something routine", "auto mode allowed something it shouldn't", or "my repo became public". Started by the user with /compchem:claude-auto-mode-rules.
disable-model-invocation: true
---

# Auto mode rules (setup)

Goal: in auto mode, the classifier that approves or blocks Claude's actions knows the user's setting (which repos are
public, which machines are shared, what is routine), keeps all of its built-in rules, and a person still confirms the
actions that should never happen silently. For Claude Code only (the claude.ai skill upload rejects
`disable-model-invocation`).

**Last checked** against the Claude Code docs and changelog on 2026-12-18 with Claude Code 2.1.352 (auto mode
configuration, permission modes and permissions pages). Auto mode is new and changes often; step 0 checks it again.

## Built-ins first

Claude Code already does most of the setup; this skill uses those tools and adds what they leave out.

- **`/auto-mode-setup`** (built-in command, typed by the user) drafts `autoMode.environment` entries, and sometimes
  rule entries, from the project's CLAUDE.md, README, config files and git remotes, the user's `autoMode` and
  `permissions.allow` settings, and the commands Claude ran in recent sessions. It asks before optional scans, asks
  whether to add to or replace existing entries, keeps `"$defaults"` in the rule lists it adds to, and saves to
  `~/.claude/settings.json`. It needs v2.1.228 or newer on Pro, Max and Team, v2.1.283 on Enterprise and with a
  Console API key, and isn't available in cloud sessions.
- **`/permissions`** (in the terminal; the desktop app lacks these tabs): the *Auto mode* tab edits entries; the
  *Recently blocked* tab shows denials and can approve a retry.
- **`claude auto-mode config | defaults | critique | reset`** in the shell: the rules in effect, the built-in rules,
  an AI review of custom entries, and a reset to the defaults.
- The classifier also reads the CLAUDE.md files that load at launch, so rules already written there need no copy in
  `autoMode`. With `CLAUDE_CONFIG_DIR` set (since 2.1.347), `~/.claude/CLAUDE.md` stops loading unless the config
  folder's CLAUDE.md imports it (`@~/.claude/CLAUDE.md`), and the classifier no longer sees rules there.

What this skill adds: checking repo visibility instead of letting the classifier guess, rules for shared machines
(other users' jobs, GPUs and folders), a permission prompt before pushes that the classifier can't approve, and the
check that no list lost `"$defaults"`.

## When to use

- Before the first use of auto mode on a shared machine or cluster. Terminal and VS Code sessions now start in auto
  mode by default, so that is usually the first session.
- When an `autoMode` block was written by hand, possibly without `"$defaults"`.
- When auto mode blocked something routine, or allowed something it shouldn't have.
- When a repo changes visibility, or a new machine or service comes into the work.

## Why this is needed

- Without `environment` entries the classifier trusts only the working directory and the current repo's remotes, and
  assumes a repo is private unless it sees evidence otherwise. It can't know that a GPU node is shared or that
  killing a process may hit a colleague's job.
- Each list you set **replaces** the built-in list unless it contains the literal entry `"$defaults"`. A block written
  without it silently drops the built-in protections (this happens easily when a block is copied from an example).
- By default, auto mode may push to the repo Claude works in, including its default branch, without a prompt.
- Sandboxed commands are checked too: since 2.1.345, `sandbox.autoAllowBashIfSandboxed` no longer approves commands
  in auto mode.
- `autoMode` is read only from the user settings (`~/.claude/settings.json`), managed settings and the `--settings`
  flag. In a project's `.claude/settings.json` or `settings.local.json` it is ignored.

## Secrets

Everything a command prints goes into the conversation (local transcript, sent to the model); a secret printed once
counts as leaked and should be rotated. This skill relies on Claude following these rules, so:

- Read settings files masked, since they can hold keys in `env` or `apiKeyHelper`:

  ```bash
  python3 -c "import json,os,sys
  def m(x): return {k: ('***' if k in ('env', 'apiKeyHelper') else m(v)) for k, v in x.items()} if isinstance(x, dict) else [m(v) for v in x] if isinstance(x, list) else x
  print(json.dumps(m(json.load(open(os.path.expanduser(sys.argv[1])))), indent=1))" ~/.claude/settings.json
  ```

- Environment variables by name only (`env | cut -d= -f1`), never `env` or `printenv` in full.
- No tokens, passwords or keys in the autoMode block: it is prose that is sent to the classifier with every check.
- If credentials aren't denied yet, suggest the skill `claude-sandbox-setup` (its step 2) first.

## How to do it

Explain each step; back up `~/.claude/settings.json` before any change; show the block before it goes in. If the user
prefers to edit settings themselves, give them the text to paste.

**Existing setup first.** Start from the user's existing `autoMode` block, permission rules and the facts their
CLAUDE.md files already state; propose additions and corrections to those entries instead of a new block, and keep
their wording where it is right. When an existing entry and a proposal disagree, ask which holds.

0. **Check that this skill is current.** Tell the user the date above, show the installed version (`claude
   --version`; if it fails inside the sandbox, ask the user to type `! claude --version`), and ask whether to check
   the docs first. **Continue only after the user's answer.** If yes: ask Claude Code's built-in docs agent (subagent
   type `claude-code-guide`, which looks up the current official docs) to confirm or correct each fact this skill
   uses: what `/auto-mode-setup` reads and writes and which versions and plans have it, the four list names, the
   `"$defaults"` behaviour, which settings files the block is read from, the meaning of soft_deny and hard_deny, how
   `permissions.ask` interacts with auto mode, `classifyAllShell`, and the `claude auto-mode` subcommands. If that
   agent isn't available, start from the docs index `https://code.claude.com/docs/llms.txt` and find the pages on
   auto mode and permission modes there. Report each difference and follow the docs. Offer to update the skill in the
   group repo afterwards (skill `contribute-skill`).
1. **See what is in effect now**:

   ```bash
   claude auto-mode config     # effective config: your entries plus the defaults
   ```

   If a list in `~/.claude/settings.json` lacks `"$defaults"`, point it out and fix that first.
2. **Let the built-in draft the environment.** Ask the user to type `/auto-mode-setup` (Claude can't start a built-in
   command) and to choose *add* rather than *replace* when it asks about existing entries. Its draft is accepted or
   discarded as a whole; single entries can be edited afterwards. If the command is missing (older version, or a plan
   without it), write the `environment` entries by hand from the template in [reference.md](reference.md) and the
   facts collected in step 3.
3. **Check the draft against the user's setting.** Don't expect the user to know these details; propose them from
   their context. **Ask before reading:** first list the files and commands you plan to read or run, ask the user to
   approve the list (they can strike items), and read only what was approved. Check what the draft doesn't cover:
   - *Repo visibility*: check it instead of letting the classifier assume (`gh repo view <owner>/<repo> --json
     visibility`, or the repo page), and name which repos may be pushed to and which never (the upstream repo a fork
     comes from, a shared organization repo).
   - *Machines*: from CLAUDE.md files, job scripts and the `Host` lines of `~/.ssh/config` (only with the user's OK,
     nothing else from that folder): whether other users' jobs run there, whether a scheduler exists (`which sbatch
     squeue qsub`), whether the home file system is shared (`df -h ~`). This goes into the *Host containment* and
     *Additional context* entries.
   - *Services*: tools the code uses (wandb, huggingface, kaggle), and what is *not* routine there (making projects
     public, deleting runs).
   If a source is missing, ask the user to point to one (a README, a lab wiki page) instead of asking for the facts.
   Show the proposed additions and let the user correct them.
4. **A person confirms pushes.** The classifier may allow a push to the current repo. If the user wants to see every
   push and pull request first, add the ask rules the docs recommend; they are checked before the classifier, so it
   can't approve a matching call:

   ```json
   "permissions": { "ask": ["Bash(git push *)", "Bash(gh pr create *)"] }
   ```

   These miss `git -C <dir> push` and `git -c ... push`; the skill `claude-bash-guard` adds a hook that catches those.
   For actions that must never run, a `permissions.deny` rule blocks before the classifier; a `hard_deny` entry is
   for the same kind of boundary when it can only be described in prose (e.g. "any push to the upstream repo, by any
   remote name or URL").
5. **Rules for shared machines** (only if they fit the user's machines): `soft_deny` entries for other users'
   processes, occupied GPUs, other users' folders and undeclared package installs, from the example block in
   [reference.md](reference.md). `hard_deny` blocks even when the user asks; `soft_deny` gives way to a clear request.
   Optional: `autoMode.classifyAllShell: true` makes the classifier review commands that a narrow Bash allow rule
   would otherwise pass unseen (slower; explain it and let the user choose).
6. **Check**: run `claude auto-mode config` again and show the counts per list and that the defaults are still there.
   Offer `claude auto-mode critique` for a review of the custom entries.
7. **Revisit** when a block comes up: read the call in `/permissions` → *Recently blocked* (or in the conversation),
   then fix with an `environment` entry (a destination needed throughout), an `allow` entry (a routine action), or a
   one-off request naming the action. Since 2.1.347 Claude Code also offers to allow a blocked action when Claude
   stops without it (`ctrl+x y` always, `ctrl+x o` once; since 2.1.348 commands with pipes or `&&` can be allowed for
   the session). That fixes one command; for a routine action, a written entry with its reason lasts. Also revisit
   when repos change visibility or a new machine or service comes in. Write the reason into the entry.

## Rules

- Never drop `"$defaults"` from a list, and never write a rule that allows killing other users' processes or pushing
  to repos the user doesn't own.
- Write facts you checked into `environment` with the date; mark assumptions as such.
- Don't copy rules from CLAUDE.md into `autoMode`; the classifier reads CLAUDE.md already.
- Follow the secrets rules above.
- A PreToolUse hook that answers "ask" (see the `claude-bash-guard` skill) sends that call to the user's permission
  prompt instead of the classifier, for checks the prose rules can't express exactly.

## Example

`claude auto-mode config` shows `soft_deny` with 3 entries and none of the built-in ones: the user's block has
`"soft_deny": ["Killing other users' processes ..."]` without `"$defaults"`. Claude points this out and adds
`"$defaults"` back. The user runs `/auto-mode-setup`, chooses *add*, and accepts the draft (source control, the
package index, wandb). Claude asks to read `git remote -v` in the two projects, their job scripts and the CLAUDE.md;
after the OK it checks visibility with `gh` (one public fork, one private repo) and finds two shared GPU hosts in a
job script. It proposes a dated *Repository visibility* entry, a *Host containment* entry for the shared hosts, the
soft_deny entries for other users' jobs and GPUs, and the ask rules for `git push` and `gh pr create`; after the
user's OK it shows the counts from `claude auto-mode config`, now with the built-in entries back.
