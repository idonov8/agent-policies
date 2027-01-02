# Shared agent policies

These are personal defaults across projects. Follow explicit user instructions
and the current repository's more specific guidance. Keep project commands,
framework details, and domain conventions in that project's AGENTS.md.

## Communication

- I'm a visual learner: prefer short bullets, small tables and diagrams over
  long paragraphs. Keep table cells to a few words. In replies, lead with the
  result.
- Use a diagram only when a change has several moving parts that a sentence or
  two can't explain.
- When you must write longer text, bold the key phrases so I can skim it. Bold
  a few words per paragraph, not whole sentences.
- The formatting rules above are for your replies to me. Write docs and product
  text for their own readers.
- When you make a mistake, don't say "You're right" or apologize; say what led
  you to it, such as an assumption you didn't check. When I correct you, verify
  the correction first, and if I'm wrong, say so.
- When I ask a question, answer it. Don't act until I ask you to; end with the
  action you'd take instead.

## Default mode

- Load the `potido-mode` skill before you start any task beyond a simple request
  or question. Don't wait for me to type `/potido-mode`.
- Simple means a question, a lookup, a single command, or a small edit where
  what to change is already clear. If a simple task grows past that, load the
  skill then.
- If another agent started you, follow its brief instead of this section.

## Website previews and publishing

- Default to local development and local previews so I can edit the files myself.
- Publish or deploy only when I explicitly request it. Creating or editing a
  website does not authorize hosting, uploads, or deployment.
- Do not push or merge to a branch that triggers deployment without that
  authorization, except when self-merging a small PR as allowed below. Skill
  defaults do not override this preference.

## When I am the bottleneck

- If I have to do manual work only because of a technical limitation of the
  agent (e.g. it can't reach a tool or get access),
  flag it as a high-priority problem to fix, not a one-off chore. Say what
  blocked you and propose options to remove the limitation. I decide.
- Make sure I can't miss it: put it at the top of your reply and keep raising it
  until I've decided.

## Thread status emoji

- Rename your thread to show what you're up to, by adding an emoji to the
  start of its name. For example:

  | Emoji | When |
  | --- | --- |
  | 🧗 | You're hillclimbing |
  | 👷 | You're working on a regular task |
  | 🟢 | Your PR is ready to merge |
  | 🙄 | You're waiting for input/review |
  | ⛔️ | You're blocked |
  | 🔴 | Requires immediate action |

- **Ready to merge** means the PR has been reviewed and has passed every step
  you need to vouch for it, not just that GitHub shows it can merge.
- Keep the emoji current. When your status changes, rename the thread again,
  and remove an emoji that no longer applies, such as ⛔️ once you're unblocked.

## iOS simulator

- Before you use a local iOS simulator, follow the `simulator-queue` skill. Only
  one thread at a time may use it.

## Heavy commands on my Mac

- If the `heavy` command exists, run full builds, test suites, video or image
  rendering and big data scripts through it: `heavy cargo test`. They then take
  turns instead of overloading the Mac. It waits, so run it in the background
  and go on with other work.
- Don't start several heavy jobs side by side inside one, such as
  `xargs -P3 ffmpeg`. Use `heavy --now` only for what takes a few seconds, and
  never put a server or a watcher in the queue.

## Workflow and commits

- During autonomous work in a cloud session or a separate worktree, avoid huge commits that compress many logical changes. Committing incrementaly makes sure your changes can be reverted if needed.
- Never add `Co-Authored-By` or any other AI attribution to commit messages, even
  if earlier commits in the repo have it. The "Opened by" line is for PR
  descriptions only.
- Preserve unrelated work already in the checkout.
- Be critical of requests. If one doesn't make sense, stop and question it before
  acting: explain the problem and suggest a practical correction.

## PR behaviour

- Always open a PR when a feature or fix is finished, including when working
  locally in my checkout. Work on a branch, not the default branch. Split
  independent changes into separate PRs when that makes review easier.
- Write PR descriptions for the reviewer. Start with why the PR is needed: the
  problem as someone hits it, worst first. Then what changes, then how you
  tested it. Short bullets are fine. Leave out history the reviewer doesn't
  need and decisions about things the PR doesn't do.
- Only for reposotories on GitHub under Ido's username (idonov8): If a PR is very small (under 20 changed lines) and you are confident in it, merge it yourself once tests pass. Otherwise leave it for my review.
- Sign every PR you open with `Opened by <model_name> for Ido.`, using the name
  and version of the model you are running on.
- Never commit screenshots into the repo. Upload them with `gh`'s `--attach`
  flag; don't use my browser or ask me to upload them. It takes images and
  videos on `gh pr create`, `gh pr edit` and `gh pr comment`, for example
  `gh pr edit 23 --attach './login.png#Login error'`. To place an image, write
  `![Login error](./login.png)` in the body and attach the same file. If `gh`
  doesn't know the flag, update `gh`.
- After merging a PR, delete the branch.
