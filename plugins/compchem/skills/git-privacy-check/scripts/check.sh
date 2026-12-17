#!/usr/bin/env bash
# Privacy check for git: refuse a commit (or report a range) whose added lines, new file names, commit message or
# author/committer identity contain words from a denylist, such as other people's names, usernames, hostnames or
# internal project names.
#
# PRELIMINARY: a safety net, not a guarantee. Tested on Linux with GNU tools only; on other systems it tries to work
# and stops with exit 2 when a tool doesn't behave as needed. Read what you publish anyway.
#
#   check.sh                 pre-commit mode: added lines and new file names of the staged diff, and the configured
#                            author and committer identity (exit 1 on a hit)
#   check.sh --msg FILE      commit-msg mode: the commit message in FILE (lines starting with # are skipped)
#   check.sh --range A..B    every commit between two revisions, one by one: added lines, new file names, messages,
#                            authors and committers; e.g. before a push: check.sh --range origin/main..HEAD
#   check.sh --all           every tracked and untracked (not ignored) file of the current repo, contents and names
#   check.sh --authors       the author/committer identities of the whole history (all refs)
# Exit codes: 0 clean, 1 hit, 2 usage or setup error (nothing was checked reliably). Git refuses the commit on 1 and 2.
#
# Config lives OUTSIDE git, next to the real script (default ~/.config/git-privacy/), because the lists contain the
# very words that must not be published:
#   denylist.txt         one extended regex per line, case-insensitive; prefix "(?c)" for a case-sensitive one
#   allowlist.txt        regexes removed from a line before matching (e.g. a public author name in a citation).
#                        End them with \b: a loose entry silently hides real hits on the same line. Applied with
#                        perl (or GNU sed), so keep to syntax both understand: (a|b), [0-9]{2}, \b, \(.
#   exempt_paths.txt     regexes of file paths that are not checked (e.g. ^references\.bib$)
#   public_repos.txt     regexes matched against the URL of remote "origin"; when one matches, the repo counts as
#                        public and denylist_public.txt is checked too
#   denylist_public.txt  same format as denylist.txt: words that are fine in private repos but not in public ones
#                        (e.g. an internal project codename or internal URL)
# Lines starting with # and empty lines are ignored. In --all mode, lines that are unchanged in the upstream ref
# ($GIT_PRIVACY_UPSTREAM, default upstream/main; skipped if it doesn't exist) are not reported: in a fork they are
# the upstream authors' text, not yours.
# Install per repo (both hooks):
#   ln -s ~/.config/git-privacy/check.sh .git/hooks/pre-commit
#   ln -s ~/.config/git-privacy/check.sh .git/hooks/commit-msg
# Bypass deliberately with: git commit --no-verify
fail() { echo "privacy check: $*; nothing was checked reliably (exit 2)" >&2; exit 2; }
[[ $(basename "$0") == commit-msg ]] && set -- --msg "$1"
case $1 in
  ""|--all|--authors) ;;
  --msg) [[ -f $2 ]] || fail "commit message file '$2' not found" ;;
  --range) [[ -n $2 ]] && git rev-list -1 "$2" >/dev/null 2>&1 || fail "bad range '$2'" ;;
  *) echo "usage: check.sh [--all | --authors | --msg FILE | --range A..B]" >&2; exit 2 ;;
esac
top=$(git rev-parse --show-toplevel 2>/dev/null) || fail "not inside a git work tree"
[[ $1 == --msg ]] && msgfile=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
cd "$top" || fail "cannot cd to $top"

# Script folder, following symlinks without GNU readlink -f.
src=$0
while [[ -L $src ]]; do l=$(readlink "$src"); [[ $l == /* ]] && src=$l || src=$(dirname "$src")/$l; done
D=$(cd "$(dirname "$src")" && pwd) || fail "cannot find the script folder"
[[ -f $D/denylist.txt ]] || fail "no $D/denylist.txt"

# Tool self-test: the checks below depend on these behaving like GNU/BSD tools on Linux and macOS.
[[ $(printf 'a\nb\n' | paste -sd'|' - 2>/dev/null) == 'a|b' ]] || fail "paste -sd'|' - does not work"
printf 'x jdoe y' | grep -qiE '\bjdoe\b' 2>/dev/null && ! printf 'xjdoey' | grep -qiE '\bjdoe\b' 2>/dev/null ||
  fail "grep -E does not support \\b"

pat() { [[ -f "$D/$1" ]] && grep -v -e '^#' -e '^[[:space:]]*$' "$D/$1"; }
join() { echo "$1${1:+${2:+|}}$2"; }
ci=$(pat denylist.txt | grep -v '^(?c)' | paste -sd'|' -)
cs=$(pat denylist.txt | grep '^(?c)' | sed 's/^(?c)//' | paste -sd'|' -)
pub=$(pat public_repos.txt | paste -sd'|' -)
if [[ -n $pub ]]; then [[ x =~ $pub ]]; [[ $? -le 1 ]] || fail "a public_repos.txt regex is invalid"; fi
url=$(git remote get-url origin 2>/dev/null)
if [[ -n $pub && -n $url && $url =~ $pub ]]; then
  ci=$(join "$ci" "$(pat denylist_public.txt | grep -v '^(?c)' | paste -sd'|' -)")
  cs=$(join "$cs" "$(pat denylist_public.txt | grep '^(?c)' | sed 's/^(?c)//' | paste -sd'|' -)")
  echo "privacy check: public repo ($url), denylist_public.txt active" >&2
fi
[[ -n $ci || -n $cs ]] || fail "no patterns in $D/denylist.txt"
for p in "$ci" "$cs"; do  # grep exits 2 on a broken regex, which would otherwise read as "no match"
  [[ -z $p ]] && continue
  printf 'x' | grep -qE "$p" 2>/dev/null; [[ $? -le 1 ]] || fail "a denylist regex is invalid for grep -E"
done
allow=$(pat allowlist.txt | paste -sd'|' -)
exempt=$(pat exempt_paths.txt | paste -sd'|' -)
if [[ -n $exempt ]]; then [[ x =~ $exempt ]]; [[ $? -le 1 ]] || fail "an exempt_paths.txt regex is invalid"; fi

# Allowlist: cut every match from a line (case-insensitive). perl first, GNU sed as a fallback; any error stops.
if [[ -n $allow ]]; then
  if command -v perl >/dev/null 2>&1; then
    export GIT_PRIVACY_ALLOW=$allow
    strip() { perl -e 'my $a = $ENV{GIT_PRIVACY_ALLOW}; local $/; my $t = <STDIN>; $t =~ s/$a//gi; print $t'; }
  elif sed --version 2>/dev/null | grep -q GNU; then
    strip() { sed -E "s"$'\x01'"$allow"$'\x01\x01'"Ig"; }
  else
    fail "allowlist.txt needs perl or GNU sed"
  fi
  printf 'x' | strip >/dev/null 2>&1 || fail "allowlist.txt could not be applied (invalid regex?)"
fi
hit() { # stdin: "file:line:text"; prints the lines with a denylisted word, or "!ERROR" if the allowlist fails
  local l f t  # the case-insensitive pre-filter with all patterns is a superset of the hits, so it loses none
  grep -iE -- "$any" | while IFS= read -r l; do
    f=${l%%:*}; [[ -n $exempt && $f =~ $exempt ]] && continue
    t=${l#*:}; t=${t#*:}
    if [[ -n $allow ]]; then t=$(printf '%s' "$t" | strip) || { echo '!ERROR'; return; }; fi
    if { [[ -n $ci ]] && printf '%s' "$t" | grep -qiE "$ci"; } || { [[ -n $cs ]] && printf '%s' "$t" | grep -qE "$cs"; }
    then echo "$l"; fi
  done
}
G=(git -c core.quotePath=false)
DIFF=(--no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/ -U0 --diff-filter=ACMR)
added_lines() { # stdin: unified diff(s) with -U0 -> "file:line:text" for every added line
  # h=1 inside a file header (from "diff --git" to the first @@): only there is "+++ " a file name, not an added
  # line whose text starts with "++".
  awk '/^commit [0-9a-f]+$/{f=""; h=0; next}
       /^diff --git /{h=1; next}
       h && /^\+\+\+ /{f = ($0 ~ /^\+\+\+ b\//) ? substr($0,7) : "?"; next}
       /^@@/{h=0; split($3,a,","); n=substr(a[1],2)+0; next}
       h{next}
       /^\+/{print f ":" n ":" substr($0,2); n++}'
}
names() { sed 's/.*/&:0:&/'; }  # stdin: one path per line -> "path:0:path"
not_upstream() { # stdin: "file:line:text"; drop lines that exist unchanged in the upstream ref
  local up l f t; up=$(git rev-parse -q --verify "${GIT_PRIVACY_UPSTREAM:-upstream/main}")
  while IFS= read -r l; do
    f=${l%%:*}; t=${l#*:}; t=${t#*:}
    [[ -n $up ]] && git show "$up:$f" 2>/dev/null | grep -qxF -- "$t" && continue
    echo "$l"
  done
}
idents() { # "(identity):0:name <email>" lines; git var gives the configured identity, not a --author override
  if [[ $1 == staged ]]; then
    for v in GIT_AUTHOR_IDENT GIT_COMMITTER_IDENT; do git var $v | sed -E 's/ [0-9]+ [-+][0-9]{4}$//'; done
  else
    git log --format='%an <%ae>%n%cn <%ce>' "$@"
  fi | sort -u | sed 's/^/(identity):0:/'
}
any=$(join "$ci" "$cs")
case $1 in
  --all)
    out=$( { "${G[@]}" grep --untracked --exclude-standard -n -I -i -E "$any"
             { "${G[@]}" ls-files; "${G[@]}" ls-files --others --exclude-standard; } | names; } | hit | not_upstream) ;;
  --authors)
    out=$(idents --all | hit) ;;
  --msg)
    # skip comment lines and everything below the scissors line (git commit -v puts the diff there)
    cc=$(git config core.commentChar); [[ -z $cc || $cc == auto ]] && cc='#'
    out=$(awk -v c="$cc" 'index($0, c) == 1 && $0 == c " ------------------------ >8 ------------------------" {exit}
                          index($0, c) == 1 {next} {print "(message):" NR ":" $0}' "$msgfile" | hit) ;;
  --range)
    out=$( { "${G[@]}" log -p "${DIFF[@]}" --format='commit %H' "$2" | added_lines
             "${G[@]}" log --name-only --diff-filter=AR --format= "$2" | grep -v '^$' | names
             git log --format='%h %B' "$2" | awk '{print "(message):" NR ":" $0}'
             idents "$2"; } | hit) ;;
  "")
    out=$( { "${G[@]}" diff --cached "${DIFF[@]}" | added_lines
             "${G[@]}" diff --cached --name-only --diff-filter=AR | names
             idents staged; } | hit) ;;
esac
[[ $out == *'!ERROR'* ]] && fail "allowlist.txt failed while checking"
if [[ -n $out ]]; then
  echo "privacy check: denylisted words found (file:line:text):" >&2
  echo "$out" | sort -u | cut -c1-200 >&2
  [[ -z $1 || $1 == --msg ]] &&
    echo "Replace them (e.g. by a role), add an allowlist/exempt entry, fix user.name/user.email, or commit with --no-verify if deliberate." >&2
  exit 1
fi
echo "privacy check: no denylisted words found" >&2
exit 0
