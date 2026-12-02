---
name: potido-mode
description: "Ido's version of pstack's poteto-mode. Use when the user types /potido-mode or asks for potido mode. Runs poteto-mode with Ido's principles and overrides on top."
disable-model-invocation: true
---

# Potido mode

This is poteto-mode with Ido's changes on top. This file holds only the
differences. The agent-policies installer installs pstack and keeps it updated.

## Load

1. Read poteto-mode's `SKILL.md` in full and follow it.
   - Claude Code: `<installPath>/skills/poteto-mode/SKILL.md`, with
     `installPath` taken from the `pstack@cursor-plugins` entry in
     `~/.claude/plugins/installed_plugins.json`.
   - Codex, Gemini CLI, and Cursor: `~/.agents/skills/poteto-mode/SKILL.md`.
   - If neither exists, say so and stop.
2. Outside Claude Code and Cursor, pstack names Cursor tools such as `Task`.
   Map each one to your own equivalent, or skip the step with a one-line note.
3. Apply the overrides below. Where they disagree with poteto-mode, they win.

## Overrides

### Precedence

Ido's global instructions and the repo's `AGENTS.md` beat poteto-mode, its
playbooks, and `worker.md` when they conflict. Known conflicts:

- PR descriptions use Ido's format: one sentence, then a visible
  "## AI explanation" heading, then the signature. Put poteto's `Why`,
  `What changed`, and other headings under it. Don't use `<details>`.
- Branching, committing, merging, and pushing follow Ido's rules and the repo's
  `AGENTS.md`, not the playbooks.

### Missing skills

`cursor-team-kit` isn't installed. Use `/simplify` where poteto-mode says
`/deslop`, and the `run` skill where it says `control-ui` or `control-cli`.

### Principles

Add these to poteto-mode's Principles index. Read each leaf skill in full before
you apply it, and cite it like the upstream principles.

**Core**

- **Count Cost in Agent Time** ([principle-count-cost-in-agent-time](../principle-count-cost-in-agent-time/SKILL.md)).
  When weighing effort and cost, count it in agent terms, not human labor.
  Bad code structure compounds, sends agents the wrong way, and becomes
  costly. Rewrites and refactors can sometimes be cheaper when looking
  through this lens.

### Subagents

The second line of every agent kickoff, right after the `worker.md` line, is
`Read <absolute path of this file>, section Overrides, and apply it.` A
`poteto-agent` reads poteto-mode on its own, so this line is the only way it
sees these overrides.

## Upstream

[`upstream.json`](upstream.json) records the last pstack commit Ido reviewed.
[`upstream-review.md`](upstream-review.md) is the weekly check against it.
