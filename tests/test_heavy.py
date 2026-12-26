"""The heavy queue with real processes, and which commands its hook turns back."""
import contextlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/heavy.py'
sys.path.insert(0, str(SCRIPT.parent))
import heavy  # noqa: E402


class Queue(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = {**{k: v for k, v in os.environ.items() if k != 'HEAVY_RUNNING'}, 'HEAVY_HOME': str(self.root / 'state'), 'HEAVY_POLL': '0.05'}

    def start(self, *command, **env):
        job = subprocess.Popen([sys.executable, str(SCRIPT), *command], env={**self.env, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(self.stop, job)
        return job

    @staticmethod
    def stop(job):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(job.pid, signal.SIGKILL)
        job.communicate()

    def job(self, name, seconds=0.0, **env):
        return self.start('sh', '-c', f'echo "+{name}" >> {self.root}/ran; sleep {seconds}; echo "-{name}" >> {self.root}/ran', **env)

    def ran(self):
        path = self.root / 'ran'
        return path.read_text().split() if path.exists() else []

    def until(self, check):
        end = time.time() + 20
        while not check():
            self.assertLess(time.time(), end, self.ran())
            time.sleep(0.02)

    def waiting(self):
        return self.start('status').communicate()[0].count('Waiting')

    def test_never_runs_two_at_once(self):
        jobs = [self.job(n, 0.05) for n in range(8)]
        self.assertEqual([job.wait(30) for job in jobs], [0] * 8)
        ran = self.ran()
        self.assertEqual(len(ran), 16)
        self.assertTrue(all(ran[i][1:] == ran[i + 1][1:] for i in range(0, 16, 2)), ran)

    def test_runs_in_the_order_asked(self):
        self.job('a', 1.5)
        self.until(lambda: '+a' in self.ran())
        self.job('b')
        self.until(lambda: self.waiting() == 1)
        last = self.job('c')
        last.wait(20)
        self.assertEqual(self.ran(), ['+a', '-a', '+b', '-b', '+c', '-c'])

    def test_a_killed_job_frees_the_queue_for_the_next(self):
        first = self.job('a', 60)
        self.until(lambda: '+a' in self.ran())
        waiter, last = self.job('b'), None
        self.until(lambda: self.waiting() == 1)
        last = self.job('c')
        self.until(lambda: self.waiting() == 2)
        waiter.kill()
        first.send_signal(signal.SIGTERM)
        self.assertEqual(first.wait(10), 143)
        first.communicate(timeout=5)  # ends only once the job's own children are gone too
        self.assertEqual(last.wait(10), 0)
        self.assertEqual(self.ran(), ['+a', '+c', '-c'])

    def test_a_command_that_never_ends_stops_blocking_the_others(self):
        self.job('server', 60)
        self.until(lambda: '+server' in self.ran())
        self.assertEqual(self.job('b', HEAVY_MAX_SECONDS='1').wait(20), 0)

    def test_a_heavy_command_inside_another_does_not_wait_for_itself(self):
        nested = self.start(sys.executable, str(SCRIPT), 'echo', 'inner')
        self.assertEqual(nested.communicate(timeout=20)[0], 'inner\n')

    def test_now_does_not_wait(self):
        self.job('a', 60)
        self.until(lambda: '+a' in self.ran())
        self.assertEqual(self.start('--now', 'echo', 'quick').communicate(timeout=10)[0], 'quick\n')

    def test_keeps_output_and_exit_code(self):
        job = self.start('sh', '-c', 'echo out; echo err >&2; exit 7')
        self.assertEqual((*job.communicate(timeout=20), job.returncode), ('out\n', 'err\n', 7))
        self.assertEqual(self.start('no-such-tool').wait(10), 127)


class Hook(unittest.TestCase):
    def test_turns_back_heavy_commands(self):
        for line, name in {
            'cargo test --workspace': 'cargo test',
            'cd app && RUST_LOG=debug cargo +nightly build': 'cargo build',
            '.venv/bin/python -m pytest -q -n 2 tests': 'pytest',
            'timeout 600 uv run -q pytest tests 2>&1 | tail -5': 'pytest',
            'cat x.txt | ffmpeg -v error -i - out.mp4': 'ffmpeg',
            'npm run build': 'npm build', 'npm test 2>&1': 'npm test', 'npx vitest run': 'vitest', 'npx next build': 'next build',
            'xcrun swift build -c release': 'swift build', './gradlew assembleDebug': 'gradlew', 'docker build -t x .': 'docker build',
            'cat > a.py <<\'E\'\nprint(1)\nE\ncargo clippy': 'cargo clippy',
            'xcodebuild -scheme App \\\n  build': 'xcodebuild',
        }.items():
            with self.subTest(line):
                self.assertEqual(heavy.skipped_queue(line), name)

    def test_lets_everything_else_through(self):
        for line in (
            'heavy cargo test', 'cd app && heavy pytest tests', "heavy bash -c 'cargo build && cargo test'", 'heavy --now ffmpeg -i a b',
            'cargo --version', 'cargo fmt', 'pytest tests/test_a.py::test_one', 'ffmpeg -i a.mp4 -frames:v 1 a.png', 'docker ps', 'npm ci',
            'npx next dev', 'npm run dev', 'xcodebuild -list', 'grep -rn "cargo test" .', 'git commit -m "Run cargo test; then pytest"',
            "cat > run.sh <<'E'\ncargo test\nE", 'which pytest cargo', 'echo "unbalanced', 'ls tests/pytest', '',
        ):
            with self.subTest(line):
                self.assertIsNone(heavy.skipped_queue(line))

    @unittest.skipUnless(sys.platform == 'darwin', 'the queue is for the Mac')
    def test_answers_claude_code_only_when_the_queue_is_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            def ask(line):
                return subprocess.run([sys.executable, str(SCRIPT), 'hook'], input=json.dumps({'tool_input': {'command': line}}),
                                      env={**os.environ, 'PATH': f'{folder}:/usr/bin:/bin'}, capture_output=True, text=True).stdout
            self.assertEqual(ask('cargo test'), '')
            Path(folder, 'heavy').symlink_to(SCRIPT)
            answer = json.loads(ask('cargo test'))['hookSpecificOutput']
            self.assertEqual(answer['permissionDecision'], 'deny')
            self.assertIn('heavy cargo test', answer['permissionDecisionReason'])
            self.assertEqual(ask('ls'), '')


if __name__ == '__main__':
    unittest.main()
