# agent-policies

## Changes

- Commit and push straight to `main`; don't open PRs in this repo. The
  pre-push hook checks rendering and tests, so let it pass before pushing.
  Push with `git -C <absolute path of this checkout> push origin main`, such as
  `git -C /Users/idonov/.config/agent-policies push origin main`. The installer
  allows exactly that command in Claude Code; `~` or another form needs approval.
- After pushing, run `git -C ~/.config/agent-policies pull --ff-only` so the
  local install updates. Its post-merge hook reruns the installer.
