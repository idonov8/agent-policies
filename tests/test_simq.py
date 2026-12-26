"""Queue rules on a fake clock, and the command itself against a fake t3."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/simulator-queue/scripts/simq.py'
sys.path.insert(0, str(SCRIPT.parent))
import simq  # noqa: E402

MINUTE = 60


class Rules(unittest.TestCase):
    def setUp(self):
        self.now = 1_000_000
        self.status = {}
        self.sent = []
        self.t3_up = True
        self.state = {'holder': None, 'queue': [], 'outbox': []}

    def look(self, thread):
        return self.status.get(thread, 'idle') if self.t3_up else None

    def send(self, thread, text):
        self.assertNotEqual(self.look(thread), 'asking', 'a message would answer the question')
        self.sent.append((thread, text))
        return True

    def queue(self, *threads, minutes=30):
        for thread in threads:
            self.state['queue'].append({'thread': thread, 'title': thread, 'reason': 'run', 'minutes': minutes, 'joined': self.now})

    def tick(self, after=0):
        self.now += after * MINUTE
        simq.advance(self.state, self.now, self.look)
        simq.deliver(self.state, self.look, self.send)

    def holder(self):
        return self.state['holder'] and self.state['holder']['thread']

    def told(self, thread, part):
        return [text for to, text in self.sent if to == thread and part in text]

    def hold(self, thread, status='busy', **kwargs):
        self.queue(thread, **kwargs)
        self.tick()
        self.status[thread] = status

    def test_gives_it_to_the_first_waiter_and_wakes_only_that_one(self):
        self.queue('a', 'b')
        self.tick()
        self.assertEqual(self.holder(), 'a')
        self.assertTrue(self.told('a', 'is yours'))
        self.assertFalse(self.told('b', ''))

    def test_skips_a_busy_waiter_without_losing_its_place(self):
        self.queue('a', 'b', 'c')
        self.status['a'] = 'busy'
        self.tick()
        self.assertEqual(self.holder(), 'b')
        self.assertEqual([e['thread'] for e in self.state['queue']], ['a', 'c'])

    def test_takes_it_from_a_holder_that_forgot_to_leave(self):
        self.hold('a')
        self.queue('b')
        self.status['a'] = 'idle'
        self.tick()
        self.tick(3)
        self.assertTrue(self.told('a', 'your turn is over'))
        self.assertEqual(self.holder(), 'a')
        self.tick(10)
        self.assertEqual(self.holder(), 'b')
        self.assertTrue(self.told('a', 'no longer have'))

    def test_an_idle_holder_keeps_it_until_its_time_is_up_while_nobody_waits(self):
        self.hold('a', status='idle')
        self.tick()
        self.tick(29)
        self.assertEqual(self.holder(), 'a')
        self.tick(1)
        self.assertIsNone(self.holder())
        self.assertTrue(self.told('a', 'no longer have'))

    def test_a_working_holder_keeps_it_past_its_time_while_nobody_waits(self):
        self.hold('a')
        self.tick(500)
        self.assertEqual(self.holder(), 'a')

    def shut_down_after(self, minutes, in_use=False, works=True):
        self.now += minutes * MINUTE
        calls = []
        simq.shut_down_when_unused(self.state, self.now, lambda: in_use, lambda: calls.append(1) or works)
        return bool(calls)

    def released(self):
        self.hold('a', status='idle')
        self.tick()
        self.tick(30)
        self.assertIsNone(self.holder())

    def test_shuts_the_simulator_down_once_after_nobody_took_it(self):
        self.released()
        self.assertFalse(self.shut_down_after(4))
        self.assertFalse(self.shut_down_after(1, in_use=True))
        self.assertTrue(self.shut_down_after(1, works=False))
        self.assertTrue(self.shut_down_after(1))
        self.assertFalse(self.shut_down_after(60))

    def test_never_shuts_down_a_simulator_in_use_or_booted_outside_the_queue(self):
        self.assertFalse(self.shut_down_after(60))
        self.released()
        self.hold('b')
        self.assertFalse(self.shut_down_after(60))

    def test_a_renewed_holder_keeps_it_for_a_background_run_until_its_time_is_up(self):
        self.hold('a', status='idle')
        self.queue('b')
        self.state['holder'].update(renewed=True, until=self.now + 120 * MINUTE)
        self.tick()
        self.tick(119)
        self.assertEqual((self.holder(), self.told('a', 'your turn is over')), ('a', []))
        self.tick(2)
        self.assertTrue(self.told('a', 'your turn is over'))
        self.tick(10)
        self.assertEqual(self.holder(), 'b')

    def test_a_working_holder_may_overrun_but_not_forever(self):
        self.hold('a', minutes=30)
        self.queue('b')
        self.tick(59)
        self.assertEqual(self.holder(), 'a')
        self.tick(1)
        self.assertEqual(self.holder(), 'b')

    def test_a_working_holder_keeps_it_when_no_waiter_is_ready(self):
        self.hold('a', minutes=30)
        self.queue('b')
        self.status['b'] = 'busy'
        self.tick(300)
        self.assertEqual(self.holder(), 'a')

    def test_a_holder_waiting_for_ido_loses_it_and_hears_about_it_after_the_answer(self):
        self.hold('a', status='asking')
        self.queue('b')
        self.tick()
        self.tick(10)
        self.assertEqual(self.holder(), 'b')
        self.assertFalse(self.told('a', 'no longer have'))
        self.status['a'] = 'busy'
        self.tick(400)
        self.assertTrue(self.told('a', 'no longer have'))

    def test_a_usage_limit_overnight_does_not_drain_the_queue(self):
        self.queue('a', 'b')
        self.tick()
        self.status.update(a='failed', b='failed')
        for _ in range(300):
            self.tick(1)
        self.status.update(a='idle', b='idle')
        waiting = {e['thread'] for e in self.state['queue']} | {self.holder()}
        self.assertEqual(waiting - {None}, {'a', 'b'})

    def test_changes_nothing_while_t3_is_down_and_wakes_afterwards(self):
        self.queue('a')
        self.t3_up = False
        self.tick(60)
        self.assertEqual((self.holder(), len(self.state['queue'])), (None, 1))
        self.t3_up = True
        self.tick(1)
        self.assertTrue(self.told('a', 'is yours'))

    def test_drops_deleted_threads(self):
        self.hold('a')
        self.queue('b', 'c')
        self.status.update(a='gone', b='gone')
        self.tick()
        self.assertEqual((self.holder(), self.state['queue']), ('c', []))


class Command(unittest.TestCase):
    """The fake t3 reports the status in threads.json and records what is sent."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.t3 = self.root / 't3'
        self.t3.write_text(f'''#!{sys.executable}
import json, sys
from pathlib import Path
root = Path({str(self.root)!r})
command, thread, text = sys.argv[2:5]
if command == 'send':
    with open(root / 'sent', 'a') as out: out.write(thread + ' ' + text + '\\n')
else:
    running = thread in (root / 'running').read_text().split()
    print(json.dumps({{'thread': {{'title': 'T-' + thread, 'activeRunId': 'r' if running else None, 'status': 'running' if running else 'completed'}}}}))
''')
        self.t3.chmod(0o755)
        launchctl = self.root / 'bin/launchctl'
        launchctl.parent.mkdir()
        launchctl.write_text(f'''#!/bin/sh
case $1 in
  print) [ -e {self.root}/loaded ];;
  bootstrap) touch {self.root}/loaded;;
  bootout) rm {self.root}/loaded;;
esac
''')
        launchctl.chmod(0o755)
        (self.root / 'loaded').touch()
        self.env = {**os.environ, 'HOME': str(self.root), 'SIMQ_HOME': str(self.root / 'state'), 'T3CODE_CLI_PATH': str(self.t3),
                    'PATH': f'{launchctl.parent}{os.pathsep}{os.environ["PATH"]}'}
        self.running('')

    def running(self, threads):
        (self.root / 'running').write_text(threads)

    def simq(self, thread, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env={**self.env, 'T3CODE_THREAD_ID': thread}, capture_output=True, text=True)

    def sent(self):
        path = self.root / 'sent'
        return path.read_text() if path.exists() else ''

    def test_join_queue_leave_wakes_the_next_thread(self):
        self.running('a b')
        first = self.simq('a', 'join', 'test login', '--minutes', '20')
        self.assertEqual((first.returncode, 'is yours' in first.stdout), (0, True), first)
        second = self.simq('b', 'join', 'test cashout')
        self.assertEqual((second.returncode, 'Queued, 0 waiting' in second.stdout), (75, True), second)
        self.assertIn('T-a', second.stdout)
        self.running('a')  # b ended its turn
        self.assertEqual(self.sent(), '')
        self.simq('a', 'leave')
        self.assertRegex(self.sent(), r'^b simq: the iOS simulator is yours for 30 minutes.*test cashout')
        self.running('b')
        self.assertEqual(self.simq('b', 'join').returncode, 0)
        self.assertEqual(self.simq('a', 'renew', '--minutes', '5').returncode, 1)

    def test_parallel_joins_give_it_to_exactly_one(self):
        self.running(' '.join(f't{n}' for n in range(8)))
        runs = [subprocess.Popen([sys.executable, str(SCRIPT), 'join', 'run'], env={**self.env, 'T3CODE_THREAD_ID': f't{n}'},
                                 stdout=subprocess.DEVNULL) for n in range(8)]
        self.assertEqual(sorted(run.wait() for run in runs), [0] + [75] * 7)
        state = json.loads((self.root / 'state/state.json').read_text())
        self.assertEqual(len(state['queue']), 7)

    @unittest.skipUnless(sys.platform == 'darwin', 'simq start is for macOS')
    def test_join_waits_for_a_yes_until_the_queue_is_started(self):
        (self.root / 'loaded').unlink()
        refused = self.simq('a', 'join', 'test login')
        self.assertEqual((refused.returncode, 'Ask Ido' in refused.stdout), (69, True), refused)
        self.assertIn('NOT running', self.simq('a', 'status').stdout)
        for _ in range(2):  # starting twice is harmless
            started = self.simq('a', 'start')
            self.assertEqual(started.returncode, 0, started)
        self.assertEqual((self.root / '.local/bin/simq').resolve(), SCRIPT)
        self.assertEqual(self.simq('a', 'join', 'test login').returncode, 0)
        self.simq('a', 'stop')
        self.assertEqual(self.simq('b', 'join', 'test login').returncode, 69)


if __name__ == '__main__':
    unittest.main()
