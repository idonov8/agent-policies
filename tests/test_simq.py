"""Queue rules on a fake clock, and the command itself against a fake t3."""
import fcntl
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[1] / 'skills'
SCRIPT = SKILLS / 'simulator-queue/scripts/simq.py'
LOGICQ = SKILLS / 'logic-queue/scripts/logicq.py'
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
        simq.advance(simq.SIMULATOR, self.state, self.now, self.look)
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
        self.assertTrue(self.told('a', 'went to the next thread'))

    def test_leaves_an_idle_holder_alone_while_nobody_waits(self):
        self.hold('a', status='idle')
        self.tick(5)
        self.tick(500)
        self.assertEqual(self.holder(), 'a')
        self.assertFalse(self.told('a', 'your turn is over'))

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
        self.assertFalse(self.told('a', 'went to the next thread'))
        self.status['a'] = 'busy'
        self.tick(400)
        self.assertTrue(self.told('a', 'went to the next thread'))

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
    """The fake t3 reports the threads in `running` as busy and records what is sent. Logic Pro is fake too."""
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
        (self.root / 'bin').mkdir()
        self.tool('launchctl', f'''cd {self.root}
case $1 in
  print) [ -e loaded/$(basename $2) ];;
  bootstrap) touch loaded/$(basename $3 .plist);;
  bootout) rm loaded/$(basename $2);;
esac''')
        self.loaded = self.root / 'loaded'
        self.loaded.mkdir()
        for label in ('com.idonov.simq', 'com.idonov.logicq'):
            (self.loaded / label).touch()
        self.tool('pgrep', 'exit 1')
        self.tool('osascript', 'exit 1')
        self.tool('ioreg', 'echo "<key>IOConsoleLocked</key> <false/>"')
        self.env = {**os.environ, 'HOME': str(self.root), 'SIMQ_HOME': str(self.root / 'state'),
                    'LOGICQ_HOME': str(self.root / 'logic-state'), 'T3CODE_CLI_PATH': str(self.t3),
                    'PATH': f'{self.root / "bin"}{os.pathsep}{os.environ["PATH"]}'}
        self.running('')

    def tool(self, name, script):
        path = self.root / 'bin' / name
        path.write_text(f'#!/bin/sh\n{script}\n')
        path.chmod(0o755)

    def running(self, threads):
        (self.root / 'running').write_text(threads)

    def run_script(self, script, thread, *args):
        return subprocess.run([sys.executable, str(script), *args], env={**self.env, 'T3CODE_THREAD_ID': thread},
                              capture_output=True, text=True, timeout=30)

    def simq(self, thread, *args):
        return self.run_script(SCRIPT, thread, *args)

    def logicq(self, thread, *args):
        return self.run_script(LOGICQ, thread, *args)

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

    @unittest.skipUnless(sys.platform == 'darwin', 'start is for macOS')
    def test_join_waits_for_a_yes_until_the_queue_is_started(self):
        for script in (SCRIPT, LOGICQ):
            with self.subTest(script.name):
                loaded = self.loaded / f'com.idonov.{script.stem}'
                loaded.unlink()
                others = list(self.loaded.iterdir())
                refused = self.run_script(script, 'a', 'join', 'test login')
                self.assertEqual((refused.returncode, 'Ask Ido' in refused.stdout), (69, True), refused)
                self.assertIn('NOT running', self.run_script(script, 'a', 'status').stdout)
                command = self.root / '.local/bin' / script.stem
                for path in (script, command):  # starting twice is harmless, also through the link
                    started = self.run_script(path, 'a', 'start')
                    self.assertEqual(started.returncode, 0, started)
                    self.assertEqual(command.resolve(), script)
                plist = plistlib.loads((self.root / f'Library/LaunchAgents/com.idonov.{script.stem}.plist').read_bytes())
                self.assertEqual(plist['ProgramArguments'][1:], [str(script), 'tick'])
                self.assertEqual(self.run_script(command, 'a', 'join', 'test login').returncode, 0)
                self.run_script(script, 'a', 'stop')
                self.assertEqual(self.run_script(script, 'b', 'join', 'test login').returncode, 69)
                self.assertEqual(list(self.loaded.iterdir()), others)

    def test_logic_and_the_simulator_are_taken_separately(self):
        self.running('a b')
        self.assertEqual(self.simq('a', 'join', 'test login').returncode, 0)
        mine = self.logicq('b', 'join', 'round trip')
        self.assertEqual((mine.returncode, 'Logic Pro is yours' in mine.stdout), (0, True), mine)
        queued = self.logicq('a', 'join', 'merge tests')
        self.assertEqual((queued.returncode, 'T-b has Logic Pro until' in queued.stdout), (75, True), queued)
        self.assertNotIn('simulator', mine.stdout + queued.stdout)
        self.running('b')  # a ended its turn
        self.logicq('b', 'leave')
        self.assertRegex(self.sent(), r'^a logicq: Logic Pro is yours for 30 minutes. Run `logicq join` to confirm.*merge tests')
        self.assertIn('In use: T-a', self.simq('b', 'status').stdout)

    def test_check_lets_a_script_run_only_for_the_holder(self):
        def assert_refused(thread):
            done = self.logicq(thread, 'check')
            self.assertEqual((done.returncode, done.stdout, 'Run `logicq join`' in done.stderr), (75, '', True), done)

        def assert_allowed(thread):
            done = self.logicq(thread, 'check')
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, '', ''))

        assert_refused('a')  # the queue runs, but nobody has joined
        self.logicq('a', 'join', 'round trip')
        with open(self.root / 'logic-state/lock') as lock:  # a tick keeps the lock while it waits for T3
            fcntl.flock(lock, fcntl.LOCK_EX)
            assert_allowed('a')
            assert_refused('b')
        (self.loaded / 'com.idonov.logicq').unlink()
        assert_allowed('b')

    def test_logicq_status_says_what_logic_is_doing(self):
        self.tool('osascript', f'touch {self.root}/launched')
        self.assertIn('Logic Pro is not running', self.logicq('a', 'status').stdout)
        self.assertFalse((self.root / 'launched').exists(), 'asking a closed Logic for its projects opens it')
        self.tool('pgrep', '[ "$*" = "-x Logic Pro" ] && echo 42')
        for script, said in (('echo', 'no project open'), ('echo "A, b.logicx"; echo c.logicx', '- A, b.logicx\n- c.logicx\n'),
                             ('exit 1', 'does not answer'), ('exec sleep 60', 'does not answer')):
            self.tool('osascript', script)
            status = self.logicq('a', 'status').stdout
            self.assertIn(said, status)
            self.assertNotIn('locked', status)
        self.tool('ioreg', 'printf "<key>IOConsoleLocked</key>\\n\\t<true/>\\n"')
        self.assertIn('screen is locked', self.logicq('a', 'status').stdout)


if __name__ == '__main__':
    unittest.main()
