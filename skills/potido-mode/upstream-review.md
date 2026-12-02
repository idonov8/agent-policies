# pstack upstream review

Goal: tell Ido what changed in pstack since the last review, and whether
potido-mode has diverged from it. A T3 scheduled task runs this weekly. Each run
gets its own thread, and Ido replies there to act on the report.

Work in `~/.config/agent-policies`. Run `git pull --ff-only`. If that fails
because of local changes, report it and continue on the local copy. Never
stash, reset, or discard Ido's work.

## 1. Find the new commits

1. Read `skills/potido-mode/upstream.json`.
2. Clone `repo` with `--filter=blob:none` into your scratch directory, or fetch
   it if it's already there. Let `<new>` be the newest `main` commit that
   touches `path`.
3. If `git rev-list --count <reviewed_commit>..<new> -- pstack` prints 0, reply
   "No pstack changes since `<reviewed_version>` (`<reviewed_on>`)." and stop.

## 2. Read the changes

Read `git log --reverse <reviewed_commit>..<new> -- pstack` and the diff. If the
diff is too large to read in one pass, split it by folder across subagents and
merge their summaries.

## 3. Report in this thread

Open with one line: the version range and the verdict.

**What changed.** A table grouped by area: principles, poteto-mode (index,
non-negotiables, `worker.md`), playbooks, other skills (added, removed,
renamed), and docs. Give one row per change. Say what it changes for Ido and
link the commit as `https://github.com/cursor/plugins/commit/<sha>`. Skip
typo-only and formatting-only commits, and give their count.

**Divergence.** Check every override and added principle in
`skills/potido-mode/SKILL.md` against the changes. Flag each case of:

- An upstream change that now covers, contradicts, or overlaps an added
  principle. Check Laziness Protocol and Redesign from First Principles against
  Count Cost in Agent Time first.
- An upstream change to something an override relies on: the `worker.md`
  kickoff line, the Principles index format, the PR body format, the
  `installed_plugins.json` lookup, or the skills named in "Missing skills".
- An override that no longer works because a path or name is gone.
- An override that now replaces upstream behavior instead of adding to it. That
  is the signal to consider forking.

**Installed version.** Check both installed copies against upstream. The
Claude Code plugin's `version` is in `~/.claude/plugins/installed_plugins.json`,
compared with upstream `pstack/.cursor-plugin/plugin.json`. The copy for other
agents records its commit in `~/.local/share/pstack/current/.upstream-commit`.
If either is behind, say so.

End with a verdict and the actions waiting on Ido:

- **In sync.** Nothing to do.
- **Needs overlay edit.** Show the proposed diff to `potido-mode/SKILL.md`.
- **Consider forking.** Say which overrides replace upstream behavior.

## 4. Record the review

Don't edit `potido-mode/SKILL.md`. Ido decides on overlay edits in this thread.

If the verdict is "In sync", set `reviewed_commit`, `reviewed_version`, and
`reviewed_on` in `upstream.json`, then commit and push to `main` with the
message `Review pstack <old version>..<new version>`. Otherwise leave
`upstream.json` alone, so next week's run raises the open items again.
