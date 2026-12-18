# Auto mode rules: example block

An example `autoMode` block for the `claude-auto-mode-rules` skill (steps 2 to 5). Normally `/auto-mode-setup` drafts
most `environment` entries; use this block for the entries its draft lacks, or as a template when the command isn't
available. Entries are prose sentences, not patterns, and `"$defaults"` comes first in every list. The `environment`
labels *Source control*, *Repository visibility* and *Host containment* follow slots of the built-in defaults
(`claude auto-mode defaults`); *Additional context* is the catch-all label from the docs' template. The `soft_deny`
entries fit shared machines without a scheduler, where other users' jobs and folders are visible; keep only those
that match the user's machines, and replace every `<...>` with the user's own facts.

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
    "**Host containment**: <the machines the user works on, how they are reached, whether other users' jobs run there, and whether a batch scheduler is used>.",
    "**Additional context**: <folders shared between machines, if any; deleting or overwriting files there affects every machine that mounts them>."
  ]
}
```

`hard_deny` blocks even when the user asks (pushing to someone else's repo, deleting shared data); `soft_deny` gives
way to a clear request naming the action; `allow` entries are exceptions to `soft_deny`. For a boundary that a command
pattern can express, `permissions.deny` (never) or `permissions.ask` (a person confirms) is firmer, because those are
checked before the classifier. Read the exact semantics of each list on the docs page before relying on them.
