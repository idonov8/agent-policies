# Agent policies

My personal instructions for **Codex, Claude Code, Gemini CLI, and Cursor**, with
one shared source of truth and project-specific instructions alongside the code.
This repository was previously named `claude-policies`; its Git history is retained.

## Where to change a policy

| What you want to change | File to edit |
| --- | --- |
| Defaults for every agent and project | `global.md` |
| Personal workflows reused across projects | `skills/<skill-name>/SKILL.md` |
| Commands, conventions, or exceptions for one project | That project's `AGENTS.md` |

The local checkout is `~/.config/agent-policies`. Start with
`~/.config/agent-policies/global.md` to see the current shared policy.

**Edit the source files, then render.** The files under `agents/` are generated;
do not edit the shared policy inside those copies.

## How it works

```mermaid
flowchart TD
    G["global.md — edit here"] --> C["Claude global instructions"]
    G --> R["scripts/render.py"]
    R --> X["Codex entry point"]
    R --> M["Gemini entry point"]
    R --> U["Cursor rule with .mdc frontmatter"]
    C --> E["Session instructions"]
    X --> E
    M --> E
    U --> E
    P["Project AGENTS.md"] -->|"Details and exceptions"| E
```

The installer links each agent's recognized instruction location to this checkout:

| Agent entry point | Target in this repository |
| --- | --- |
| `~/.codex/AGENTS.md` | `agents/codex.md` |
| `~/.claude/CLAUDE.md` | `global.md` |
| `~/.gemini/GEMINI.md` | `agents/gemini.md` |
| `~/.cursor/rules/global.mdc` | `agents/cursor.mdc` |

Claude reads the shared source directly. Codex and Gemini receive complete
generated files. Cursor receives a generated rule with `alwaysApply: true`.
The installer also enables Gemini discovery of `AGENTS.md` alongside `GEMINI.md`.

Claude Code profiles get the same setup. A profile is a `~/.claude-<name>` folder
that holds its own `.claude.json`, used with `CLAUDE_CONFIG_DIR=~/.claude-<name>`.
The installer links `CLAUDE.md` and the skills there, adds the SessionStart hook to
its `settings.json`, and installs the pstack plugin into it.

Personal skills live in `skills/<skill-name>/SKILL.md`. The installer links each
skill folder individually into these user-level discovery locations:

| Skill location | Agents |
| --- | --- |
| `~/.agents/skills/<skill-name>` | Codex, Gemini CLI, Cursor |
| `~/.claude/skills/<skill-name>` | Claude Code |
| `~/.claude-<name>/skills/<skill-name>` | Claude Code profiles |

These locations follow the documented discovery paths for
[Codex](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills),
[Gemini CLI](https://geminicli.com/docs/cli/skills/#discovery-tiers),
[Cursor](https://cursor.com/help/customization/skills), and
[Claude Code](https://code.claude.com/docs/en/skills#choose-where-skills-load).
Agent-specific tools or metadata inside a skill still need to work in each agent.

Project instructions add commands, domain conventions, and exceptions. Keep them
self-contained so collaborators and cloud sessions can use the repository without
this personal checkout. Explicit user instructions take priority over these
personal defaults; tool permissions and host policies still apply.

## Set up a machine

Requirements: Git, Python 3, and a filesystem that supports symbolic links.
The setup is intended for macOS and Linux. Windows symlink permissions and agent
paths need separate consideration. Each agent is installed and signed in separately;
this repository installs instructions, not the agent applications.

### 1. Get the repository

```sh
mkdir -p ~/.config
git clone https://github.com/idonov8/agent-policies.git ~/.config/agent-policies
cd ~/.config/agent-policies
```

For authenticated SSH access instead, use
`git@github.com:idonov8/agent-policies.git` as the clone URL. Pushing changes requires
write access and Git authentication.

If this checkout already exists, use the update instructions below rather than
cloning over it.

### 2. Review and install

Read `global.md` before installing: it holds personal preferences, including
publishing and commit behavior.

```sh
python3 scripts/render.py
python3 scripts/render.py --check
python3 scripts/install.py
```

`render.py` regenerates the files in `agents/` from `global.md`. With `--check`,
it only verifies that those files are current; it does not update them. The
installer runs the same check and stops if they are stale. If you see
`Stale generated files`, run `python3 scripts/render.py` before trying again.

The installer:

- Creates the four policy links and the individual skill links listed above.
- Preserves unrelated installed skills. A same-named entry is backed up before
  being replaced; each archived directory has a unique path in the manifest.
- Replaces existing entries after backing them up under
  `~/.local/state/agent-policies/backups/<timestamp>/`.
- Preserves Gemini's other settings, credentials, and hooks while adding
  `AGENTS.md` to its context filenames.

It also installs [i-have-adhd](https://github.com/ayghri/i-have-adhd/tree/main/skills/i-have-adhd)
from upstream `main` into the same global skill locations. On macOS, a user
LaunchAgent refreshes it daily at 12:15 local time. On Linux, rerun the installer
to refresh it. If the tarball download is refused (as it is behind the GitHub
proxy in Claude Code cloud sessions), it falls back to a shallow `git clone`.
If GitHub is unavailable, installation continues using any previously synced
copy, and warns loudly when there is none. In a new session, use `$i-have-adhd` in Codex or
`/i-have-adhd` in Claude Code.

It also installs [pstack](https://github.com/cursor/plugins/tree/main/pstack),
which `skills/potido-mode` builds on, in two ways:

| Agent | How pstack arrives | Updates |
| --- | --- | --- |
| Claude Code | `claude plugin install pstack --marketplace cursor/plugins`, run only for your real home directory | Weekly, by the T3 scheduled task below |
| Codex, Gemini CLI, Cursor | A shallow clone of `cursor/plugins` kept at `~/.local/share/pstack/current`, with each skill linked into `~/.agents/skills/` | On macOS, a LaunchAgent checks upstream daily at 12:20 and downloads only when `main` moved |

Claude Code doesn't get the synced copy, so it never sees two copies of a
skill. A personal skill with the same name as a pstack skill wins. A daily
refresh can change existing pstack skills, but a skill pstack adds or removes is
linked or unlinked at the next installer run. If GitHub is unavailable, the
installer keeps the last copy and warns when there is none.

It prints the backup path. `manifest.json` records which entries existed and where
their originals were saved. Keep those backups outside Git. To restore, compare
current entries with the manifest, preserve any later edits, then restore each
original file, directory, or symlink. The installer itself has no automatic undo
command.

### 3. Schedule the weekly pstack update

Claude Code's copy of pstack updates only through a T3 scheduled task. **One
machine holds the task** and updates the others, so you get one report a week:

```mermaid
flowchart LR
    T["Weekly task on one machine"] --> A["Subthread: this machine"]
    T --> B["Subthread: each linked machine"]
    A --> R["One report"]
    B --> R
```

On the machine that holds it, create this task:

| Setting | Value |
| --- | --- |
| Project | `agent-policies` |
| Schedule | Weekly, Monday 09:30 local time |
| Prompt | `Follow skills/potido-mode/upstream-review.md in ~/.config/agent-policies.` |

For every other machine:

1. Add `~/.config/agent-policies` as a T3 project named `agent-policies` there.
2. Link it to the machine that holds the task, with access that lets it run
   commands without asking.
3. Delete its own weekly pstack task if it has one, or you get a second report.

A machine that is offline during a run is named in the report and catches up the
next week. Each updated machine records the run in
`~/.local/state/agent-policies/pstack-review-last-run`. When that file is missing
or older than 8 days, the installer warns that the weekly run doesn't reach the
machine.

### 4. Start the simulator queue (macOS, optional)

T3 threads take turns on the Mac's iOS simulator with
[`skills/simulator-queue`](skills/simulator-queue/SKILL.md). The installer links
the skill but doesn't start the queue. The first agent that needs the simulator
asks you, or start it yourself:

```sh
~/.config/agent-policies/skills/simulator-queue/scripts/simq.py start
```

`simq status` shows who has the simulator, who waits and what happened recently.
`simq stop` turns the queue off.

### 5. Heavy commands take turns (macOS)

The installer links [`scripts/heavy.py`](scripts/heavy.py) as `heavy`. Agents run
builds, test suites and renders through it, one at a time, at low priority and with
half the cores. A Claude Code hook turns back a command that skipped the queue. Other
agents follow the rule in `global.md`. A job that runs longer than 30 minutes keeps
running but no longer holds up the others. `heavy status` shows who runs and who waits.

### 6. Reload and check

Start fresh agent sessions or reload their instruction context:

- **Codex:** inspect the instruction sources loaded in a new session.
- **Claude:** use `/context` and check its memory files.
- **Gemini:** use `/memory show` when Gemini CLI is installed.
- **Cursor:** inspect the enabled global rule and the project's instruction files.

Cursor account/team rules and other agent configuration may supply additional
instructions. This checkout does not replace those settings.

## Change the shared policy and publish it

```sh
cd ~/.config/agent-policies
# Edit global.md or a skill in your editor.
git add global.md skills
git commit -m "Update shared agent policies"
git push origin main
```

The installer allows Claude Code to run `git -C <this checkout> push origin main`
without asking, written with the checkout's absolute path. Any other push still
needs your approval.

The installer sets `core.hooksPath` to `.githooks/`, so Git runs the routine steps:

| Hook | What it does |
| --- | --- |
| `pre-commit` | Renders `agents/` from `global.md` and stages the result. Runs the installer when the commit adds or renames a skill. Refuses to commit while `global.md` has unstaged edits, so the generated files match what is committed. |
| `pre-push` | Runs `render.py --check` and the installer tests; a failure blocks the push. |
| `post-merge` | After `git pull`, re-renders and runs the installer if new skills or installer changes arrived. |

To run them in an existing checkout before reinstalling, use
`git config core.hooksPath .githooks`. Bypass a hook once with `--no-verify`.

If you change the README, installer, or integration sources, review and stage
those specific files too. No website or
application deployment is part of this repository's update workflow.

Symlinks point at local files, so committing or pushing is not required for local
use. Claude sees edits to `global.md` directly on disk; the other agents see shared
policy changes after rendering. For ordinary policy edits, run
`python3 scripts/render.py` and reload your agent sessions; there is no need to
rerun the installer. Existing sessions may retain old context until reloaded.
Pushing synchronizes the reviewed policy to GitHub for other machines.

## Update another machine

With a clean checkout:

```sh
cd ~/.config/agent-policies
git pull --ff-only
```

Reload your agent sessions. The `post-merge` hook renders and links new skills.
If the installer or link structure changes, review those changes before running `python3 scripts/install.py` again. If Git reports
local changes, review and commit or otherwise preserve them before pulling; do
not reset them away just to update.

## Claude Code cloud sessions

Cloud sessions start on a fresh VM with only the target repository cloned, so
the local links above are not there. Add this as the setup script of the
claude.ai/code environment:

```sh
git clone --depth 1 https://github.com/idonov8/agent-policies ~/.config/agent-policies \
  && python3 ~/.config/agent-policies/scripts/install.py
```

The environment's network access must allow github.com. To check that it works,
run `ls -la ~/.claude/CLAUDE.md ~/.claude/skills` in a cloud session. The links
should point into `~/.config/agent-policies`.

The setup script runs when the environment is prepared, and the environment may
be cached. A policy change you push might not reach cloud sessions until the
environment is rebuilt.

## Add a personal skill

Create `skills/<skill-name>/SKILL.md`. Start it with YAML frontmatter holding
`name: <skill-name>` and a `description`, then write the workflow as the body.
The description tells an agent when to select the skill. Keep standing rules in
`global.md` and application-specific workflows in that application's repository.

Invoke a skill with `$<skill-name>` in Codex or `/<skill-name>` in Claude Code.
Each skill's `SKILL.md` describes its workflow and when to use it.

```sh
python3 scripts/render.py --check
python3 scripts/install.py
```

Skills are linked directly, so they do not need rendering. Restart or reload the
agent's skills after installation. Renaming or deleting a source skill does not
remove its old installed links; remove those specific links manually. The
installer does not prune other skills or replace the whole skills directory.

To test the installer without changing your home directory:

```sh
python3 -m unittest discover -s tests -v
```

## Set up a project

Put shared project guidance in a tracked `AGENTS.md` at the repository root.
Use nested `AGENTS.md` files for directory-specific guidance where supported.
Keep local machine paths and personal credentials out of project policies.

On macOS/Linux, a project needing a Claude entry point can use a relative link:

```sh
# From the project root, after creating AGENTS.md.
# Only do this if CLAUDE.md does not already exist.
ln -s AGENTS.md CLAUDE.md
git add AGENTS.md CLAUDE.md
```

If `CLAUDE.md` already contains useful or generated instructions, retain them and
add an explicit `@AGENTS.md` import instead. An import also suits collaborators
who cannot use symlinks. A Markdown link saying “see AGENTS.md” is not the same as
an explicit import.

## Repository layout

```text
agent-policies/
├── global.md                   # Shared policy: edit here
├── agents/                     # Generated; committed alongside sources
│   ├── codex.md
│   ├── gemini.md
│   └── cursor.mdc
├── skills/                     # Reusable personal workflows
│   └── <skill-name>/
│       └── SKILL.md             # Workflow instructions
├── .githooks/                 # Render, test, and install automatically
├── scripts/
│   ├── render.py               # Build entry points; --check detects drift
│   ├── install.py              # Back up existing entries and install links
│   ├── sync_adhd_skill.py      # Refresh i-have-adhd from upstream
│   ├── sync_pstack.py          # Refresh the pstack copy for non-Claude agents
│   └── schedule.py             # Daily macOS LaunchAgent for the two refreshers
├── tests/
│   ├── test_install.py          # Installer checks in temporary directories
│   ├── test_heavy.py            # The queue for heavy commands
│   └── test_simq.py             # Rules of the simulator-queue skill
└── README.md
```

The migration retains the earlier policy history, including the previously
local-only model-selection change. Project-specific migrations remain separate
changes in their respective application repositories.
