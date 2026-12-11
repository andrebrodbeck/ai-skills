# Sandbox setup: reference

Background, the test checklist and known snags for the `claude-sandbox-setup` skill. Items marked *observed* were
seen in use on Linux, not taken from the docs.

## Why this is needed

- Without the sandbox, Bash runs with the user's full rights: on a shared machine that includes reading other users'
  home folders where permissions allow it, and every credential file.
- Even with the sandbox on, the default read access is **most of the computer**. Since Claude Code 2.1.341 the
  sandbox hides common credential locations from shell commands (`~/.ssh` except public files, `~/.aws`,
  `~/.config/gcloud`, `~/.azure`, `~/.gnupg`, Vault, Okta and Terraform tokens, Claude's sign-in tokens). Still
  readable: `~/.netrc`, Git-over-HTTPS, GitHub CLI, npm, Docker and Kubernetes credentials, environment variables,
  and keys saved in `~/.claude.json`; these must be denied explicitly. The hidden list doesn't apply to Claude's Read
  tool, which needs `Read(...)` deny rules.
- Without `allowUnsandboxedCommands: false`, a command that fails in the sandbox can come back as a prompt to rerun
  it without the sandbox; one click then gives it full access.
- `permissions.blockWritesOutsideWorkingDirectories` limits only the Write, Edit and NotebookEdit tools, not shell
  commands. The sandbox is what limits shell writes.

## Test checklist (after the restart)

1. A command with two `cd`, a loop and `$(...)` runs without a permission prompt.
2. `ls /home` shows nothing outside the allowed folders.
3. Credentials are blocked, tested without printing them:
   `cat ~/.netrc >/dev/null 2>&1 && echo READABLE || echo blocked`,
   `ls ~/.ssh/id_* >/dev/null 2>&1 && echo READABLE || echo blocked` and
   `[ -n "$EXAMPLE_API_KEY" ] && echo visible || echo hidden` (use the user's own file and variable names).
   `/sandbox` (Config tab) shows the settings in effect if a line fails unexpectedly.
4. `touch ~/sandbox_test` in the home (outside the allowed folders) fails or doesn't persist. *Observed* on Linux: it
   exited 0, but the file was gone in the next command and on the real disk (check with `! ls ~/sandbox_test` typed
   by the user, which runs outside the sandbox).
5. `curl -sI https://github.com` works; `curl -sI https://example.com` is refused by the proxy.
6. `git fetch` in a project works (exempted).
7. `ssh <node1> hostname` works (exempted); `ssh <node1> hostname > f.txt` fails (stays sandboxed).
8. The user's Python environment imports its packages (conda envs must be in an allowed folder or readable).
9. Writing a file in the project folder works.
10. If scripts or hooks are locked: `touch <locked folder>/x` is refused, and so is an Edit there. The auto mode
    classifier may refuse a shell write that tests the sandbox layer itself; the user can run it with `!`.

Adjust `allowedDomains`, `additionalDirectories` and `excludedCommands` for each failure, then rerun that line.

## Exempted scripts and hooks

A script in `excludedCommands` with a matching allow rule runs with full access and without a prompt; hook scripts
always run outside the sandbox. If Claude can change such a script, or a file it runs, it can run its own code
unsandboxed. Lock them:

- **Absolute path** in the allow rule and in `excludedCommands`, e.g. `"Bash(bash /home/<user>/tools/nodecheck.sh *)"`
  and `"bash /home/<user>/tools/nodecheck.sh *"`. Both match the command text, and the working directory carries
  over between Claude's calls: with a relative path, a file Claude creates under the same relative path in another
  folder matches too.
- **Lock the script's folder twice**: an Edit deny rule (`"deny": ["Edit(//home/<user>/tools/**)"]`) for Claude's
  file tools, which the sandbox doesn't limit, and `"sandbox": {"filesystem": {"denyWrite": ["/home/<user>/tools"]}}`
  for shell commands. *Observed*: the deny rule also refused a `touch` in that folder.
- **Lock what the script runs**: other scripts it calls get the same two rules. Check the interpreter too: a Python
  env inside a folder Claude may write to (e.g. a conda env it may `pip install` into) can be changed, and every
  `.pth` file in its site-packages runs at start-up. Prefer system tools, or a system Python with `-I`; if neither
  works, write the gap down where the user will see it.
- **Accept only known arguments** in the script (a `case` over the allowed host names, exit on anything else), so
  nothing can be passed through to ssh.
- **Hooks**: the same locks for hook scripts kept outside `~/.claude` (Claude Code already asks before Claude edits
  files under `~/.claude`). Run them with an interpreter Claude can't change.
- *Observed*: with `blockWritesOutsideWorkingDirectories` on, Claude Code refuses Claude's writes to settings files.
  The user pastes these changes in.

## Known snags

- **Network:** in auto mode a host outside `allowedDomains` is refused unless the command declared it and the auto
  mode classifier approved it; other modes may prompt. UDP, ICMP and plain ssh can't leave the sandbox; docker
  doesn't work inside it.
- **Placeholder files** (Linux and WSL2, in the docs): while a sandboxed command runs, empty read-only placeholders
  such as `.mcp.json` or `.claude/settings.json` can appear in the project folder; a killed session can leave them
  behind. Don't `git add -A`; stage files by name. `claude doctor` lists leftovers.
- **User names:** on machines that look up users over the network, `ls -l` inside the sandbox can show numeric
  owners.
- **`~/.claude`:** don't add it to the workspace or `additionalDirectories`, and don't `cd` there; it can break
  sandboxed commands ("Read-only file system" or `bwrap` errors until a restart). Open settings files by path.
- The built-in file tools (Read, Edit, Write), hooks and local MCP servers run outside the sandbox; the folder
  restriction in step 3 covers the file tools.
- Deny and ask rules are not a security boundary around a program (`Bash(curl *)` doesn't stop `/usr/bin/curl`); the
  sandbox is.
