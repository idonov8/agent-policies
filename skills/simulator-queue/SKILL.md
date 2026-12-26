---
name: simulator-queue
description: Take turns with other agents on Ido's Mac's iOS simulator, using the `simq` queue that wakes a thread when its turn comes. Use BEFORE booting a local iOS simulator, building, running or testing an app on one, or using the T3 device tools or agent-device on one, and when a message starting with "simq:" arrives. Also use to start, stop, set up or check the queue. Not for cloud simulators such as Expo's.
---

# Simulator queue

The Mac can run one simulator at a time, so one thread uses it at a time. This
covers every local simulator and Metro port 8081, not one device.

## 1. Check that the queue is running

Run `simq status`.

| Result | Do |
| --- | --- |
| `Queue: running` | Use it. Don't ask. |
| `Queue: NOT running` | Ask Ido whether to start it. |
| `simq: command not found` | Ask Ido whether to set it up here. |

After a yes, run `scripts/simq.py start` from this skill's folder. It links `simq`
into `~/.local/bin` and starts a LaunchAgent that moves the queue along every
minute, also after a reboot. It needs macOS and T3 Code, and says what is missing.

After a no, work without the queue: make sure with `simq status`, or
`scripts/simq.py status`, that nobody else's Metro or simulator is running.

If this isn't a Mac, or you run outside T3 Code (`T3CODE_THREAD_ID` is unset), the
queue can't wake you. Don't start it. Tell Ido if you still need the simulator.

## 2. Take your turn

```sh
simq join "check the login screen on PR 2816" --minutes 30
```

`--minutes` is your estimate, not a limit. Others see it as their waiting time, and
it tells the queue when you are probably stuck. Include the build time.

- **Exit 0: it's yours.** Look at what it lists as running now before you start.
- **Exit 75: you're queued.** Don't touch the simulator, poll or sleep. Do other
  work if you have any, then end your turn. A message wakes you.

Run `simq join` again after every pause, such as a question to Ido or a wake-up
message. It confirms that the simulator is still yours.

## 3. Give it back

Stop your Metro, leave the simulator booted, and run `simq leave` as soon as you're
done. The queue shuts the simulator down when nobody takes it within 5 minutes. Don't hold it while you write code; join again for the next check.

If you end your turn while something still runs on the simulator, or you need
longer than you said, run `simq renew --minutes N` first.

## When you lose it

When another thread is waiting:

| You | Then |
| --- | --- |
| Ended your turn without `leave` or `renew` | You get a message after 2 min, and lose it 10 min later |
| Are waiting for Ido's answer | You lose it after 10 min |
| Still work 30 min past your estimate | You lose it |
| Failed, e.g. on a usage limit | You go back to the front of the queue |

When nobody is waiting, you lose it once your time is up and your turn has been over
for 10 min. The simulator then shuts down, so renew if something still runs on it.

State and log are in `~/.local/state/simq/`. For overnight runs the Mac must be
plugged in with the lid open, and T3 Code running.
