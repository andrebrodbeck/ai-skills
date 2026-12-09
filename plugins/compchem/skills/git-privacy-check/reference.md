# Git privacy check: reference

Background and the format of the list files for the `git-privacy-check` skill. All lists live in
`~/.config/git-privacy/`, next to `check.sh`, never in a repo.

## Why this is needed

- Claude writes many files (notes, logs, plans, commit messages) and copies what it sees: owners in `ls -l` or
  `nvidia-smi` output, names from meeting notes, hostnames from error messages. A rule in CLAUDE.md reduces this but
  doesn't stop it.
- Generic checks (like this repo's `check_skill.py`) catch home paths, emails and keys. They can't know which names
  and hosts are private for you.
- Git history keeps everything once pushed. A check before the commit is the cheap place.
- The denylist itself contains the private words, so it must live outside every repo.

## `denylist.txt`: entry syntax

One extended regex per line, case-insensitive (prefix `(?c)` for case-sensitive, e.g. short uppercase codes). Bound
short words so they don't match inside longer ones, and prefer `(^|[^[:alnum:]])bob([^[:alnum:]]|$)` over
`\bbob\b`: `_` counts as a word character for `\b`, so `\bbob\b` misses `notes_bob.md` and `bob_run3`, while the
`[:alnum:]` form treats `_ . - @` as separators and is plain POSIX (some greps, e.g. `ugrep`, reject `(\b|_)`).
Validate new entries with the grep the hook will use (`printf x | /usr/bin/grep -qE '<entry>'; echo $?` must print 0
or 1).

- When showing candidates, compare each against the existing denylist and mark it covered or new. Word boundaries
  hide partial matches: a bounded `jane` does not catch the handle `janedoe42`, so list such names as new.
- **Names that are already public in that same role need no entry**: a GitHub handle or org as part of a public
  repo's address, published paper authors. The risk with those is a name tied to something internal (who ran which
  job, file owners, meeting content), which a rule in CLAUDE.md handles better than a blanket block. Explain this to
  the user and let them choose; the denylist is for names and IDs that must never appear.

## Optional lists

- `allowlist.txt`: regexes cut from a line before matching, e.g. `Doe et al\.` for a published author. They are
  applied with `perl` (or GNU `sed`), so keep to syntax both understand: `(a|b)`, `[0-9]{2}`, `\b`, `\(`. **End each
  entry with `\b`** or another firm end: the cut happens before the denylist is checked, so a loose entry silently
  hides real hits on the same line (e.g. `Doe,? *\(?(19|20)[0-9]{2}` for "Doe (2020)" also eats "doe 2098" in front
  of a file size). After adding entries, compare `--all` with and without `allowlist.txt` and look at every hit that
  disappears.
- `exempt_paths.txt`: file-path regexes that are skipped, e.g. `\.bib$`.
- `public_repos.txt` plus `denylist_public.txt`: words that are fine in private repos but not in public ones, such as
  an internal project codename or internal URL. `public_repos.txt` holds regexes matched against the URL of the
  remote `origin` (e.g. `myname/project(\.git)?$`); in those repos `denylist_public.txt` is checked too, and the
  script says so on stderr.

Propose entries when step 5 finds hits that are fine (citations, a public maintainer's name in a license). In a fork,
`--all` skips lines that are unchanged in `upstream/main` (other ref: `GIT_PRIVACY_UPSTREAM`), because those are the
upstream authors' text.
