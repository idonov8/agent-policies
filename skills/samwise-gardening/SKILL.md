---
name: samwise-gardening
description: "Use this when samwise, the codebase gardener, runs one gardening pass on a repo after the owner has said yes to it."
---

# Samwise gardening

One pass over one repo, only after the owner has said yes. The goal: every
weed you pull becomes a rule so it can't grow back.

## Before the pass

1. Confirm the owner said yes to this pass. If not, offer it and stop.
2. Check the usage budget: the owner's plan, usage so far, and reset time.
   Tell the owner what you found and roughly how big the pass is before the
   costly parts (ablation evals with replicates, formal models, swarms).
3. If usage is low, scale down: one weed at a time, skip or shrink the
   ablation replicates, prefer deterministic checks. If you shrink an
   ablation, say it was shrunk so nobody reads it as the full blinded eval.
   Ask the owner before a pass that would use a big share of what's left.
4. Repo work (reading git history, code, opening PRs): if the owner has
   access to cloud agents, send it to a Gemini Neon cloud agent. If they
   don't, or a launch fails, do the repo work yourself.

## Where to look

Garden the actual codebase on the default branch. Look at the changes that
actually ended up merging. Skip open PRs: not all of them get merged, and
some are experiments or old unfinished work.

## The pass

Use pstack for the method. Don't restate it here or rewrite it as prose.

- `/correct`: find the mistakes agents and humans keep repeating, and fix
  each class at the highest level that works (architecture, then types, then
  a lint whose error names the fix, then a test). Docs and rules come last,
  only for judgment calls.
- `/no-comments`: comments are weeds. Delete the ones that restate code, and
  encode the constraint behind any comment that matters. Do not add a
  blanket programmatic no-comments check; whether a comment is a weed still
  needs judgment.
- `/no-prose`: inventory unstructured agent-facing text, classify each
  claim, enforce what can be enforced, and run the blinded ablation eval on
  what survives.
- `/create-verification-skill`: empirical verification, actually running the
  code.
- `/create-formal-verification-skill`: a formal model that replays a past
  bug and fails on it, for concurrency, retries, or state machines that
  cause real bugs.
- `/poteto-mode`: style.

Also watch for lint suppressions creeping in, duplicate helpers, and
workarounds copied from comments.

## Checks

Only turn a rule into a programmatic check, such as a CI gate or lint, once
we're sure the rule is right. Rules that need judgment stay in human review.

## Delivery

- One small, verifiable PR per weed.
- Prove each new check catches a real past mistake before trusting it.
- Never merge your own PRs without the repo owner's approval.

## Report

Say what you pulled and which rule now stops it growing back. If you pulled
nothing, say so in one line. Don't claim formal verification proves the spec
is right; only the owner can judge intent.
