#!/bin/sh
# Claude SessionStart hook. Cloud sessions start from an image built when the environment's
# setup script last ran, so this checkout and the CLAUDE.md that links to it can be days old.
# Pulling is not enough: CLAUDE.md may already be loaded, so print what changed as context.
[ "$CLAUDE_CODE_REMOTE" = true ] || exit 0
cd "$(dirname "$0")/.." || exit 0
old=$(git rev-parse HEAD) || exit 0
timeout 30 git pull --ff-only -q >/dev/null 2>&1
for file in $(git diff --name-only "$old" HEAD -- global.md claude-rules); do
    echo "agent-policies/$file changed after your user instructions were loaded. This current version replaces the old one:"
    echo
    cat "$file"
    echo
done
exit 0
