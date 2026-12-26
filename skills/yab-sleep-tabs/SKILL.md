---
name: yab-sleep-tabs
description: Put idle tabs in Yab, Ido's browser, to sleep without losing work. Use when Ido asks to sleep, unload or free up Yab tabs, or says Yab uses too much memory. Runs only on request, never on a schedule. macOS with Yab only.
---

# Sleep idle Yab tabs

The row stays in the sidebar and the page is let go. It works on the space on
screen only.

1. Preview: `scripts/sleep_tabs.py`. Add `--idle 30` to change the idle time
   from 60 minutes. The least is 15.
2. If Ido asked to sleep the tabs, run it again with `--apply`. If they only
   asked what could be freed, show the preview and stop.
3. Report what went to sleep, the memory before and after, and which tabs were
   left alone and why.

## Rules

- Never work around a "left alone" reason or close one of today's tabs to free
  memory. Name the tabs and let Ido decide.
- Don't switch spaces unless Ido asks for other spaces too. It changes what is
  on their screen.
- If a row is missing afterwards, tell Ido to press ⌘Z in Yab at once.

## Why it is this strict

- Yab brings a kept tab slept this way back at its **saved page**, not where it
  was left (seen in 0.67.0). So only tabs already on their saved page qualify.
- Yab protects unsent typing when it sleeps tabs by itself. Its manual doesn't
  promise that for a manual sleep. So the script reads each page first and
  leaves it alone if anything is filled in or ticked.
- Mail, chat, documents, design tools and local servers are always left alone,
  because a page snapshot can't show every draft.
- A snapshot can't see everything, such as a drawing on a canvas. If an editor
  site isn't covered, add it to `RISKY_HOSTS`.
