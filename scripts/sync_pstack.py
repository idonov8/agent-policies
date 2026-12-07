#!/usr/bin/env python3
"""Keep a local copy of pstack for agents that can't install it as a plugin.

Claude Code gets pstack as a plugin. Codex, Gemini CLI and Cursor read skills
from ~/.agents/skills, so the installer links this copy's skills there, and the
daily run links skills added upstream since.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid


REPO = 'https://github.com/cursor/plugins'
LABEL = 'com.idonov.pstack-update'
KEEP_VERSIONS = 3


def git(*args):
    return subprocess.run(
        ['git', *args], check=True, timeout=180, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
    ).stdout


def refresh(home):
    root = home / '.local/share/pstack'
    current = root / 'current'
    marker = current / '.upstream-commit'
    head = git('ls-remote', REPO, 'refs/heads/main').split()[0]
    if marker.is_file() and marker.read_text().strip() == head:
        return current

    versions = root / 'versions'
    versions.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        checkout = Path(temp) / 'repo'
        git('clone', '--quiet', '--depth', '1', '--branch', 'main', REPO, str(checkout))
        source = checkout / 'pstack'
        if not (source / 'skills/poteto-mode/SKILL.md').is_file():
            raise ValueError('upstream has no pstack/skills/poteto-mode')
        (source / '.upstream-commit').write_text(head + '\n')
        version = versions / uuid.uuid4().hex
        source.rename(version)
        link = Path(temp) / 'current'
        link.symlink_to(version.relative_to(root), target_is_directory=True)
        os.replace(link, current)

    # Sessions that started on an older copy may still read it, so keep a few.
    old = [path for path in versions.iterdir() if path.resolve() != current.resolve()]
    for path in sorted(old, key=lambda p: p.stat().st_mtime)[:-(KEEP_VERSIONS - 1)]:
        shutil.rmtree(path)
    return current


def link_skills(home, current):
    """Link new pstack skills and drop links to removed ones.

    Never replaces an existing entry: a skill of the same name from
    agent-policies wins, and the installer settles real conflicts.
    """
    skills = home / '.agents/skills'
    skills.mkdir(parents=True, exist_ok=True)
    for skill_file in (current / 'skills').glob('*/SKILL.md'):
        entry = skills / skill_file.parent.name
        if not os.path.lexists(entry):
            target = current / 'skills' / skill_file.parent.name
            entry.symlink_to(os.path.relpath(target, skills), target_is_directory=True)
    for entry in skills.iterdir():
        if entry.is_symlink() and not entry.exists() and \
                '.local/share/pstack/current/skills/' in os.readlink(entry):
            entry.unlink()


if __name__ == '__main__':
    home = Path.home()
    link_skills(home, refresh(home))
