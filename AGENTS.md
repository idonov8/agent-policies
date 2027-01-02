# agent-policies

## Changes

- Commit and push straight to `main`; don't open PRs in this repo. The
  pre-push hook checks rendering and tests, so let it pass before pushing.
  Push with `git -C <absolute path of this checkout> push origin main`, such as
  `git -C /Users/idonov/.config/agent-policies push origin main`. The installer
  allows exactly that command in Claude Code; `~` or another form needs approval.
- That command pushes the local `main` branch. From a worktree on another branch,
  push your commits with `git -C <absolute path of the worktree> push origin HEAD:main`
  instead, which needs approval.
- After pushing, run `git -C ~/.config/agent-policies pull --ff-only` so the
  local install updates. Its post-merge hook renders `agents/`, and reruns the
  installer when a `SKILL.md` or a script changed.
