#!/usr/bin/env bash
# Tests for check.sh, in throw-away repos under a temp folder (no real config is touched).
#   bash test_check.sh            -> prints one line per case and "N passed, M failed"; exit 1 if any failed
here=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d); trap 'cd /; rm -rf "$T"' EXIT
C=$T/cfg; mkdir "$C"; cp "$here/check.sh" "$C/"; chmod +x "$C/check.sh"
export GIT_CONFIG_GLOBAL=$T/gitconfig GIT_CONFIG_NOSYSTEM=1  # no user git settings leak into the tests
git config --global init.defaultBranch main
git config --global user.name Me; git config --global user.email me@example.com
lists() { # reset the lists to the defaults used by most cases
  printf '%s\n' '\bjdoe\b' '(?c)\bGPU7\b' > "$C/denylist.txt"
  printf '%s\n' 'Doe,? *\(?(19|20)[0-9]{2}\b' > "$C/allowlist.txt"
  printf '%s\n' '\.bib$' > "$C/exempt_paths.txt"
  printf '%s\n' 'example/public-repo(\.git)?$' > "$C/public_repos.txt"
  printf '%s\n' '\bcodename\b' > "$C/denylist_public.txt"
}
pass=0; failn=0
check() { # check <name> <expected exit> <grep pattern expected in output, or ""> <command...>
  local name=$1 want=$2 re=$3; shift 3
  "$@" > "$T/out" 2>&1; local got=$?
  if [[ $got == "$want" ]] && { [[ -z $re ]] || grep -qE -- "$re" "$T/out"; }; then
    pass=$((pass+1)); echo "ok    $name"
  else
    failn=$((failn+1)); echo "FAIL  $name (exit $got, want $want; output:)"; sed 's/^/        /' "$T/out"
  fi
}
newrepo() { cd "$T" && rm -rf repo && git init -q repo && cd repo && echo base > base.txt && git add . &&
            git commit -qm base --no-verify; }
stage() { printf '%s\n' "$2" > "$1"; git add -- "$1"; }

lists; newrepo
stage a.txt 'ran on GPU7';                check "staged word"                 1 'a.txt:1:ran on GPU7' "$C/check.sh"
stage a.txt 'ran on gpu7';                check "case-sensitive entry"        0 '' "$C/check.sh"
stage a.txt 'see Doe (2020)';             check "allowlisted citation"        0 '' "$C/check.sh"
stage a.txt 'see Doe (2020) and jdoe';    check "allowlist cuts only its part" 1 'jdoe' "$C/check.sh"
stage a.txt 'jdoe 2098315 bytes';         check "allowlist \\b: no cut into numbers" 1 'jdoe 2098315' "$C/check.sh"
stage refs.bib 'jdoe';                    check "exempt path"                 1 'a.txt' "$C/check.sh"
git rm -q --cached a.txt refs.bib; rm -f a.txt refs.bib
stage notes-jdoe.md 'nothing here';       check "new file name"               1 'notes-jdoe.md:0:notes-jdoe.md' "$C/check.sh"
git rm -q --cached notes-jdoe.md; rm notes-jdoe.md
git config user.email jdoe@example.com;   check "identity in pre-commit"      1 '\(identity\):0:Me <jdoe@example.com>' "$C/check.sh"
git config user.email me@example.com
printf 'Rerun after jdoe freed it\n# jdoe in a comment line\n' > "$T/msg"
check "commit message (--msg)"            1 '\(message\):1:Rerun after jdoe' "$C/check.sh" --msg "$T/msg"
printf 'fine message\n# jdoe in a comment line\n' > "$T/msg"
check "message comment lines skipped"     0 '' "$C/check.sh" --msg "$T/msg"
ln -s "$C/check.sh" .git/hooks/commit-msg; ln -s "$C/check.sh" .git/hooks/pre-commit
stage b.txt 'clean'
git commit -qm 'thanks jdoe' >/dev/null 2>&1; check "commit-msg hook blocks" 0 '' test "$(git rev-list --count HEAD)" = 1
git commit -qm 'clean msg' >/dev/null 2>&1;  check "hooks pass a clean commit" 0 '' test "$(git rev-list --count HEAD)" = 2
rm .git/hooks/commit-msg .git/hooks/pre-commit

# user diff settings must not break the parsing
git config diff.noprefix true; stage c.txt 'jdoe';      check "diff.noprefix"   1 'c.txt:1:jdoe' "$C/check.sh"
git config --unset diff.noprefix; git config diff.mnemonicPrefix true
                                                         check "diff.mnemonicPrefix" 1 'c.txt:1:jdoe' "$C/check.sh"
git config --unset diff.mnemonicPrefix; git config diff.external /bin/true
                                                         check "diff.external"   1 'c.txt:1:jdoe' "$C/check.sh"
git config --unset diff.external; git rm -q --cached c.txt; rm c.txt
# diff and message edge cases: an added line starting with ++, the commit -v scissors line, core.commentChar
stage d.txt '++ jdoe';                    check "added line starting with ++"  1 'd.txt:1:\+\+ jdoe' "$C/check.sh"
git rm -q --cached d.txt; rm d.txt
echo 'jdoe was here' > old.txt; git add old.txt; git commit -qm old --no-verify; : > old.txt; git add old.txt
printf 'remove a name\n# ------------------------ >8 ------------------------\n# Do not modify or remove the line above.\ndiff --git a/old.txt b/old.txt\n-jdoe was here\n' > "$T/msg"
check "commit -v: diff below scissors ignored" 0 '' "$C/check.sh" --msg "$T/msg"
git config core.commentChar ';'
printf 'remove a name\n; ------------------------ >8 ------------------------\n-jdoe was here\n; jdoe in a comment\n' > "$T/msg"
check "commit -v with core.commentChar"  0 '' "$C/check.sh" --msg "$T/msg"
git config --unset core.commentChar; git commit -qm 'emptied' --no-verify

# --range: every commit, not only the end points
git tag start
echo 'owner: jdoe' > log.md; git add log.md; git commit -qm 'add log' --no-verify
echo 'owner: a colleague' > log.md; git add log.md; git commit -qm 'fix log' --no-verify
check "range: name added then removed"    1 'log.md:1:owner: jdoe' "$C/check.sh" --range start..HEAD
git commit -q --allow-empty -m 'mention GPU7 here' --no-verify
check "range: commit message"             1 '\(message\):.*GPU7' "$C/check.sh" --range start..HEAD
git commit -q --allow-empty -m 'x' --author='J Doe <jdoe@example.com>' --no-verify
check "range: commit author"              1 '\(identity\):0:J Doe <jdoe@example.com>' "$C/check.sh" --range start..HEAD
check "--authors"                         1 'J Doe' "$C/check.sh" --authors
check "bad range"                         2 'bad range' "$C/check.sh" --range nope..HEAD
check "bad argument"                      2 'usage' "$C/check.sh" --foo

# --all from a subfolder, upstream skip, public-only list
cd "$T" && rm -rf up repo && git init -q up && cd up && printf 'upstream text by jdoe\n' > a.txt && git add . &&
  git commit -qm init --no-verify && cd "$T" && git clone -q up repo 2>/dev/null && cd repo &&
  git remote rename origin upstream
echo 'my note on jdoe' >> a.txt; mkdir -p sub; echo 'docs/codename-notes' > sub/p.txt
check "--all from subfolder, upstream skip" 1 '^a.txt:2:my note on jdoe' bash -c "cd sub && '$C/check.sh' --all"
check "--all: upstream line not reported"   0 '' bash -c "! '$C/check.sh' --all 2>&1 | grep -q 'a.txt:1:'"
check "private repo: internal word allowed"  0 '' bash -c "'$C/check.sh' --all 2>&1 | grep -q 'codename' && exit 1 || exit 0"
git remote add origin https://github.com/example/public-repo.git
check "public repo: internal word blocked"   1 'sub/p.txt:1:docs/codename-notes' "$C/check.sh" --all
echo 'müller' >> "$C/denylist.txt"; echo x > notes-müller.md
check "--all: non-ASCII file name"        1 'notes-müller.md:0:notes-müller.md' "$C/check.sh" --all
rm notes-müller.md; lists
echo 'github.com/example/(repo' >> "$C/public_repos.txt"
check "broken public_repos entry"         2 'public_repos' "$C/check.sh" --all
lists

# fail loudly instead of passing silently
lists; echo 'Doe(' >> "$C/allowlist.txt"
check "broken allowlist entry"            2 'allowlist' "$C/check.sh" --all
lists; echo 'jdoe(' >> "$C/denylist.txt"
check "broken denylist entry"             2 'denylist regex is invalid' "$C/check.sh" --all
lists; printf '# only a comment\n' > "$C/denylist.txt"; : > "$C/denylist_public.txt"
check "empty denylist"                    2 'no patterns' "$C/check.sh" --all
rm "$C/denylist.txt"
check "missing denylist"                  2 'no .*denylist.txt' "$C/check.sh" --all
lists
# Simulated non-GNU system: no perl, a sed without GNU --version; the allowlist can't be applied safely.
B=$T/bin; mkdir "$B"
for t in git bash grep awk sort cut paste dirname basename readlink tr cat head env sed; do
  ln -s "$(command -v $t)" "$B/$t"; done
rm "$B/sed"; printf '#!/bin/sh\ncase "$1" in --version) exit 1;; esac\nexec %s "$@"\n' "$(command -v sed)" > "$B/sed"
chmod +x "$B/sed"
check "no perl, no GNU sed: allowlist"    2 'needs perl or GNU sed' env PATH="$B" "$C/check.sh" --all
: > "$C/allowlist.txt"
check "no perl, no GNU sed: no allowlist" 1 'my note on jdoe' env PATH="$B" "$C/check.sh" --all
# BSD-style paste that needs a file operand: our calls pass "-", so it works
rm "$B/paste"; printf '#!/bin/sh\nfor a; do last=$a; done\ncase "$last" in -*|"") [ "$last" = - ] || { echo usage >&2; exit 1; };; esac\nexec %s "$@"\n' "$(command -v paste)" > "$B/paste"
chmod +x "$B/paste"
check "BSD-style paste"                   1 'my note on jdoe' env PATH="$B" "$C/check.sh" --all
lists

echo "$pass passed, $failn failed"
[[ $failn == 0 ]]
