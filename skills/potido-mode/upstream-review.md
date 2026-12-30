# pstack weekly update and review

Goal: update pstack for Claude Code on all of Ido's machines, then tell Ido once
what changed since the last review and whether potido-mode has diverged from it.
A T3 scheduled task on one machine, the coordinator, runs this weekly; the
README's "Schedule the weekly pstack update" says how to set it up. Each run gets
its own thread, and Ido replies there to act on the report.

If your brief says to follow only "Update one machine", do that section and stop.
Otherwise you are the coordinator: start at step 1.

Work in `~/.config/agent-policies`. Run `git pull --ff-only`. If that fails
because of local changes, report it and continue on the local copy. Never
stash, reset, or discard Ido's work.

## Update one machine

You are a subthread on one machine. Do the `git pull --ff-only` above, then
update the Claude Code plugin. For `~/.claude` and for every `~/.claude-<name>`
folder that holds a `.claude.json`, run these with `CLAUDE_CONFIG_DIR` unset for
`~/.claude` and set to the folder otherwise:

```sh
claude plugin marketplace update cursor-plugins
claude plugin update pstack@cursor-plugins
```

Note each folder's `version` in `plugins/installed_plugins.json` before and
after. If every update worked, record the run, so the installer can tell a
machine that the weekly run doesn't reach:

```sh
mkdir -p ~/.local/state/agent-policies
date -u +%FT%TZ > ~/.local/state/agent-policies/pstack-review-last-run
```

Then check the copy for other agents: its commit is in
`~/.local/share/pstack/current/.upstream-commit`, and every skill in it should be
linked in `~/.agents/skills`, except names that `skills/` in this repo also has.

Reply to the coordinator with only the machine name, each folder's version before
and after, the `.upstream-commit`, and anything that failed or is missing. Don't
review the changes, edit files in this repo, commit, or message Ido.

## 1. Update every machine

1. List the linked machines with `t3_environment_links`. The run covers this
   machine and every linked one.
2. On each, find the `agent-policies` project with `t3_project_list`.
3. Start one `delegate_task` per machine, all before you wait for any, with that
   machine's `environmentId` and `projectId` as the target (leave out
   `environmentId` for this machine) and this task: `Follow only the "Update one
   machine" section of skills/potido-mode/upstream-review.md in
   ~/.config/agent-policies.`
4. Collect every reply before you report.

A machine that is offline, has an expired link, lacks the project, or fails goes
in the report by name; continue with the others. If no other machine is linked,
say that too. Don't start a second report thread anywhere.

## 2. Find the new commits

1. Read `skills/potido-mode/upstream.json`.
2. Clone `repo` with `--filter=blob:none` into your scratch directory, or fetch
   it if it's already there. Let `<new>` be the newest `main` commit that
   touches `path`.
3. If `git rev-list --count <reviewed_commit>..<new> -- pstack` prints 0, reply
   "No pstack changes since `<reviewed_version>` (`<reviewed_on>`).", add any
   machine problem from step 1, and stop.

## 3. Read the changes

Read `git log --reverse <reviewed_commit>..<new> -- pstack` and the diff. If the
diff is too large to read in one pass, split it by folder across subagents and
merge their summaries.

## 4. Check

**Divergence.** Check every override and added principle in
`skills/potido-mode/SKILL.md` against the changes. Look for:

- An upstream change that now covers, contradicts, or overlaps an added
  principle. Check Laziness Protocol and Redesign from First Principles against
  Count Cost in Agent Time first.
- An upstream change to something an override relies on: the `worker.md`
  kickoff line, the Principles index format, the PR body format, the
  `installed_plugins.json` lookup, which sources the `why` skill checks, or the
  skills named in "Missing skills".
- An override that no longer works because a path or name is gone.
- An override that now replaces upstream behavior instead of adding to it. That
  is the signal to consider forking.

**Installed copies.** From the step 1 replies, each machine's plugin `version`
should match upstream `pstack/.cursor-plugin/plugin.json`, and nothing should be
missing from its copy for other agents.

The verdict is one of:

- **In sync.** Nothing to do.
- **Needs overlay edit.** Show the proposed diff to `potido-mode/SKILL.md`.
- **Consider forking.** Say which overrides replace upstream behavior.

## 5. Report in this thread

Keep it short: Ido reads it to decide whether to act. Report findings, not the
checks that passed.

1. One line: the version range and the verdict. When step 1 changed an
   installed version, add "Updated to <version> on <machines>; new sessions load it."
2. What changed, as a few bullets, one per change that matters to Ido, each
   with its commit link (`https://github.com/cursor/plugins/commit/<sha>`).
   Merge small related changes, and skip typo-only and formatting-only ones.
3. Only when something needs attention: each divergence or install problem,
   and the action you propose. When all is well, one line says so.

No tables or per-check rows unless several findings need comparing.

## 6. Record the review

Don't edit `potido-mode/SKILL.md`. Ido decides on overlay edits in this thread.

If the verdict is "In sync", set `reviewed_commit`, `reviewed_version`, and
`reviewed_on` in `upstream.json`, then commit with the message
`Review pstack <old version>..<new version>` and push with
`git -C ~/.config/agent-policies push origin main`, `~` expanded to the absolute
path. Otherwise leave
`upstream.json` alone, so next week's run raises the open items again.
