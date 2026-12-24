#!/usr/bin/env python3
"""simq: agents take turns on this Mac's iOS simulator.

`join` takes the simulator or queues this T3 thread for it. `leave` hands it to the next
thread and wakes that thread with a T3 message. `start` makes launchd run `tick` every
minute, which does the same when a holder finished without leaving, so nobody has to coordinate.

Other queues run on this code too, such as logicq in the logic-queue skill. A `Queue` holds what differs.
"""
import argparse
import contextlib
import dataclasses
import fcntl
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time
from typing import Callable

T3 = os.environ.get('T3CODE_CLI_PATH') or str(Path.home() / '.t3/bin/t3')
MINUTE = 60
NUDGE_AFTER = 2 * MINUTE     # a holder's turn has been over this long
ANSWER_WITHIN = 10 * MINUTE  # then it has this long to answer
OVERRUN = 30 * MINUTE        # a holder still working may overrun by this much
RETRY_FAILED = 15 * MINUTE   # a thread whose run failed, e.g. on a usage limit
FORGET_AFTER = 24 * 60 * MINUTE
MAX_MINUTES = 240
METRO_PORT = 8081
NOT_RUNNING = 69
QUEUED = 75                  # so `simq join && run` doesn't run while queued

WAKE = ('{queue.command}: {queue.full_name} is yours for {minutes} minutes. Run `{queue.command} join` to confirm, '
        'then do: {reason}. Run `{queue.command} leave` as soon as you are done.')
NUDGE = ('{queue.command}: you hold {queue.full_name}, your turn is over and other threads are waiting. '
         'Done with it: run `{queue.command} leave`. '
         'Something of yours is still running on it: run `{queue.command} renew --minutes N`. '
         'Without either, it goes to the next thread in 10 minutes.')
LOST = ('{queue.command}: {queue.full_name} went to the next thread because {why}. Do not touch it. '
        'If you still need it, run `{queue.command} join` again.')


@dataclasses.dataclass(frozen=True)
class Queue:
    command: str
    full_name: str       # in messages to other threads
    name: str            # in what the command prints
    title: str           # of the queue itself
    before_leaving: str
    in_use: Callable     # returns lines on what is running now, so a thread notices leftovers or someone who skipped the queue

    @property
    def label(self):
        return f'com.idonov.{self.command}'

    @property
    def home(self):
        return Path(os.environ.get(f'{self.command.upper()}_HOME') or Path.home() / '.local/state' / self.command)

    def log(self, line):
        with open(self.home / 'log', 'a') as out:
            out.write(f'{time.strftime("%Y-%m-%d %H:%M")} {line}\n')


def clock(at):
    return time.strftime('%H:%M', time.localtime(at))


def capitalized(text):
    return text[0].upper() + text[1:]


def forget_messages(state, thread):
    state['outbox'] = [m for m in state['outbox'] if m['thread'] != thread]


def grant(state, entry, now):
    state['queue'] = [e for e in state['queue'] if e['thread'] != entry['thread']]
    state['holder'] = {**entry, 'since': now, 'until': now + entry['minutes'] * MINUTE,
                       'renewed': False, 'idle_since': None, 'nudged_at': None}


def why_release(queue, state, now, look):
    """Why the holder should lose it now, or None. Nudges it first when it can."""
    holder = state['holder']
    status = look(holder['thread'])
    if status is None:  # T3 is unreachable, so nothing is known about the holder
        return None
    if status == 'gone':
        return 'its thread is gone'
    if status == 'busy':
        holder['idle_since'] = None
        ready = any(look(e['thread']) in ('idle', 'failed') for e in state['queue'])
        return 'it ran over its time' if ready and now >= holder['until'] + OVERRUN else None
    holder['idle_since'] = holder['idle_since'] or now
    if holder['renewed']:
        if now < holder['until']:
            return None
        holder.update(renewed=False, nudged_at=None)
    if not state['queue']:
        return None
    if status == 'asking':  # a message would be taken as Ido's answer, so it can't be nudged
        return 'it was waiting for an answer' if now - holder['idle_since'] >= ANSWER_WITHIN else None
    if holder['nudged_at']:
        return f'its turn ended without `{queue.command} leave`' if now - holder['nudged_at'] >= ANSWER_WITHIN else None
    if now - holder['idle_since'] >= NUDGE_AFTER:
        holder['nudged_at'] = now
        state['outbox'].append({'kind': 'nudge', 'thread': holder['thread'], 'text': NUDGE.format(queue=queue)})
    return None


def advance(queue, state, now, look, log=lambda line: None):
    """Take it from a holder that is done with it, and give it to the first thread ready for it."""
    holder = state['holder']
    why = holder and why_release(queue, state, now, look)
    if why:
        log(f'took it from {holder["title"]}: {why}')
        state['holder'] = None
        forget_messages(state, holder['thread'])
        if look(holder['thread']) == 'failed':
            entry = {key: holder[key] for key in ('thread', 'title', 'reason', 'minutes', 'joined')}
            state['queue'].insert(0, {**entry, 'not_before': now + RETRY_FAILED})
        else:
            state['outbox'].append({'kind': 'lost', 'thread': holder['thread'], 'text': LOST.format(queue=queue, why=why)})
    for entry in list(state['queue']):
        if now - entry['joined'] > FORGET_AFTER or look(entry['thread']) == 'gone':
            log(f'dropped {entry["title"]} from the queue')
            state['queue'].remove(entry)
    if state['holder']:
        return
    for entry in state['queue']:
        # A busy thread would leave it unused until its turn ends, so it doesn't block the ones behind it.
        if now >= entry.get('not_before', 0) and look(entry['thread']) in ('idle', 'failed'):
            grant(state, entry, now)
            log(f'gave it to {entry["title"]} and woke it: {entry["reason"]}')
            state['outbox'].append({'kind': 'wake', 'thread': entry['thread'], 'text': WAKE.format(queue=queue, **entry)})
            return


def deliver(state, look, send):
    kept = []
    for message in state['outbox']:
        status = look(message['thread'])
        if status == 'gone' or (status == 'busy' and message['kind'] == 'nudge'):
            continue
        # Never message a thread that is asking Ido something: T3 would take it as the answer.
        if status in (None, 'asking') or not send(message['thread'], message['text']):
            kept.append(message)
    state['outbox'] = kept


def t3(*args):
    try:
        return subprocess.run([T3, 'thread', *args], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def send(thread, text):
    done = t3('send', thread, text)
    return done is not None and done.returncode == 0


class Threads:
    """What T3 says about each thread, asked once per command."""
    def __init__(self):
        self.seen = {}

    def info(self, thread):
        if thread not in self.seen:
            self.seen[thread] = self.ask(thread)
        return self.seen[thread]

    def look(self, thread):
        return self.info(thread)[0]

    def title(self, thread):
        return self.info(thread)[1] or thread

    @staticmethod
    def ask(thread):
        done = t3('show', thread, '--messages', '1', '--json')
        if done is None:
            return None, None
        if done.returncode:
            return ('gone' if 'no longer available' in done.stdout + done.stderr else None), None
        try:
            info = json.loads(done.stdout)['thread']
        except (ValueError, KeyError):
            return None, None
        if info.get('archived'):
            status = 'gone'
        elif info.get('pendingRequestCount'):
            status = 'asking'
        elif info.get('activeRunId') or info.get('status') in ('running', 'queued', 'starting'):
            status = 'busy'
        else:
            status = 'failed' if info.get('status') == 'failed' else 'idle'
        return status, info.get('title')


def read_state(queue):
    path = queue.home / 'state.json'
    return json.loads(path.read_text()) if path.exists() else {'holder': None, 'queue': [], 'outbox': []}


@contextlib.contextmanager
def locked_state(queue):
    queue.home.mkdir(parents=True, exist_ok=True)
    with open(queue.home / 'lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_state(queue)
        yield state
        staged = queue.home / 'state.json.tmp'
        staged.write_text(json.dumps(state, indent=2) + '\n')
        os.replace(staged, queue.home / 'state.json')


def output(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def simulator_in_use():
    lines = []
    for pid in output('lsof', '-nP', f'-iTCP:{METRO_PORT}', '-sTCP:LISTEN', '-t').split():
        folder = [line[1:] for line in output('lsof', '-a', '-p', pid, '-d', 'cwd', '-Fn').splitlines() if line[0] == 'n']
        lines.append(f'- Metro port {METRO_PORT}: pid {pid} in {folder[0] if folder else "an unknown folder"}')
    lines += [f'- Booted: {line.strip()}' for line in output('xcrun', 'simctl', 'list', 'devices', 'booted').splitlines()
              if '(Booted)' in line]
    return lines and ['Running now. If it is not yours, check whose it is before you stop or reuse it:', *lines]


SIMULATOR = Queue(
    command='simq', full_name='the iOS simulator', name='the simulator', title='simulator queue',
    before_leaving='stop your Metro first and leave the simulator booted', in_use=simulator_in_use)


def service(queue):
    return f'gui/{os.getuid()}/{queue.label}'


def is_running(queue):
    try:
        return subprocess.run(['launchctl', 'print', service(queue)], capture_output=True).returncode == 0
    except OSError:
        return False


def start(queue):
    if sys.platform != 'darwin':
        sys.exit(f'{queue.command} is for {queue.full_name} of a Mac. Nothing to start here.')
    if not os.access(T3, os.X_OK):
        sys.exit(f'{queue.command} wakes threads with the t3 command, which is not at {T3}. Open T3 Code once to install it.')
    script = Path(sys.argv[0]).resolve()
    command = Path.home() / '.local/bin' / queue.command
    if command.exists() and not command.is_symlink():
        sys.exit(f'{command} is a file {queue.command} did not create. Move it first.')
    command.parent.mkdir(parents=True, exist_ok=True)
    command.unlink(missing_ok=True)
    command.symlink_to(script)
    queue.home.mkdir(parents=True, exist_ok=True)
    plist = Path.home() / f'Library/LaunchAgents/{queue.label}.plist'
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({
        'Label': queue.label,
        'ProgramArguments': ['/usr/bin/python3', str(script), 'tick'],
        'RunAtLoad': True,
        'StartInterval': MINUTE,
        'StandardErrorPath': str(queue.home / 'tick.log'),
        'EnvironmentVariables': {'T3CODE_CLI_PATH': T3},
    }))
    if is_running(queue):
        subprocess.run(['launchctl', 'bootout', service(queue)], check=True)
    subprocess.run(['launchctl', 'bootstrap', service(queue).rsplit('/', 1)[0], str(plist)], check=True)
    print(f'The {queue.title} is running, and starts again by itself after a reboot.')
    if str(command.parent) not in os.environ.get('PATH', '').split(os.pathsep):
        print(f'{command.parent} is not on PATH, so run it as {command}.')


def stop(queue):
    if is_running(queue):
        subprocess.run(['launchctl', 'bootout', service(queue)], check=True)
    (Path.home() / f'Library/LaunchAgents/{queue.label}.plist').unlink(missing_ok=True)
    print(f'The {queue.title} is stopped. Waiting threads will not be woken until `{queue.command} start`.')


def join(queue, state, me, args, threads, now):
    mine = state['holder'] and state['holder']['thread'] == me
    if not mine:
        entry = next((e for e in state['queue'] if e['thread'] == me), None)
        if not args.reason and not entry:
            sys.exit(f'Say what you need it for: {queue.command} join "what you will run" --minutes N')
        if not entry:
            entry = {'thread': me, 'title': threads.title(me), 'joined': now}
            state['queue'].append(entry)
        entry['reason'] = args.reason or entry['reason']
        entry['minutes'] = args.minutes or entry.get('minutes', 30)
        advance(queue, state, now, threads.look, queue.log)
        if not state['holder']:
            grant(state, entry, now)
            queue.log(f'gave it to {entry["title"]}: {entry["reason"]}')
    holder = state['holder']
    if holder['thread'] == me:
        print(f'{capitalized(queue.name)} is yours until {clock(holder["until"])}. Run `{queue.command} leave` as soon as you '
              f'are done: {queue.before_leaving}.\n'
              f'Need longer, or ending your turn while something still runs on it: `{queue.command} renew --minutes N`.',
              *queue.in_use(), sep='\n')
        return 0
    ahead = [e['thread'] for e in state['queue']].index(me)
    wait = max(0, holder['until'] - now) // MINUTE + sum(e['minutes'] for e in state['queue'][:ahead])
    print(f'Queued, {ahead} waiting ahead of you. {holder["title"]} has {queue.name} until {clock(holder["until"])}; '
          f'your turn is in about {wait:.0f} min.\n'
          f'Do not touch {queue.name}, and do not poll or sleep. Do other work if you have any, then end your turn: '
          'a message in this thread wakes you when it is yours.\n'
          'If you are a subagent, report to your parent that this is queued. It gets the message.')
    return QUEUED


def leave(queue, state, me, now, threads):
    holder = state['holder']
    if holder and holder['thread'] == me:
        state['holder'] = None
        queue.log(f'{holder["title"]} left after {(now - holder["since"]) / MINUTE:.0f} min')
        print('Released.')
    elif any(e['thread'] == me for e in state['queue']):
        state['queue'] = [e for e in state['queue'] if e['thread'] != me]
        print('Left the queue.')
    else:
        print(f'You neither held {queue.name} nor were in the queue.')
    forget_messages(state, me)
    advance(queue, state, now, threads.look, queue.log)


def renew(queue, state, me, minutes, now):
    holder = state['holder']
    if not holder or holder['thread'] != me:
        print(f'You do not hold {queue.name}. Do not touch it; run `{queue.command} join` to queue.')
        return 1
    holder.update(until=now + minutes * MINUTE, renewed=True, nudged_at=None)
    print(f'{capitalized(queue.name)} is yours until {clock(holder["until"])}.')
    return 0


def show(queue, state):
    holder = state['holder']
    print('Queue: ' + ('running' if is_running(queue) else 'NOT running'))
    print(f'In use: {holder["title"]} until {clock(holder["until"])} ({holder["reason"]})' if holder else 'Free')
    for place, entry in enumerate(state['queue'], 1):
        print(f'{place}. {entry["title"]}, {entry["minutes"]} min ({entry["reason"]})')
    for line in queue.in_use():
        print(line)
    if (queue.home / 'log').exists():
        print('\nRecent:\n' + '\n'.join((queue.home / 'log').read_text().splitlines()[-10:]))


def check(queue, me):
    if not is_running(queue):
        return 0
    holder = read_state(queue)['holder']  # without the lock, which a tick keeps while it asks T3 about threads
    if holder and holder['thread'] == me:
        return 0
    print(f"{queue.command}: it is not this thread's turn on {queue.full_name}. Run `{queue.command} join` first.", file=sys.stderr)
    return QUEUED


def minutes(text):
    value = int(text)
    if not 1 <= value <= MAX_MINUTES:
        raise argparse.ArgumentTypeError(f'must be 1 to {MAX_MINUTES}')
    return value


def main(queue):
    parser = argparse.ArgumentParser(prog=queue.command, description=f'Take turns on {queue.full_name} of this Mac.')
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('join', help=f'take {queue.name}, or queue and get woken when it is your turn')
    command.add_argument('reason', nargs='?', help='what you will run on it')
    command.add_argument('--minutes', type=minutes, help='your estimate of how long you need it (default 30)')
    commands.add_parser('leave', help=f'release {queue.name}, or leave the queue')
    command = commands.add_parser('renew', help=f'keep {queue.name} for longer')
    command.add_argument('--minutes', type=minutes, required=True, help='from now')
    commands.add_parser('status', help='show who has it, who waits and what happened')
    commands.add_parser('check', help="for scripts: fail when the queue is running and it is not this thread's turn")
    commands.add_parser('start', help='set up the queue on this Mac and keep it running')
    commands.add_parser('stop', help='turn the queue off')
    commands.add_parser('tick', help='run by launchd every minute')
    args = parser.parse_args()
    if args.command in ('start', 'stop'):
        return {'start': start, 'stop': stop}[args.command](queue)
    me = os.environ.get('T3CODE_THREAD_ID')
    if args.command == 'check':
        return check(queue, me)
    if args.command in ('join', 'leave', 'renew') and not me:
        sys.exit(f'{queue.command} needs a T3 thread to wake: T3CODE_THREAD_ID is not set. `{queue.command} status` works anywhere.')
    if args.command == 'join' and not is_running(queue):
        print(f'The {queue.title} is not running. Ask Ido whether to start it, and run `{queue.command} start` only after a yes.')
        return NOT_RUNNING
    threads, now, code = Threads(), time.time(), 0
    with locked_state(queue) as state:
        if args.command == 'join':
            code = join(queue, state, me, args, threads, now)
        elif args.command == 'leave':
            leave(queue, state, me, now, threads)
        elif args.command == 'renew':
            code = renew(queue, state, me, args.minutes, now)
        elif args.command == 'status':
            show(queue, state)
        elif args.command == 'tick':
            advance(queue, state, now, threads.look, queue.log)
        deliver(state, threads.look, send)
    return code


if __name__ == '__main__':
    sys.exit(main(SIMULATOR))
