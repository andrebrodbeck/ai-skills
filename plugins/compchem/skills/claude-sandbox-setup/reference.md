# Sandbox setup: reference

Background, the test checklist and known snags for the `claude-sandbox-setup` skill. Items marked *observed* were
seen in use on Linux, not taken from the docs.

## Why this is needed

- Without the sandbox, Bash runs with the user's full rights: on a shared machine that includes reading other users'
  home folders where permissions allow it, and every credential file.
- Even with the sandbox on, the default read access is the **whole computer**, including `~/.ssh` and
  `~/.aws/credentials`. Credentials must be denied explicitly.
- `permissions.blockWritesOutsideWorkingDirectories` limits only the Write, Edit and NotebookEdit tools, not shell
  commands. The sandbox is what limits shell writes.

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
