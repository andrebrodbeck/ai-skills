---
name: git-privacy-check
description: Set up or update a git pre-commit hook that refuses commits whose added lines or author identity contain words from a private denylist (other people's names, usernames, hostnames, internal project names), with the lists kept outside git, an extra list for public repos only, plus a range check and a manual read before pushing to a public repo. User-invoked setup walkthrough.
disable-model-invocation: true
---

# Git privacy check (setup)

Goal: words that must not appear in a repo (other people's names and usernames, internal hostnames, collaborators'
project names) are caught at commit time, and once more before anything is pushed to a public repo. For Claude Code
only (the claude.ai skill upload rejects `disable-model-invocation`).

> **Preliminary, use with caution.** The check is a safety net, not a guarantee: it only finds what the lists
> describe, and it has been tested on Linux with GNU tools only (`scripts/test_check.sh`). On other systems (macOS)
> it tries to work and stops with exit 2 when a tool doesn't behave as needed, which also blocks the commit. Read
> what you publish anyway, and tell the skill's maintainers when it misses something.

**Last checked** on 2026-12-09 with Claude Code 2.1.333 and git 2.x. The skill relies on plain git hooks, which
rarely change, and on this repo's `contribute-skill/scripts/check_skill.py`; step 0 checks both again.

## When to use

- Before Claude starts writing notes, logs or code in repos that are, or may become, public or shared.
- After someone else's name, username or a hostname turned up in a commit.
- Before pushing to a public repo (step 6 alone).

## Why this is needed

- Claude writes many files (notes, logs, plans, commit messages) and copies what it sees: owners in `ls -l` or
  `nvidia-smi` output, names from meeting notes, hostnames from error messages. A rule in CLAUDE.md reduces this but
  doesn't stop it.
- Generic checks (like this repo's `check_skill.py`) catch home paths, emails and keys. They can't know which names
  and hosts are private for you.
- Git history keeps everything once pushed. A check before the commit is the cheap place.
- The denylist itself contains the private words, so it must live outside every repo.

## Private data during setup

The denylist is not a secret like an API key, but it is private: it lists people and machines. Keep it in
`~/.config/git-privacy/`, never in a repo, a PR description or a shared chat. Keys and passwords don't belong in the
denylist at all (they would sit there in plain text); keys are caught by `check_skill.py`, and a key that was ever
committed must be rotated. When collecting candidates (step 2), print names and hostnames only, never file contents
of credential folders.

## How to do it

Explain each step to the user and get an OK before installing anything into their repos.

**Existing setup first.** This skill often runs where Claude has already worked. Look for an installed copy of the
script (step 1), existing lists (possibly in another folder or under other names), existing git hooks or a
`core.hooksPath`, and privacy rules in CLAUDE.md files (e.g. "people are named by role"); build on them instead of
adding a second setup, and keep their entries. When unclear, ask.

0. **Check that this skill is current.** Tell the user the date above and ask whether to check first. **Continue only
   after the user's answer.** If yes: check that `git` hooks still work as described (`git help githooks`, section
   pre-commit) and that `plugins/compchem/skills/contribute-skill/scripts/check_skill.py` still exists in the group
   repo; report differences and offer to update this skill in the group repo (skill `contribute-skill`).
1. **Copy the script** `${CLAUDE_SKILL_DIR}/scripts/check.sh` to `~/.config/git-privacy/check.sh` and make it
   executable (`chmod +x`). Config files go next to it. **If it is already installed**, `diff` the installed script
   against the skill's: show the user what the skill's version adds and what local changes the installed one has,
   merge both, keep a backup (`check.sh.bak-<date>`), and run `--all` with the old and the new script before
   replacing it; both must report the same hits. Check the existing hooks too (`cat .git/hooks/pre-commit`): a small
   wrapper that runs `check.sh` is fine as well as a symlink.
2. **Collect denylist candidates, then let the user pick.** Don't ask the user to remember everyone; build a list of
   candidates from their context, with where each was found. **Ask before reading:** first list the repos, files and
   commands you plan to read or run (from the sources below), ask the user to approve the list (they can strike
   items), and read only what was approved. Sources:
   - author and co-author names in their repos (`git log --format='%an%n%cn' | sort -u`, `git log | grep -i
     co-authored-by | sort -u`), minus the user's own name;
   - owners of other repos in `git remote -v` (GitHub/GitLab handles);
   - names, usernames and hosts in CLAUDE.md files, meeting notes or READMEs the user points to;
   - owners of files in shared folders (`stat -c %U <shared_dir>/* | sort -u`) and process owners on shared machines,
     if the user works on any;
   - hostnames from job scripts and the `Host` lines of `~/.ssh/config` (only with the user's OK, nothing else from
     that folder).
   If you find little, ask the user where names of colleagues or machines usually show up in their work (meeting
   notes, a lab wiki, job scripts) rather than asking for the names themselves. Then write the chosen entries to
   `~/.config/git-privacy/denylist.txt`, one extended regex per line, case-insensitive (prefix `(?c)` for
   case-sensitive, e.g. short uppercase codes). Bound short words so they don't match inside longer ones, and
   prefer `(^|[^[:alnum:]])bob([^[:alnum:]]|$)` over `\bbob\b`: `_` counts as a word character for `\b`, so
   `\bbob\b` misses `notes_bob.md` and `bob_run3`, while the `[:alnum:]` form treats `_ . - @` as separators and is
   plain POSIX (some greps, e.g. `ugrep`, reject `(\b|_)`). Validate new entries with the grep the hook will use
   (`printf x | /usr/bin/grep -qE '<entry>'; echo $?` must print 0 or 1). The user's own name usually stays out, but
   not their *other* accounts that must not show up (e.g. an account from a commit made with the wrong git config).
   - When showing candidates, compare each against the existing denylist and mark it covered or new. Word
     boundaries hide partial matches: a bounded `jane` does not catch the handle `janedoe42`, so list such names as
     new.
   - **Names that are already public in that same role need no entry**: a GitHub handle or org as part of a public
     repo's address, published paper authors. The risk with those is a name tied to something internal (who ran
     which job, file owners, meeting content), which a rule in CLAUDE.md handles better than a blanket block. Explain
     this to the user and let them choose; the denylist is for names and IDs that must never appear.
3. **Optional lists**:
   - `allowlist.txt`: regexes cut from a line before matching, e.g. `Doe et al\.` for a published author. They are
     applied with `perl` (or GNU `sed`), so keep to syntax both understand: `(a|b)`, `[0-9]{2}`, `\b`, `\(`. **End each
     entry with `\b`** or another firm end: the cut happens before the denylist is checked, so a loose entry silently
     hides real hits on the same line (e.g. `Doe,? *\(?(19|20)[0-9]{2}` for "Doe (2020)" also eats "doe 2098" in front
     of a file size). After adding entries, compare `--all` with and without `allowlist.txt` and look at every hit
     that disappears.
   - `exempt_paths.txt`: file-path regexes that are skipped, e.g. `\.bib$`.
   - `public_repos.txt` plus `denylist_public.txt`: words that are fine in private repos but not in public ones,
     such as an internal project codename or internal URL. `public_repos.txt` holds regexes matched against the URL
     of the remote `origin` (e.g. `myname/project(\.git)?$`); in those repos `denylist_public.txt` is checked too, and
     the script says so on stderr.
   Propose entries when step 5 finds hits that are fine (citations, a public maintainer's name in a license). In a
   fork, `--all` skips lines that are unchanged in `upstream/main` (other ref: `GIT_PRIVACY_UPSTREAM`), because
   those are the upstream authors' text.
4. **Install the hook** in each repo the user wants; propose the repos found under their project folders
   (`find <project_dirs> -maxdepth 3 -name .git`, after asking which folders to search). Check first that
   `.git/hooks/pre-commit` and `.git/hooks/commit-msg` don't exist; if one does, ask how to combine them instead of
   overwriting:

   ```bash
   ln -s ~/.config/git-privacy/check.sh <repo>/.git/hooks/pre-commit   # staged lines, new file names, identity
   ln -s ~/.config/git-privacy/check.sh <repo>/.git/hooks/commit-msg   # the commit message
   ```

   The script sees from its name (`commit-msg`) which hook it runs as. A wrapper hook instead of a symlink must pass
   the message file on: `exec ~/.config/git-privacy/check.sh --msg "$1"`. `.git/hooks` is not versioned, so a fresh
   clone needs the links again. Before installing, run `bash ${CLAUDE_SKILL_DIR}/scripts/test_check.sh` once on the
   user's machine; it uses throw-away repos and must end with `0 failed`. Exit 2 from `check.sh` means a setup or
   tool problem (nothing was checked reliably), and git blocks the commit then too.
5. **Test** in each repo without risking a real commit: check that `git config core.hooksPath` is empty (otherwise
   git runs hooks from that folder, not `.git/hooks`), stage a test file with a denylisted word and run the hook
   directly (`.git/hooks/pre-commit`); it must exit 1 with `privacy check: denylisted words found`. Pick the test
   word from the denylist inside the command without printing it. Unstage and delete the test file, then run the
   hook once more on the clean index (`no denylisted words found`). Then run
   `~/.config/git-privacy/check.sh --all` once to find old hits in files that already exist, and go through them with
   the user (replace names by roles such as "a colleague", "the upstream maintainer", or allowlist). Run
   `check.sh --authors` too: it checks the author and committer names and emails of the whole history.
6. **Before every push to a public repo**, run all three and show the output to the user:

   ```bash
   ~/.config/git-privacy/check.sh --range <remote>/main..HEAD   # each commit: lines, file names, message, authors
   python3 <ai-skills>/plugins/compchem/skills/contribute-skill/scripts/check_skill.py <skill-folder>  # for this repo
   git diff --stat <remote>/main..HEAD                          # what is in the push at all
   ```

   Then read the diff for what no list can catch: unpublished results, dates and places that identify people,
   internal procedures. Push only after the user has seen the output and said so.

## Rules

- Never commit or print the contents of the denylist into a repo, a chat log that gets shared, or a PR description.
- Bypassing (`git commit --no-verify`) is the user's decision, case by case. Never do it on your own.
- If the check finds a hit in something already pushed, tell the user: removing it in a new commit leaves it in the
  history. Rewriting public history is their call. The same holds for a denylisted commit author.
- The pre-commit hook checks the configured `user.name`/`user.email` (`git var`), not a `git commit --author=...`
  override; `--range` before the push checks the real authors of each commit.
- When a new person or host comes up in the work, suggest adding them to the denylist.

## Example

Denylist (bounded as recommended in step 2):

```
(^|[^[:alnum:]])jdoe([^[:alnum:]]|$)
Jane Doe
(?c)(^|[^[:alnum:]])GPU7([^[:alnum:]]|$)
```

A staged line `ran it on GPU7 after jdoe's job` stops the commit:

```
privacy check: denylisted words found (file:line:text):
notes/log.md:12:ran it on GPU7 after jdoe's job
```

With `jdoe@example.com` committed as `user.email` by mistake, the same check stops the commit on the identity line:

```
privacy check: denylisted words found (file:line:text):
(identity):0:J Doe <jdoe@example.com>
```
