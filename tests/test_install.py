"""Exercise installation and backups without writing to the real home directory."""
from pathlib import Path
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL_PATHS = ('.agents/skills', '.claude/skills')


class InstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve() / 'repo'
        self.home = Path(temporary.name).resolve() / 'home'
        self.home.mkdir()
        bin_dir = self.home / 'bin'
        bin_dir.mkdir()
        curl = bin_dir / 'curl'
        curl.write_text('#!/bin/sh\ncat "$SKILL_ARCHIVE"\n')
        curl.chmod(0o755)
        git = bin_dir / 'git'
        git.write_text('#!/bin/sh\n'
                       'case "$*" in\n'
                       '  *ls-remote*cursor/plugins*) [ -d "$PSTACK_REPO" ] || exit 128\n'
                       '    printf "%s\\trefs/heads/main\\n" "$PSTACK_SHA"; exit 0;;\n'
                       '  *cursor/plugins*) src=$PSTACK_REPO;;\n'
                       '  *) src=$SKILL_REPO;;\n'
                       'esac\n'
                       'for last; do :; done\n'
                       '[ -d "$src" ] || exit 128\ncp -R "$src" "$last"\n')
        git.chmod(0o755)
        self.archive = self.home / 'upstream.tar.gz'
        self.git_repo = self.home / 'upstream-repo'
        self.pstack_repo = self.home / 'pstack-upstream'
        self.env = {**{k: v for k, v in os.environ.items() if k not in ('CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_REMOTE')}, 'PATH': f'{bin_dir}{os.pathsep}{os.environ["PATH"]}',
                    'SKILL_ARCHIVE': str(self.archive), 'SKILL_REPO': str(self.git_repo),
                    'PSTACK_REPO': str(self.pstack_repo), 'PSTACK_SHA': 'a' * 40}
        self.write_upstream('initial')
        self.write_pstack('initial', ('poteto-mode', 'principle-laziness-protocol'))
        self.repo.mkdir()
        for directory in ('scripts', 'skills'):
            shutil.copytree(ROOT / directory, self.repo / directory)
        shutil.copy2(ROOT / 'global.md', self.repo / 'global.md')
        fixture = self.repo / 'skills/fixture-skill'
        fixture.mkdir()
        (fixture / 'SKILL.md').write_text('---\nname: fixture-skill\ndescription: Test fixture\n---\n')
        (self.repo / 'agents').mkdir()
        subprocess.run(
            [sys.executable, str(self.repo / 'scripts/render.py')],
            check=True, capture_output=True, text=True,
        )

    @staticmethod
    def upstream_files(version):
        return (
            ('SKILL.md', f'---\nname: i-have-adhd\n---\n{version}\n'.encode()),
            ('agents/openai.yaml', b'policy: {allow_implicit_invocation: false}\n'),
            ('agents/gemini.toml', b'description = "fixture"\n'),
        )

    def write_upstream(self, version):
        with tarfile.open(self.archive, 'w:gz') as archive:
            for name, data in self.upstream_files(version):
                member = tarfile.TarInfo(f'i-have-adhd-main/skills/i-have-adhd/{name}')
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))

    def write_git_upstream(self, version):
        for name, data in self.upstream_files(version):
            path = self.git_repo / 'skills/i-have-adhd' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def write_pstack(self, version, skills):
        shutil.rmtree(self.pstack_repo, ignore_errors=True)
        for name in skills:
            path = self.pstack_repo / 'pstack/skills' / name / 'SKILL.md'
            path.parent.mkdir(parents=True)
            path.write_text(f'---\nname: {name}\n---\n{version}\n')

    def install(self):
        result = subprocess.run(
            [sys.executable, str(self.repo / 'scripts/install.py'),
             '--home', str(self.home)],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.stderr = result.stderr
        backup = Path(result.stdout.split('Private backups: ')[1].strip())
        manifest = backup / 'manifest.json'
        return json.loads(manifest.read_text()) if manifest.exists() else []

    def assert_skill_link(self, directory, name='fixture-skill'):
        installed = self.home / directory / name
        self.assertTrue(installed.is_symlink())
        self.assertFalse(os.path.isabs(os.readlink(installed)))
        self.assertEqual(installed.resolve(), self.repo / 'skills' / name)
        self.assertTrue((installed / 'SKILL.md').is_file())

    def test_install_preserves_other_skills_and_settings_and_is_repeatable(self):
        for directory in SKILL_PATHS:
            other = self.home / directory / 'other-skill/SKILL.md'
            other.parent.mkdir(parents=True)
            other.write_text('Unrelated skill')
        settings = self.home / '.gemini/settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'theme': 'custom', 'context': {'fileName': 'CUSTOM.md'}}))
        auth = self.home / '.codex/auth.json'
        auth.parent.mkdir()
        auth.write_text('existing credentials')
        helper = self.repo / 'skills/fixture-skill/scripts/helper.txt'
        helper.parent.mkdir()
        helper.write_text('Bundled resource')
        for name in ('not-a-skill', '.hidden'):
            (self.repo / 'skills' / name).mkdir()
        (self.repo / 'skills/.hidden/SKILL.md').write_text('Hidden example')
        second = self.repo / 'skills/second-skill'
        second.mkdir()
        (second / 'SKILL.md').write_text('---\nname: second-skill\ndescription: Test fixture\n---\n')

        self.install()

        for directory in SKILL_PATHS:
            self.assert_skill_link(directory)
            self.assert_skill_link(directory, 'second-skill')
            self.assertEqual((self.home / directory / 'other-skill/SKILL.md').read_text(), 'Unrelated skill')
            self.assertEqual((self.home / directory / 'fixture-skill/scripts/helper.txt').read_text(), 'Bundled resource')
            self.assertFalse((self.home / directory / 'not-a-skill').exists())
            self.assertFalse((self.home / directory / '.hidden').exists())
        expected = {'theme': 'custom', 'context': {'fileName': ['CUSTOM.md', 'AGENTS.md']}}
        self.assertEqual(json.loads(settings.read_text()), expected)
        self.assertEqual(auth.read_text(), 'existing credentials')
        self.assertEqual(self.install(), [])

    def test_claude_profiles_get_policy_skills_and_hook(self):
        (self.home / '.claude-work').mkdir()
        (self.home / '.claude-work/.claude.json').write_text('{}')
        (self.home / '.claude-notes').mkdir()

        self.install()
        self.assertEqual(self.install(), [])

        self.assertEqual((self.home / '.claude-work/CLAUDE.md').resolve(), self.repo / 'global.md')
        self.assert_skill_link('.claude-work/skills')
        hook = json.loads((self.home / '.claude-work/settings.json').read_text())['hooks']['SessionStart']
        self.assertEqual(hook[0]['hooks'][0]['command'], str(self.repo / 'scripts/session_start.sh'))
        self.assertEqual(list((self.home / '.claude-notes').iterdir()), [])

    def test_warns_until_the_weekly_pstack_update_has_run(self):
        self.install()
        self.assertIn('weekly pstack update has not run', self.stderr)
        marker = self.home / '.local/state/agent-policies/pstack-review-last-run'
        marker.write_text('2026-12-14T09:30:00Z\n')
        self.install()
        self.assertNotIn('weekly pstack update', self.stderr)

    def test_claude_attribution_follows_the_policy_and_other_settings_stay(self):
        settings = self.home / '.claude/settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'theme': 'auto', 'attribution': {'commit': 'Co-Authored-By: Someone'}}))

        self.install()
        self.assertEqual(self.install(), [])

        config = json.loads(settings.read_text())
        self.assertEqual(config['attribution'], {'commit': '', 'pr': 'Opened by <model_name> for Ido'})
        self.assertEqual(config['theme'], 'auto')

    def test_cloud_session_start_refresh_hook_keeps_other_hooks(self):
        settings = self.home / '.claude/settings.json'
        settings.parent.mkdir()
        own = {'hooks': [{'type': 'command', 'command': 'echo mine'}]}
        settings.write_text(json.dumps({'model': 'opus', 'hooks': {'SessionStart': [own]}}))

        self.install()
        self.assertEqual(self.install(), [])

        config = json.loads(settings.read_text())
        self.assertEqual(config['model'], 'opus')
        starts = config['hooks']['SessionStart']
        self.assertEqual(len(starts), 2)
        self.assertEqual(starts[0], own)
        command = starts[1]['hooks'][0]['command']
        self.assertEqual(command, str(self.repo / 'scripts/session_start.sh'))
        self.assertEqual(config['permissions']['allow'], [f'Bash(git -C {self.repo} push origin main)'])

    @unittest.skipUnless(sys.platform == 'darwin', 'the queue is for the Mac')
    def test_heavy_command_and_its_hook_are_installed_once_beside_other_hooks(self):
        settings = self.home / '.claude/settings.json'
        settings.parent.mkdir()
        own = {'matcher': 'Edit', 'hooks': [{'type': 'command', 'command': 'echo mine'}]}
        settings.write_text(json.dumps({'hooks': {'PreToolUse': [own]}}))

        self.install()
        self.assertEqual(self.install(), [])

        self.assertEqual((self.home / '.local/bin/heavy').resolve(), self.repo / 'scripts/heavy.py')
        hooks = json.loads(settings.read_text())['hooks']['PreToolUse']
        self.assertEqual(hooks[0], own)
        self.assertEqual([hook['hooks'][0]['command'] for hook in hooks[1:]], [f'{self.repo}/scripts/heavy.py hook'])

    def test_upstream_skill_refreshes_and_survives_failed_download(self):
        self.install()
        paths = [self.home / directory / 'i-have-adhd' for directory in SKILL_PATHS]
        original = paths[0].resolve()

        self.write_upstream('updated')
        self.install()
        for path in paths:
            self.assertNotEqual(path.resolve(), original)
            self.assertIn('updated', (path / 'SKILL.md').read_text())

        self.archive.unlink()
        self.install()
        for path in paths:
            self.assertIn('updated', (path / 'SKILL.md').read_text())

    def test_upstream_skill_falls_back_to_git_when_tarball_is_refused(self):
        self.archive.unlink()
        self.write_git_upstream('from-git')

        self.install()

        for directory in SKILL_PATHS:
            self.assertIn('from-git', (self.home / directory / 'i-have-adhd/SKILL.md').read_text())

    def test_missing_upstream_skill_warns_without_failing_install(self):
        self.archive.unlink()

        self.install()

        self.assertIn('i-have-adhd is NOT installed', self.stderr)
        for directory in SKILL_PATHS:
            self.assertFalse((self.home / directory / 'i-have-adhd').exists())
            self.assert_skill_link(directory)

    def test_pstack_skills_install_for_other_agents_through_current(self):
        own = self.repo / 'skills/principle-laziness-protocol/SKILL.md'
        own.parent.mkdir()
        own.write_text('---\nname: principle-laziness-protocol\n---\nmine\n')

        self.install()

        installed = self.home / '.agents/skills/poteto-mode'
        self.assertTrue(installed.is_symlink())
        self.assertIn('.local/share/pstack/current/skills/poteto-mode', os.readlink(installed))
        self.assertIn('initial', (installed / 'SKILL.md').read_text())
        self.assertFalse((self.home / '.claude/skills/poteto-mode').exists())
        self.assert_skill_link('.agents/skills', 'principle-laziness-protocol')

    def test_pstack_refreshes_only_when_upstream_moves_and_prunes_removed_skills(self):
        self.install()
        current = (self.home / '.local/share/pstack/current').resolve()

        self.write_pstack('unchanged-sha', ('poteto-mode',))
        self.install()
        self.assertEqual((self.home / '.local/share/pstack/current').resolve(), current)

        self.env['PSTACK_SHA'] = 'b' * 40
        self.install()
        skills = self.home / '.agents/skills'
        self.assertIn('unchanged-sha', (skills / 'poteto-mode/SKILL.md').read_text())
        self.assertFalse(os.path.lexists(skills / 'principle-laziness-protocol'))

    def test_daily_pstack_sync_links_new_skills_and_drops_removed_ones(self):
        own = self.repo / 'skills/principle-laziness-protocol/SKILL.md'
        own.parent.mkdir()
        own.write_text('---\nname: principle-laziness-protocol\n---\nmine\n')
        self.install()
        skills = self.home / '.agents/skills'
        self.env['HOME'] = str(self.home)

        self.write_pstack('newer', ('poteto-mode', 'principle-laziness-protocol', 'no-prose'))
        self.env['PSTACK_SHA'] = 'b' * 40
        self.sync_pstack()
        self.assertIn('.local/share/pstack/current/skills/no-prose', os.readlink(skills / 'no-prose'))
        self.assertIn('newer', (skills / 'no-prose/SKILL.md').read_text())
        self.assert_skill_link('.agents/skills', 'principle-laziness-protocol')

        self.write_pstack('newest', ('poteto-mode',))
        self.env['PSTACK_SHA'] = 'c' * 40
        self.sync_pstack()
        self.assertFalse(os.path.lexists(skills / 'no-prose'))
        self.assert_skill_link('.agents/skills', 'principle-laziness-protocol')

    def sync_pstack(self):
        subprocess.run([sys.executable, str(self.repo / 'scripts/sync_pstack.py')],
                       check=True, capture_output=True, text=True, env=self.env)

    def test_removed_personal_skill_loses_its_links(self):
        self.install()
        shutil.rmtree(self.repo / 'skills/fixture-skill')

        self.install()

        for directory in SKILL_PATHS:
            self.assertFalse(os.path.lexists(self.home / directory / 'fixture-skill'))

    def test_missing_pstack_warns_without_failing_install(self):
        shutil.rmtree(self.pstack_repo)

        self.install()

        self.assertIn('pstack is NOT installed', self.stderr)
        self.assertFalse((self.home / '.agents/skills/poteto-mode').exists())
        self.assert_skill_link('.agents/skills')

    def test_same_named_directories_have_separate_recoverable_backups(self):
        originals = {}
        for directory in SKILL_PATHS:
            skill = self.home / directory / 'fixture-skill'
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_text(directory)
            originals[str(skill)] = directory

        manifest = self.install()

        archives = set()
        for record in manifest:
            if record['path'] in originals:
                archived = Path(record['moved_to'])
                archives.add(archived)
                self.assertEqual((archived / 'SKILL.md').read_text(), originals[record['path']])
                self.assertEqual((Path(record['backup']) / 'SKILL.md').read_text(), originals[record['path']])
        self.assertEqual(len(archives), 2)
        for directory in SKILL_PATHS:
            self.assert_skill_link(directory)

    def test_conflicting_file_and_broken_symlink_are_recorded(self):
        existing_file = self.home / '.agents/skills/fixture-skill'
        existing_file.parent.mkdir(parents=True)
        existing_file.write_text('Previous file')
        existing_link = self.home / '.claude/skills/fixture-skill'
        existing_link.parent.mkdir(parents=True)
        existing_link.symlink_to('missing-skill')

        records = {record['path']: record for record in self.install()}

        self.assertEqual(Path(records[str(existing_file)]['backup']).read_text(), 'Previous file')
        self.assertEqual(records[str(existing_link)]['symlink'], 'missing-skill')
        self.assertTrue(records[str(existing_link)]['existed'])
        for directory in SKILL_PATHS:
            self.assert_skill_link(directory)

    def test_install_removes_the_old_claude_rules_link(self):
        rules = self.home / '.claude/rules'
        rules.parent.mkdir(parents=True)
        rules.symlink_to(self.repo / 'claude-rules')

        self.install()

        self.assertFalse(rules.is_symlink())

    def test_policy_installation_still_works_without_skills(self):
        shutil.rmtree(self.repo / 'skills')

        self.install()

        for location, target in (
            ('.codex/AGENTS.md', 'agents/codex.md'),
            ('.gemini/GEMINI.md', 'agents/gemini.md'),
            ('.claude/CLAUDE.md', 'global.md'),
            ('.cursor/rules/global.mdc', 'agents/cursor.mdc'),
        ):
            self.assertEqual((self.home / location).resolve(), self.repo / target)


if __name__ == '__main__':
    unittest.main()
