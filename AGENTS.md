# agent-policies

`~/.config/agent-policies` is the live checkout that every agent reads through
symlinks. A PR merged on GitHub does not reach it on its own.

- After you merge a PR in this repo, run
  `git -C ~/.config/agent-policies pull --ff-only`. The `post-merge` hook then
  re-renders and reinstalls skills. If the pull fails because of local edits,
  tell Ido instead of stashing or resetting them.
