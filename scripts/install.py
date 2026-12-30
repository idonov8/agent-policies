#!/usr/bin/env python3
"""Install symlinks with backups; preserve credentials and hooks."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, json, os, shlex, shutil, subprocess, sys, tarfile
import sync_adhd_skill, sync_pstack
from schedule import install_schedule
ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--home", type=Path, default=Path.home(), help="Explicit installation home (use a temporary directory to test).")
HOME = parser.parse_args().home.expanduser().resolve()
# Claude Code profiles run with CLAUDE_CONFIG_DIR=~/.claude-<name>; each keeps its own .claude.json there.
CLAUDE_DIRS = [HOME / '.claude', *sorted(path.parent for path in HOME.glob('.claude-*/.claude.json'))]
SKILL_DIRS = [HOME / '.agents/skills', *(directory / 'skills' for directory in CLAUDE_DIRS)]
subprocess.run(['python3', str(ROOT / 'scripts/render.py'), '--check'], check=True)
backup = HOME / '.local/state/agent-policies/backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
backup.mkdir(parents=True, mode=0o700)
os.chmod(backup, 0o700)
manifest = []
def save(path):
    record = {'path': str(path), 'existed': path.exists() or path.is_symlink()}
    if record['existed']:
        target = backup / str(len(manifest))
        if path.is_symlink():
            record['symlink'] = os.readlink(path)
        elif path.is_dir():
            shutil.copytree(path, target, symlinks=True)
            record['backup'] = str(target)
        else:
            shutil.copy2(path, target)
            record['backup'] = str(target)
    manifest.append(record)
    (backup / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
def link(path, target):
    if path.is_symlink() and path.resolve() == target.resolve():
        return
    save(path)
    if path.is_dir() and not path.is_symlink():
        archived = backup / f'original-{len(manifest) - 1}-{path.name}'
        path.rename(archived)
        manifest[-1]['moved_to'] = str(archived)
        (backup / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    elif path.exists() or path.is_symlink():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(os.path.relpath(target, path.parent), target_is_directory=target.is_dir())
link(HOME / '.codex/AGENTS.md', ROOT / 'agents/codex.md')
link(HOME / '.gemini/GEMINI.md', ROOT / 'agents/gemini.md')
for directory in CLAUDE_DIRS:
    link(directory / 'CLAUDE.md', ROOT / 'global.md')
old_rules_link = HOME / '.claude/rules'
if old_rules_link.is_symlink() and not old_rules_link.exists():
    save(old_rules_link)
    old_rules_link.unlink()
link(HOME / '.cursor/rules/global.mdc', ROOT / 'agents/cursor.mdc')
for skill_file in sorted((ROOT / 'skills').glob('*/SKILL.md')):
    skill = skill_file.parent
    if skill.name.startswith('.') or not skill_file.is_file():
        continue
    for directory in SKILL_DIRS:
        link(directory / skill.name, skill)
try:
    adhd_skill = sync_adhd_skill.refresh(HOME)
except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
    print(f'Could not refresh i-have-adhd: {error}', file=sys.stderr)
    adhd_skill = HOME / '.local/share/i-have-adhd/current'
if (adhd_skill / 'SKILL.md').is_file():
    for directory in SKILL_DIRS:
        link(directory / 'i-have-adhd', adhd_skill)
    if sys.platform == 'darwin' and HOME == Path.home().resolve():
        try:
            install_schedule(HOME, ROOT / 'scripts/sync_adhd_skill.py', HOME / '.local/share/i-have-adhd',
                             sync_adhd_skill.LABEL, 12, 15)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Could not schedule i-have-adhd updates: {error}', file=sys.stderr)
else:
    # Not fatal: a failing install would also fail cloud setup scripts and block sessions.
    print('WARNING: i-have-adhd is NOT installed: every download failed and no earlier copy exists.', file=sys.stderr)
# pstack: Claude Code installs the plugin; other agents get a synced copy in ~/.agents/skills.
if HOME == Path.home().resolve() and shutil.which('claude'):
    for directory in CLAUDE_DIRS:
        env = {key: value for key, value in os.environ.items() if key != 'CLAUDE_CONFIG_DIR'}
        if directory != HOME / '.claude':
            env['CLAUDE_CONFIG_DIR'] = str(directory)
        try:
            subprocess.run(['claude', 'plugin', 'install', 'pstack', '--marketplace', 'cursor/plugins'], env=env,
                           check=True, timeout=300, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Could not install the pstack plugin for Claude Code in {directory}: {error}', file=sys.stderr)
try:
    pstack = sync_pstack.refresh(HOME)
except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
    print(f'Could not refresh pstack: {error}', file=sys.stderr)
    pstack = HOME / '.local/share/pstack/current'
agent_skills = HOME / '.agents/skills'
if (pstack / 'skills/poteto-mode/SKILL.md').is_file():
    own = {path.parent.name for path in (ROOT / 'skills').glob('*/SKILL.md')}
    for skill_file in sorted((pstack / 'skills').glob('*/SKILL.md')):
        if skill_file.parent.name not in own:
            link(agent_skills / skill_file.parent.name, pstack / 'skills' / skill_file.parent.name)
    if sys.platform == 'darwin' and HOME == Path.home().resolve():
        try:
            install_schedule(HOME, ROOT / 'scripts/sync_pstack.py', HOME / '.local/share/pstack',
                             sync_pstack.LABEL, 12, 20)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Could not schedule pstack updates: {error}', file=sys.stderr)
else:
    print('WARNING: pstack is NOT installed for Codex, Gemini or Cursor: the download failed and no earlier copy exists.', file=sys.stderr)
# Remove links to skills since deleted from this repo or from pstack upstream.
for folder in SKILL_DIRS:
    for entry in sorted(folder.iterdir()) if folder.is_dir() else []:
        if not entry.is_symlink() or entry.exists():
            continue
        target = Path(os.path.normpath(entry.parent / os.readlink(entry)))
        if target.parent == ROOT / 'skills' or '.local/share/pstack/current/skills/' in str(target):
            save(entry)
            entry.unlink()
if sys.platform == 'darwin':
    link(HOME / '.local/bin/heavy', ROOT / 'scripts/heavy.py')
def write_json(settings, config):
    save(settings)
    mode = settings.stat().st_mode & 0o777 if settings.exists() else 0o600
    settings.parent.mkdir(parents=True, exist_ok=True)
    temp = settings.with_name(settings.name + '.agent-policies.tmp')
    temp.write_text(json.dumps(config, indent=2) + '\n')
    temp.chmod(mode)
    os.replace(temp, settings)
# Claude SessionStart hook (scripts/session_start.sh says why), the hook that sends heavy commands through
# the queue (scripts/heavy.py), the one push AGENTS.md asks agents to run, and global.md's signature rules:
# none on commits, "Opened by" on PRs. An empty `pr` would tell sessions to ignore that rule, so it holds the line itself.
refresh = shlex.quote(str(ROOT / 'scripts/session_start.sh'))
queue = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': shlex.quote(str(ROOT / 'scripts/heavy.py')) + ' hook', 'timeout': 10}]}
push = f'Bash(git -C {ROOT} push origin main)'
for directory in CLAUDE_DIRS:
    settings = directory / 'settings.json'
    config = json.loads(settings.read_text()) if settings.exists() else {}
    before = json.dumps(config)
    starts = config.setdefault('hooks', {}).setdefault('SessionStart', [])
    kept = [e for e in starts if not any(h.get('command', '').endswith('scripts/session_start.sh') for h in e.get('hooks', []))]
    config['hooks']['SessionStart'] = [*kept, {'hooks': [{'type': 'command', 'command': refresh}]}]
    if sys.platform == 'darwin':
        before_tools = config['hooks'].get('PreToolUse', [])
        kept = [e for e in before_tools if not any(h.get('command', '').endswith('scripts/heavy.py hook') for h in e.get('hooks', []))]
        config['hooks']['PreToolUse'] = [*kept, queue]
    allow = config.setdefault('permissions', {}).setdefault('allow', [])
    if push not in allow:
        allow.append(push)
    config.setdefault('attribution', {}).update(commit='', pr='Opened by <model_name> for Ido')
    if json.dumps(config) != before:
        write_json(settings, config)
settings = HOME / '.gemini/settings.json'
config = json.loads(settings.read_text()) if settings.exists() else {}
context = config.setdefault('context', {})
names = context.get('fileName', ['GEMINI.md'])
if isinstance(names, str):
    names = [names]
updated = list(dict.fromkeys([*names, 'AGENTS.md']))
if context.get('fileName') != updated:
    context['fileName'] = updated
    write_json(settings, config)
# One machine's T3 scheduled task updates pstack on every linked machine, so an unlinked one silently lacks it.
last_review = HOME / '.local/state/agent-policies/pstack-review-last-run'
stale = not last_review.exists() or datetime.now().timestamp() - last_review.stat().st_mtime > 8 * 86400
if stale and os.environ.get('CLAUDE_CODE_REMOTE') != 'true':
    print('WARNING: the weekly pstack update has not run on this machine in 8 days, so Claude Code keeps an old pstack. '
          'Add it to the weekly T3 run: see "Schedule the weekly pstack update" in the README.', file=sys.stderr)
if (ROOT / '.git').exists():
    subprocess.run(['git', '-C', str(ROOT), 'config', 'core.hooksPath', '.githooks'], check=True)
print('Installed. Private backups: ' + str(backup))
