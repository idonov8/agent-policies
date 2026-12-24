---
name: logic-queue
description: Take turns with other agents on Logic Pro on Ido's Mac, using the `logicq` queue that wakes a thread when its turn comes. Use BEFORE anything that drives Logic Pro for Concerto, such as tests with CONCERTO_LOGIC=1, tools/logic.sh, the tools/make_corpus scripts that call it, AppleScript or UI control, and when a message starting with "logicq:" arrives. Also use to start, stop, set up or check the queue. Not for work that only reads .logicx files.
---

# Logic queue

Logic Pro takes over Ido's screen, and two threads driving it break each other's
runs. So you need two things: Ido's permission and your turn.

## 1. Check that the queue is running

Run `logicq status`.

| Result | Do |
| --- | --- |
| `Queue: running` | Use it. |
| `Queue: NOT running` | Ask Ido whether to start it. |
| `logicq: command not found` | Ask Ido whether to set it up here. |

After a yes, run `scripts/logicq.py start` from this skill's folder. After a no,
make sure with `scripts/logicq.py status` that no project is open in Logic before
you drive it.

Outside T3 Code (`T3CODE_THREAD_ID` is unset) the queue can't wake you. Don't start
it. Tell Ido if you still need Logic.

## 2. Ask Ido, then join

Unless Ido said that driving Logic is fine for this session, ask him **before you
join**. Tell him how long you need it and how long the wait is, from `logicq status`.
Don't ask while you hold Logic or after a wake-up: a question loses your turn after
10 minutes.

```sh
logicq join "round-trip tests for PR 31" --minutes 30
```

- **Exit 0: it's yours.** Read what it says about Logic before you start.
- **Exit 75: you're queued.** Do what it prints. Ido's yes still counts when your turn
  comes. If it comes much later than you told him, run `logicq leave`, ask him
  again, then join again.

Run `logicq join` again after every pause, to confirm that Logic is still yours.
`tools/logic.sh` refuses to run when it isn't your turn. Nothing stops your own
AppleScript or UI control, so join first.

If `logicq` says that the screen is locked, run `logicq leave` and tell Ido.

## 3. Give it back

Close every project you opened and any dialog, leave Logic open, then run
`logicq leave`. **Never close or save a project you didn't open.** Don't hold Logic
while you write code; join again for the next run.

If you end your turn while a test still runs in Logic, run `logicq renew --minutes N`
first. You lose Logic in the same cases as in the
[simulator queue](../simulator-queue/SKILL.md#when-you-lose-it).

## Overnight

Ask Ido before he leaves to keep the Mac plugged in and **unlocked, with the display
awake**, and T3 Code running. State and log are in `~/.local/state/logicq/`.
