# agent-policies

## Changes

- Commit and push straight to `main`; don't open PRs in this repo. The
  pre-push hook checks rendering and tests, so let it pass before pushing.
- After pushing, run `git -C ~/.config/agent-policies pull --ff-only` so the
  local install updates. Its post-merge hook reruns the installer.
