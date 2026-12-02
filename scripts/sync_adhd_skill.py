#!/usr/bin/env python3
"""Refresh the upstream i-have-adhd skill without installing plugins or hooks."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import uuid


SOURCE = 'https://codeload.github.com/ayghri/i-have-adhd/tar.gz/refs/heads/main'
REPO = 'https://github.com/ayghri/i-have-adhd'
FILES = ('SKILL.md', 'agents/openai.yaml', 'agents/gemini.toml')
LABEL = 'com.idonov.i-have-adhd-update'
MAX_SIZE = 256 * 1024


def download_tarball():
    payload = subprocess.check_output([
        'curl', '--fail', '--silent', '--show-error', '--max-time', '30', SOURCE,
    ])
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:gz') as archive:
        files = {}
        for name in FILES:
            member = archive.getmember(f'i-have-adhd-main/skills/i-have-adhd/{name}')
            if not member.isfile() or not 0 < member.size <= MAX_SIZE:
                raise ValueError(f'Invalid upstream file: {name}')
            files[name] = archive.extractfile(member).read()
    return files


def download_git():
    with tempfile.TemporaryDirectory() as temp:
        checkout = Path(temp) / 'repo'
        subprocess.run(
            ['git', 'clone', '--quiet', '--depth', '1', '--branch', 'main', REPO, str(checkout)],
            check=True, timeout=60, stdin=subprocess.DEVNULL,
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
        )
        files = {}
        for name in FILES:
            path = checkout / 'skills/i-have-adhd' / name
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_SIZE:
                raise ValueError(f'Invalid upstream file: {name}')
            files[name] = path.read_bytes()
    return files


def download():
    # Sandboxed agents (e.g. Claude Code cloud sessions) often proxy GitHub so that
    # git clones of public repos work but codeload tarballs are refused.
    try:
        return download_tarball()
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
        print(f'Tarball download failed ({error}); trying git clone.', file=sys.stderr)
        return download_git()


def refresh(home):
    root = home / '.local/share/i-have-adhd'
    current = root / 'current'
    files = download()
    if b'name: i-have-adhd' not in files['SKILL.md'].splitlines():
        raise ValueError('Unexpected upstream skill name')
    if all((current / name).is_file() and (current / name).read_bytes() == data
           for name, data in files.items()):
        return current

    versions = root / 'versions'
    versions.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staging = Path(temp)
        snapshot = staging / 'skill'
        (snapshot / 'agents').mkdir(parents=True)
        for name, data in files.items():
            (snapshot / name).write_bytes(data)
        version = versions / uuid.uuid4().hex
        snapshot.rename(version)
        link = staging / 'current'
        link.symlink_to(version.relative_to(root), target_is_directory=True)
        os.replace(link, current)
    return current


if __name__ == '__main__':
    refresh(Path.home())
