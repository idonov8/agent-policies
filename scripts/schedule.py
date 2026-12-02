"""Run an updater script daily through a macOS LaunchAgent."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile


def install_schedule(home, script, root, label, hour, minute):
    # Copy the updater so the job doesn't depend on the checkout that installed it.
    updater = root / Path(script).name
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staged = Path(temp) / updater.name
        shutil.copyfile(script, staged)
        os.replace(staged, updater)
    launch_agents = home / 'Library/LaunchAgents'
    launch_agents.mkdir(parents=True, exist_ok=True)
    plist = launch_agents / f'{label}.plist'
    config = plistlib.dumps({
        'Label': label,
        'ProgramArguments': [sys.executable, str(updater)],
        'RunAtLoad': True,
        'StartCalendarInterval': {'Hour': hour, 'Minute': minute},
        'StandardErrorPath': str(root / 'update.log'),
        # launchd's default PATH finds /usr/bin/git, Apple's stub, which fails until
        # the Xcode license is accepted. Use the tools the installer itself found.
        'EnvironmentVariables': {'PATH': os.environ.get('PATH', '/usr/bin:/bin')},
    })
    domain = f'gui/{os.getuid()}'
    service = f'{domain}/{label}'
    loaded = subprocess.run(['launchctl', 'print', service], capture_output=True).returncode == 0
    if loaded and plist.is_file() and plist.read_bytes() == config:
        return
    if loaded:
        subprocess.run(['launchctl', 'bootout', service], check=True)
    if not plist.is_file() or plist.read_bytes() != config:
        plist.write_bytes(config)
    subprocess.run(['launchctl', 'bootstrap', domain, str(plist)], check=True)
