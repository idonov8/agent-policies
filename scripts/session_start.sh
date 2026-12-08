#!/bin/sh
# Claude SessionStart hook. Cloud sessions start from an image built when the environment's
# setup script last ran, so this checkout and the CLAUDE.md that links to it can be days old.
[ "$CLAUDE_CODE_REMOTE" = true ] || exit 0
cd "$(dirname "$0")/.." || exit 0
old=$(git rev-parse HEAD) || exit 0
skills=$HOME/.claude/skills
before=$(ls "$skills" 2>/dev/null)
timeout 30 git pull --ff-only -q >/dev/null 2>&1
timeout 60 python3 scripts/install.py >/dev/null 2>&1
for name in $(ls "$skills" 2>/dev/null); do
    echo "$before" | grep -qx "$name" && continue
    echo "New skill \"$name\" was installed after your skills list was loaded, so it may be missing from it. When it applies, read $skills/$name/SKILL.md and follow it."
done
for file in $(git diff --name-only "$old" HEAD -- global.md); do
    echo "agent-policies/$file changed after your user instructions were loaded. This current version replaces the old one:"
    echo
    cat "$file"
    echo
done
exit 0
