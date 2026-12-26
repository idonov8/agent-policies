#!/usr/bin/env python3
"""heavy: agents on this Mac run one heavy command at a time.

`heavy cargo test` waits for its turn, then runs the command at low priority with fewer cores.
`heavy status` shows who runs and who waits. `heavy hook` is Claude Code's PreToolUse hook: it
turns back a heavy command that skipped the queue, so nobody has to remember it.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

HOME = Path(os.environ.get('HEAVY_HOME') or Path.home() / '.local/state/heavy')
POLL = float(os.environ.get('HEAVY_POLL') or 1)
STOP_WAITING_AFTER = float(os.environ.get('HEAVY_MAX_SECONDS') or 30 * 60)  # e.g. a server that never ends
CORES = max(1, (os.cpu_count() or 2) // 2)

USAGE = '''usage: heavy COMMAND [ARGS...]      wait for a turn, then run it
       heavy bash -c 'a && b'       the same for several commands
       heavy --now COMMAND [ARGS...]  run a short one without waiting
       heavy status                 show who runs, who waits and what happened'''

TURNED_BACK = ('This Mac runs one heavy command at a time, and `{name}` is one. Run it again through the queue: put `heavy` '
               "before it (`cd app && heavy {name} ...`), or wrap several as heavy bash -c '...'. It waits for its turn, so use "
               'run_in_background and go on with other work. Only if it will take a few seconds: `heavy --now {name} ...`.')


# --- the queue: one numbered ticket file per job, locked for as long as its job lives ---

@contextlib.contextmanager
def queue_lock():
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / 'lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def live_tickets():
    """Tickets in order. Call with the queue locked: it removes those whose job died."""
    tickets = []
    for path in sorted(HOME.glob('*.ticket'), key=lambda path: int(path.stem)):
        with open(path) as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                tickets.append({'number': int(path.stem), **json.load(file)})
                continue
        path.unlink()
    return tickets


def write(file, ticket):
    file.seek(0)
    file.truncate()
    json.dump(ticket, file)
    file.flush()


def take_ticket(ticket):
    with queue_lock():
        number = max((t['number'] for t in live_tickets()), default=0) + 1
        file = open(HOME / f'{number}.ticket', 'w')
        fcntl.flock(file, fcntl.LOCK_EX)
        write(file, ticket)
    return number, file


def in_the_way(tickets, number, now):
    return [t for t in tickets if t['number'] < number and not (t['started'] and now - t['started'] > STOP_WAITING_AFTER)]


def wait_for_turn(ticket):
    number, file = take_ticket(ticket)
    told = None
    while True:
        with queue_lock():
            ahead = in_the_way(live_tickets(), number, time.time())
            if not ahead:
                ticket['started'] = time.time()
                write(file, ticket)
                return file
        if told != len(ahead):
            told = len(ahead)
            say(f'waiting, {told} ahead. Running: {ahead[0]["command"]} (in {ahead[0]["folder"]})')
        time.sleep(POLL)


# --- running a command ---

def say(text):
    print(f'heavy: {text}', file=sys.stderr, flush=True)


def log(line):
    with open(HOME / 'log', 'a') as out:
        out.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {line}\n')


def with_descendants(pid):
    """Stopping only the direct child would leave the compilers and test workers it started running."""
    children = {}
    for line in subprocess.run(['ps', '-Ao', 'pid=,ppid='], capture_output=True, text=True).stdout.splitlines():
        child, parent = map(int, line.split())
        children.setdefault(parent, []).append(child)
    found = [pid]
    for one in found:
        found += children.get(one, [])
    return found


def pass_on(number, pid):
    for one in with_descendants(pid):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(one, number)


def run(command):
    """Run at low priority, so the Mac stays usable, and with half the cores for tools that ask how many to use."""
    env = {**os.environ, 'HEAVY_RUNNING': '1'}
    for name in ('CARGO_BUILD_JOBS', 'PYTEST_XDIST_AUTO_NUM_WORKERS', 'CMAKE_BUILD_PARALLEL_LEVEL', 'VITEST_MAX_WORKERS'):
        env.setdefault(name, str(CORES))
    slower = ['taskpolicy', '-c', 'utility'] if shutil.which('taskpolicy') else ['nice']
    if not shutil.which(command[0]):
        say(f'{command[0]}: command not found')
        return 127
    child = subprocess.Popen([*slower, *command], env=env)
    for name in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(name, lambda number, _: pass_on(number, child.pid))
    code = child.wait()
    return 128 - code if code < 0 else code


def queue_and_run(command):
    asked = time.time()
    ticket = {'command': shlex.join(command)[:120], 'folder': os.getcwd(), 'asked': asked, 'started': None}
    with wait_for_turn(ticket):
        started = time.time()
        if started - asked > 5:
            say(f'started after waiting {started - asked:.0f} s')
        code = run(command)
        log(f'waited {started - asked:.0f} s, ran {time.time() - started:.0f} s, exit {code}: {ticket["command"]} (in {ticket["folder"]})')
    return code


def status():
    with queue_lock():
        tickets = live_tickets()
    for t in tickets:
        since = t['started'] or t['asked']
        print(f'{"Running" if t["started"] else "Waiting"} {(time.time() - since) / 60:.0f} min: {t["command"]} (in {t["folder"]})')
    if not tickets:
        print('Free')
    if (HOME / 'log').exists():
        print('\nRecent:\n' + '\n'.join((HOME / 'log').read_text().splitlines()[-10:]))


# --- the hook: which commands are heavy ---

SCRIPTS = {'build', 'test'}
SUBCOMMANDS = {
    'cargo': {'build', 'test', 'check', 'clippy', 'bench', 'run', 'doc', 'nextest', 'install'},
    'swift': {'build', 'test'}, 'next': {'build'}, 'vite': {'build'}, 'playwright': {'test'}, 'turbo': {'build', 'run', 'test'},
    'docker': {'build', 'buildx'}, 'npm': SCRIPTS, 'pnpm': SCRIPTS, 'yarn': SCRIPTS, 'bun': SCRIPTS, 'expo': {'run:ios', 'run:android'},
}
ALWAYS = {'pytest', 'xcodebuild', 'ffmpeg', 'vitest', 'jest', 'gradle', 'gradlew'}
# A single test, a single video frame, or only a question about the tool.
LIGHT = re.compile(r'::|^(--version|-version|-V|--help|-h|-list|-showBuildSettings|-showdestinations|--collect-only|--co|-vframes|-frames:v)$')
PREFIXES = {'timeout', 'nice', 'time', 'env', 'nohup', 'command', 'exec', 'caffeinate', 'uv', 'poetry', 'run', 'npx', 'bunx', 'xcrun'}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1(.*?)\n.*?^\s*\2\s*$", re.S | re.M)


def simple_commands(line):
    """The words of each simple command in a shell line. Raises ValueError when it can't be split."""
    lexer = shlex.shlex(HEREDOC.sub(r'\3', line).replace('\\\n', ' ').replace('\n', ' ; '), posix=True, punctuation_chars=';&|()')
    lexer.whitespace_split = True
    lexer.commenters = ''
    words = []
    for token in lexer:
        if token and set(token) <= set(';&|()'):
            yield words
            words = []
        else:
            words.append(token)
    yield words


def heavy_name(words):
    """The heavy tool this command runs, or None."""
    words = list(words)
    wrapped = False
    while words:
        name = os.path.basename(words[0])
        if '=' in words[0] and re.match(r'\w+=', words[0]):
            words.pop(0)
        elif name in PREFIXES:
            words.pop(0)
            wrapped = True
        elif wrapped and (words[0].startswith('-') or re.fullmatch(r'\d+[smh]?', words[0])):
            words.pop(0)
        elif re.fullmatch(r'python[\d.]*', name) and words[1:2] == ['-m']:
            words = words[2:]
        else:
            break
    if not words or any(LIGHT.search(word) for word in words[1:]):
        return None
    name = os.path.basename(words[0])
    if name in ALWAYS:
        return name
    rest = [word for word in words[1:] if not word.startswith(('-', '+')) and word != 'run' or name == 'turbo']
    return f'{name} {rest[0]}' if rest and rest[0] in SUBCOMMANDS.get(name, ()) else None


def skipped_queue(line):
    try:
        commands = list(simple_commands(line))
    except ValueError:
        return None
    return next((name for name in map(heavy_name, commands) if name), None)


def hook():
    if sys.platform != 'darwin' or not shutil.which('heavy'):
        return
    try:
        name = skipped_queue(json.load(sys.stdin)['tool_input']['command'])
    except (ValueError, KeyError, TypeError):
        return
    if name:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': TURNED_BACK.format(name=name)}}))


def main(args):
    if not args or args[0] in ('-h', '--help'):
        print(USAGE)
        return 0 if args else 2
    if args == ['hook']:
        return hook()
    if args == ['status']:
        return status()
    if args[0] == '--now' or os.environ.get('HEAVY_RUNNING'):  # inside a heavy command, waiting would never end
        return run(args[1:] if args[0] == '--now' else args) if args != ['--now'] else 2
    return queue_and_run(args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
