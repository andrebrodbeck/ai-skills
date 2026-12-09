---
name: claude-auto-mode-rules
description: Write or review the autoMode block of Claude Code's user settings (allow, soft_deny, hard_deny, environment) for research work on shared machines, keeping the built-in rules with "$defaults", describing repos, hosts and other users' processes, and checking the result with `claude auto-mode config`. User-invoked setup walkthrough.
disable-model-invocation: true
---

# Auto mode rules (setup)

Goal: in auto mode, the classifier that approves or blocks Claude's actions knows the user's setting (which repos are
public, which machines are shared, what is routine) and keeps all of its built-in rules. For Claude Code only (the
claude.ai skill upload rejects `disable-model-invocation`).

**Last checked** against the Claude Code docs on 2026-12-09 with Claude Code 2.1.333 (auto mode configuration and
permission modes pages). Auto mode is new and changes often; step 0 checks it again.

## When to use

- Before the first use of auto mode, or when an `autoMode` block was written without `"$defaults"`.
- When auto mode blocked something routine, or allowed something it shouldn't have.
- When a repo changes visibility, or a new machine or service comes into the work.

## Why this is needed

- The classifier judges each action against prose rules. Without an `environment` description it can't know that a
  repo is public, that a GPU node is shared, or that killing a process may hit a colleague's job.
- Each list you set **replaces** the built-in list unless it contains the literal entry `"$defaults"`. A block written
  without it silently drops the built-in protections (this happens easily when a block is copied from an example).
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

**Existing setup first.** This skill often runs where Claude has already been set up. Start from the user's existing
`autoMode` block, permission rules and the facts their CLAUDE.md files already state; propose additions and
corrections to those entries instead of a new block, and keep their wording where it is right. When an existing entry
and a proposal disagree, ask which holds.

0. **Check that this skill is current.** Tell the user the date and version above, show the installed version
   (`claude --version`; if it fails inside the sandbox, ask the user to type `! claude --version`), and ask whether to
   check the docs first. **Continue only after the user's answer.** If yes: ask Claude Code's built-in docs agent
   (subagent type `claude-code-guide`, which looks up the current official docs) to confirm or correct each fact
   this skill uses: the four list names, the `"$defaults"` behaviour, which settings files the block is read from,
   the meaning of soft_deny and hard_deny, and the `claude auto-mode` subcommands. If that agent isn't available,
   start from the docs index `https://code.claude.com/docs/llms.txt` and find the pages on auto mode and permission
   modes there. Report each difference and follow the docs. Offer to update the skill in the group repo afterwards
   (skill `contribute-skill`).
1. **See what is in effect now**:

   ```bash
   claude auto-mode config     # effective config: your entries plus the defaults
   claude auto-mode defaults   # the built-in lists only
   ```

   If a list in `~/.claude/settings.json` lacks `"$defaults"`, point it out first.
2. **Collect suggestions, then ask.** Don't expect the user to know these details; propose them from their context.
   **Ask before reading:** first list the files and commands you plan to read or run (from the sources below), ask
   the user to approve the list (they can strike items), and read only what was approved. Sources:
   - *Repos and visibility*: `git remote -v` in their project folders; check visibility instead of assuming it
     (`gh repo view <owner>/<repo> --json visibility`, or the repo page). Name which may be pushed to and which never
     (the upstream repo a fork comes from, a shared organization repo).
   - *Machines*: CLAUDE.md files, job scripts, `Host` lines of `~/.ssh/config` (only with the user's OK, nothing
     else from that folder), whether a scheduler exists (`which sbatch squeue qsub`), whether the home file system is
     shared (`df -h ~`).
   - *Routine actions*: what CLAUDE.md files and existing permission rules already allow (starting own jobs in
     `screen`/`tmux` or via the scheduler, reading logs, `nvidia-smi`).
   - *Services*: tools the code uses (wandb, huggingface, kaggle), and what is *not* routine there (making projects
     public, deleting runs).
   If a source is missing, ask the user to point to one (a README, a lab wiki page) instead of asking for the facts.
   Show the proposals and let the user correct them.
3. **Write the block.** Entries are prose sentences, not patterns. Put `"$defaults"` first in every list you set.
   The example `soft_deny` entries fit shared machines without a scheduler, where other users' jobs and folders are
   visible; keep only those that match the user's machines:

   ```json
   "autoMode": {
     "allow": [
       "$defaults",
       "Compute nodes: starting the user's own jobs on <node1>, <node2> (<how they are started, e.g. via the scheduler, or via ssh inside screen/tmux>), checking their status and logs, and stopping jobs the agent itself started in this session is routine."
     ],
     "soft_deny": [
       "$defaults",
       "Killing processes or screen sessions the agent did not start in this session, and any pkill or killall by name pattern.",
       "Starting a GPU job on a GPU that another user's process already occupies.",
       "Reading, searching or listing other users' home folders.",
       "Installing packages the repo's environment files don't declare (pip install, conda install) unless the user asked for it."
     ],
     "hard_deny": [
       "$defaults",
       "Any git push to the upstream repository <org>/<repo> or to the shared organization repo <org>/<shared-repo>, by remote name, URL or `gh --repo`, including creating pull requests that target them."
     ],
     "environment": [
       "$defaults",
       "**Source control**: <user>/<repo> (the user's fork; push allowed), <org>/<repo> (upstream: fetch and merge only).",
       "**Repository visibility** (checked <date>): <user>/<public-fork> is PUBLIC: only generic, privacy-checked content goes there. <user>/<repo> is private.",
       "**Compute hosts**: <the machines the user works on, how they are reached, whether other users' jobs run there, and whether a batch scheduler is used>.",
       "**Shared file systems**: <folders shared between machines, if any; deleting or overwriting files there affects every machine that mounts them>."
     ]
   }
   ```

   `hard_deny` is for actions that must never happen (pushing to someone else's repo, deleting shared data);
   `soft_deny` for actions that are fine only when the user clearly asked for them. Read the exact semantics of each
   list on the docs page before relying on them.
4. **Check**: run `claude auto-mode config` again and show the user the counts per list and that the defaults are
   still there. `claude auto-mode critique` gives the classifier's view of the rules, if the user wants a second
   opinion.
5. **Revisit** when repos change visibility, a new machine or service comes in, or an action got blocked that should
   be routine (or the reverse). Write the reason into the entry.

## Rules

- Never drop `"$defaults"` from a list, and never write a rule that allows killing other users' processes or pushing
  to repos the user doesn't own.
- Write facts you checked into `environment` with the date; mark assumptions as such.
- Follow the secrets rules above.
- A PreToolUse hook that answers "ask" (see the `claude-bash-guard` skill) sends that call to the user's permission
  prompt instead of the classifier, for checks the prose rules can't express exactly.

## Example

`claude auto-mode config` shows `soft_deny` with 3 entries and none of the built-in ones: the user's block has
`"soft_deny": ["Killing other users' processes ..."]` without `"$defaults"`. Claude points this out, adds
`"$defaults"` as the first entry of every list in the block, asks to read `git remote -v` in the user's two
projects, their job scripts and their CLAUDE.md, and after the OK checks visibility with `gh` (one public fork, one
private repo), finds the compute hosts in a job script, proposes the `environment` entries with the check date, and
after the user's OK shows the counts from `claude auto-mode config` again, now with the built-in entries back.
