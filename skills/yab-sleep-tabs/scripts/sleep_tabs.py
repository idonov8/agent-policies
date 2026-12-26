#!/usr/bin/env python3
"""Put idle pinned and kept Yab tabs to sleep, only where nothing can be lost.

Previews by default; --apply puts the safe ones to sleep. Works on the space on screen.
"""
import argparse
import glob
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

YAB_DATA = Path.home() / 'Library/Application Support/Yab'

# Pages whose drafts, calls or unsaved canvas a snapshot can't show reliably.
RISKY_HOSTS = re.compile(
    r'(^|\.)(localhost|127\.0\.0\.1|mail\.|docs\.google|drive\.google|meet\.google|notion|figma|linear\.app|sanity|'
    r'slack|discord|whatsapp|telegram|messenger|teams\.|zoom|claude\.ai|chatgpt|openai|spotify|youtube|music\.|'
    r'privateemail|proton|miro|canva|codepen|colab)|studio',
    re.I,
)
CONTROL = re.compile(r'^(?:f\d+)?e\d+ (.*)$', re.M)
TYPED = re.compile(r'^(textbox|searchbox|combobox|spinbutton|slider|listbox)\b', re.I)

READ_TABS = """
const parse = (x) => (typeof x === 'string' ? JSON.parse(x) : x);
const all = []; let c;
for (let offset = 0; ; offset += 50) {
  c = parse(await native_context({ limit: 50, offset }));
  all.push(...c.tabs);
  if (!c.hasMoreTabs || !c.tabs.length) break;
}
const lines = parse(await tabs({ full: true, limit: 500 }));
console.log('JSON' + JSON.stringify({
  space: c.activeSpaceId, name: (c.spaces.find((s) => s.id === c.activeSpaceId) || {}).name,
  awake: c.sites.keptAwake, lines: lines.map((l) => l.line),
  tabs: all.map(({ id, title, url, kept, pinned, active, agentTab, splitPartnerId, lastUsed }) =>
    ({ id, title, url, kept, pinned, active, agentTab, splitPartnerId, lastUsed })),
}));
"""
READ_PAGES = """
const out = {};
for (const id of IDS) {
  try { const s = await tab(id).snapshot(); out[id] = typeof s === 'string' ? s : JSON.stringify(s); }
  catch (e) { out[id] = null; }
}
const controls = {};
for (const id of IDS) controls[id] = out[id] === null ? null : out[id].split('\\n').filter((l) => /^(f\\d+)?e\\d+ /.test(l)).join('\\n');
console.log('JSON' + JSON.stringify(controls));
"""
SLEEP = """
const r = await native_apply({ action: 'tabs.close', target: { kind: 'space', id: SPACE },
  arguments: { tabs: IDS, includePinned: true }, requestId: 'sleep-tabs-' + Date.now() });
const v = typeof r === 'string' ? JSON.parse(r) : r;
console.log('JSON' + JSON.stringify({ status: v.status, error: v.error }));
"""


def yab(script, **values):
    head = ''.join(f'const {name} = {json.dumps(value)};\n' for name, value in values.items())
    done = subprocess.run(['yab', 'exec', '-', '--timeout', '45', '--output-limit', '32000'],
                          input=head + script, capture_output=True, text=True, timeout=55)
    for line in done.stdout.splitlines():
        if line.startswith('JSON'):
            return json.loads(line[4:])
    sys.exit(f'Yab did not answer, nothing was changed: {(done.stderr or done.stdout).strip()[:400]}')


def minutes_since(stamp, now):
    return (now - datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()) / 60


def yab_uptime_minutes():
    status = subprocess.run(['yab', 'status', '--json'], capture_output=True, text=True).stdout
    try:
        pid = json.loads(status)['pid']
    except (ValueError, KeyError):
        sys.exit('Yab is not running.')
    age = subprocess.run(['ps', '-o', 'etime=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    days, _, clock = age.rpartition('-')
    total = 0
    for part in clock.split(':'):
        total = total * 60 + int(part)
    return (int(days or 0) * 86400 + total) / 60


def saved_pages():
    homes = {}
    for path in glob.glob(str(YAB_DATA / 'session*.json')):
        try:
            tabs = json.loads(Path(path).read_text()).get('tabs', [])
        except (ValueError, AttributeError, OSError):
            continue
        for tab in tabs:
            if tab.get('id') and tab.get('home'):
                homes[tab['id'].upper()] = tab['home']
    return homes


def why_not(tab, line, home, idle, min_idle, uptime, kept_awake):
    """Reason to leave a tab alone, judged without reading its page. None means read it next."""
    host = re.sub(r'^\w+://', '', tab['url']).split('/')[0].split(':')[0]
    if tab['agentTab']:
        return 'an agent is using it'
    if tab['active'] or tab['splitPartnerId']:
        return 'on screen'
    if not (tab['kept'] or tab['pinned']):
        return "today's tab: sleeping it would close it"
    if idle > uptime:
        return 'already asleep'
    if idle < min_idle:
        return f'used {idle:.0f} min ago'
    if host in kept_awake:
        return 'you keep this site awake'
    if RISKY_HOSTS.search(host):
        return 'drafts, calls or editors here can be hidden'
    if not home or not line or not line.endswith(', ' + home):
        return 'not on its saved page: you would lose your place'
    return None


def unsaved(controls):
    """Reason a page may hold unsent input, from the controls in its snapshot."""
    if controls is None:
        return 'its page could not be read'
    for control in CONTROL.findall(controls):
        if TYPED.match(control) and 'value=""' not in control and ' empty' not in control:
            return 'something is filled in'
        if re.search(r'\bchecked\b', re.sub(r'"[^"]*"', '', control)):
            return 'a choice is ticked'
    return None


def yab_memory_mb():
    out = subprocess.run(['top', '-l', '1', '-n', '3000', '-stats', 'mem,command'], capture_output=True, text=True).stdout
    sizes = re.findall(r'^\s*([\d.]+)([KMG])\S*\s+(?:YabCore|yab)\b', out, re.M | re.I)
    return round(sum(float(n) * {'K': 1 / 1024, 'M': 1, 'G': 1024}[unit] for n, unit in sizes))


def plan(min_idle):
    state, homes, uptime, now = yab(READ_TABS), saved_pages(), yab_uptime_minutes(), time.time()
    lines = {line.split(' ', 1)[0].upper(): line for line in state['lines']}
    verdicts = {}
    for tab in state['tabs']:
        verdicts[tab['id']] = why_not(tab, lines.get(tab['id'][:8].upper()), homes.get(tab['id'].upper()),
                                      minutes_since(tab['lastUsed'], now), min_idle, uptime, state['awake'])
    unread = [tab_id for tab_id, reason in verdicts.items() if reason is None]
    if unread:
        for tab_id, controls in yab(READ_PAGES, IDS=unread).items():
            verdicts[tab_id] = unsaved(controls)
    return state, verdicts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='put the safe tabs to sleep')
    parser.add_argument('--idle', type=int, default=60, metavar='MIN', help='minutes unused (default 60, at least 15)')
    args = parser.parse_args()
    state, verdicts = plan(max(15, args.idle))
    titles = {tab['id']: tab['title'][:60] for tab in state['tabs']}
    safe = [tab_id for tab_id, reason in verdicts.items() if reason is None]
    print(f"Space: {state['name']} ({len(titles)} tabs)\n\nSafe to sleep ({len(safe)}):")
    print('\n'.join(f'  {titles[i]}' for i in safe) or '  none')
    print('\nLeft alone:')
    for reason in sorted({r for r in verdicts.values() if r}):
        group = [titles[i] for i, r in verdicts.items() if r == reason]
        print(f"  {reason} ({len(group)})" + ('' if reason == 'already asleep' else ''.join(f'\n    - {t}' for t in group)))
    if not args.apply or not safe:
        return
    before = yab_memory_mb()
    result = yab(SLEEP, SPACE=state['space'], IDS=safe)
    if result.get('error') or result.get('status') in ('failed', 'needs_user'):
        sys.exit(f'\nYab did not do it: {result}')
    time.sleep(8)
    missing = [titles[i] for i in safe if i not in {tab['id'] for tab in yab(READ_TABS)['tabs']}]
    if missing:
        sys.exit(f'\nRows missing, press Cmd+Z in Yab now: {missing}')
    print(f'\nAsleep: {len(safe)}. Every row is still there. Yab memory: {before} MB -> {yab_memory_mb()} MB')


if __name__ == '__main__':
    main()
