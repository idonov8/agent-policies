#!/usr/bin/env python3
"""logicq: agents take turns on Logic Pro on this Mac. The simulator queue's simq.py explains how."""
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'simulator-queue/scripts'))
import simq  # noqa: E402

OPEN_PROJECTS = '''set text item delimiters to linefeed
tell application "Logic Pro" to return (get name of documents) as text'''


def logic_in_use():
    lines = []
    if re.search(r'<key>IOConsoleLocked</key>\s*<true/>', simq.output('ioreg', '-n', 'Root', '-d1', '-a')):
        lines.append("The Mac's screen is locked, so Logic Pro can't be driven until Ido unlocks it.")
    if not simq.output('pgrep', '-x', 'Logic Pro'):  # asking a closed Logic for its projects would open it
        return [*lines, 'Logic Pro is not running.']
    try:
        asked = subprocess.run(['osascript', '-e', OPEN_PROJECTS], capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        return [*lines, 'Logic Pro is running but does not answer. It probably shows a dialog.']
    projects = asked.stdout.strip().splitlines()
    if not projects:
        return [*lines, 'Logic Pro is running with no project open.']
    return [*lines, 'Open in Logic Pro now. Never close or save a project you did not open:', *(f'- {name}' for name in projects)]


LOGIC = simq.Queue(
    command='logicq', full_name='Logic Pro', name='Logic Pro', title='Logic queue',
    before_leaving='close every project you opened and any dialog first, and leave Logic open', in_use=logic_in_use)

if __name__ == '__main__':
    sys.exit(simq.main(LOGIC))
