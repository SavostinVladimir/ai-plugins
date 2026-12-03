import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from manager.cli import main, ROOT
from manager import state


class RulesInstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.home = self.base/'codex-home'
        self.catalog = self.base/'catalog'
        for folder in ('frameworks', 'rules'):
            shutil.copytree(ROOT/folder, self.catalog/folder)
        self.source = self.catalog/'rules/coding.md'
        self.instructions = self.home/'AGENTS.md'
        self.registry = self.home/'.agent-frameworks/state/default/installed.json'

    def call(self, *args, expected=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([*args, '--codex-home', str(self.home), '--json'], root=self.catalog)
        result = json.loads(output.getvalue())
        self.assertEqual(code, expected, result)
        return result

    def snapshot(self):
        return {str(path.relative_to(self.home)): path.read_bytes()
                for path in self.home.rglob('*') if path.is_file()}

    def test_list_plan_and_dry_run_do_not_create_artifacts(self):
        self.assertIn('coding', [row['id'] for row in self.call('list')['frameworks']])

        for args in (('plan', 'coding'), ('install', 'coding', '--dry-run')):
            with self.subTest(args=args):
                result = self.call(*args)
                self.assertEqual(result['operations'][0]['models'], {})
                self.assertEqual({row['path'] for row in result['changes']},
                                 {str(self.instructions), str(self.registry)})
                self.assertFalse(self.home.exists())

        self.call('install', 'coding', '--model', 'unused-model', '--effort', 'high')
        record = json.loads(self.registry.read_text())['packages']['coding']
        self.assertEqual(record['files'], {})
        self.assertEqual(record['settings'], {})
        self.assertEqual(record['overrides'], {})
        self.assertFalse((self.home/'agents').exists())
        self.assertFalse((self.home/'skills').exists())
        self.call('uninstall', 'coding')
        self.assertFalse(self.instructions.exists())

    def test_lifecycle_preserves_user_content_config_and_review_package(self):
        self.home.mkdir()
        self.instructions = self.home/'AGENTS.override.md'
        original_rules = b'User instructions mention $coding as plain text.\n'
        self.instructions.write_bytes(original_rules)
        config = self.home/'config.toml'
        config.write_bytes(b'# native settings\r\nmodel="existing"\r\n')
        original_config = config.read_bytes()
        self.call('install', 'code-review')
        before_coding = self.instructions.read_bytes()
        review_files = {path: path.read_bytes() for folder in ('agents', 'skills')
                        for path in (self.home/folder).rglob('*') if path.is_file()}

        self.call('install', 'coding')
        self.assertEqual(self.call('install', 'coding')['changes'], [])
        row = self.call('check', 'coding')['packages'][0]
        self.assertEqual(row['issues'], [])
        self.assertEqual(row['models'], {})
        self.assertFalse(row['update_available'])
        self.assertIn(self.source.read_text().strip(), self.instructions.read_text())
        self.assertFalse((self.home/'AGENTS.md').exists())
        self.assertEqual(config.read_bytes(), original_config)
        for path, content in review_files.items():
            self.assertEqual(path.read_bytes(), content)

        self.instructions.write_bytes(self.instructions.read_bytes()+b'Additional user rules.\n')
        self.call('update', 'coding')
        self.call('uninstall', 'coding')
        self.assertEqual(self.instructions.read_bytes(), before_coding+b'Additional user rules.\n')
        self.assertEqual(config.read_bytes(), original_config)
        self.assertEqual(self.call('check', 'code-review')['packages'][0]['issues'], [])
        for path, content in review_files.items():
            self.assertEqual(path.read_bytes(), content)

        self.call('uninstall', 'code-review')
        self.assertEqual(self.instructions.read_bytes(), original_rules+b'Additional user rules.\n')

    def test_source_changes_update_only_installed_packages_without_version_bump(self):
        self.call('install', 'code-review')
        self.call('update', '--installed')
        self.assertEqual([row['package'] for row in self.call('status')['packages']], ['code-review'])
        self.assertNotIn('agent-frameworks:coding:begin', self.instructions.read_text())

        self.call('install', 'coding')
        self.source.write_text('First rule.\nSecond rule.\n')
        self.assertTrue(self.call('status', 'coding')['packages'][0]['update_available'])
        self.call('update', '--installed')
        self.assertIn('First rule.\nSecond rule.', self.instructions.read_text())
        self.assertFalse(self.call('check', 'coding')['packages'][0]['update_available'])

        self.source.write_text('First rule.\n')
        row = self.call('check', 'coding')['packages'][0]
        self.assertEqual(row['version'], '1.0.0')
        self.assertEqual(row['issues'], [])
        self.assertTrue(row['update_available'])
        self.call('update', 'coding')
        self.assertNotIn('Second rule.', self.instructions.read_text())
        self.assertFalse(self.call('status', 'coding')['packages'][0]['update_available'])
        self.assertEqual(self.call('update', '--installed')['changes'], [])

    def test_manual_block_changes_cannot_be_adopted(self):
        self.call('install', 'coding')
        self.instructions.write_text(self.instructions.read_text().replace(
            self.source.read_text().strip(), 'Manual replacement.'))
        original = self.snapshot()
        self.assertIn('drift: instructions', self.call('check', 'coding', expected=2)['packages'][0]['issues'])
        for command in ('install', 'update', 'uninstall'):
            with self.subTest(command=command):
                result = self.call(command, 'coding', '--adopt', expected=2)
                self.assertTrue(result['conflicts'])
                self.assertEqual(self.snapshot(), original)

    def test_missing_empty_and_escaped_rule_sources_are_rejected(self):
        self.source.unlink()
        result = self.call('plan', 'coding', expected=2)
        self.assertIn('Invalid package source', result['error'])
        self.assertFalse(self.home.exists())

        self.source.write_text(' \n\t')
        result = self.call('plan', 'coding', expected=2)
        self.assertIn('Rules are empty', result['error'])
        self.assertFalse(self.home.exists())

        external = self.base/'external.md'
        external.write_text('External rules.\n')
        self.source.unlink()
        self.source.symlink_to(external)
        result = self.call('plan', 'coding', expected=2)
        self.assertIn('Invalid package source', result['error'])
        self.assertEqual(external.read_text(), 'External rules.\n')
        self.assertFalse(self.home.exists())

    def test_unknown_kind_is_rejected_and_workflow_still_requires_skill(self):
        manifest = self.catalog/'frameworks/coding/manifest.toml'
        manifest.write_text(manifest.read_text().replace('kind = "rules"', 'kind = "unknown"'))
        for command in (('list',), ('plan', 'coding')):
            with self.subTest(command=command):
                result = self.call(*command, expected=2)
                self.assertIn('Unknown package kind', result['error'])
                self.assertFalse(self.home.exists())

        manifest.write_text(manifest.read_text().replace('kind = "unknown"', 'kind = "workflow"'))
        result = self.call('plan', 'coding', expected=2)
        self.assertIn('Package requires skills/coding/SKILL.md', result['error'])
        self.assertFalse(self.home.exists())

    def test_ordinary_workflow_keeps_legacy_invocation_conflict(self):
        self.home.mkdir()
        self.instructions.write_text('Use $code-review when asked.\n')
        result = self.call('install', 'code-review', '--adopt', expected=2)
        self.assertIn('Existing unmarked code-review instruction', result['conflicts'][0])
        self.assertEqual(self.instructions.read_text(), 'Use $code-review when asked.\n')
        self.assertFalse((self.home/'agents').exists())
        self.assertFalse(self.registry.exists())

    def test_registry_write_failure_restores_instructions_and_registry(self):
        self.home.mkdir()
        self.instructions.write_text('Existing rules.\n')
        self.call('install', 'code-review')
        original = self.snapshot()
        actual_write = state.atomic_write
        failed = False

        def fail_once(path, data):
            nonlocal failed
            if Path(path) == self.registry and not failed:
                failed = True
                raise PermissionError('simulated registry write failure')
            return actual_write(path, data)

        with patch.object(state, 'atomic_write', side_effect=fail_once):
            result = self.call('install', 'coding', expected=2)
        self.assertTrue(failed)
        self.assertIn('previous contents restored', result['error'])
        current = self.snapshot()
        for path, content in original.items():
            self.assertEqual(current[path], content)
        added = set(current)-set(original)
        self.assertEqual(len(added), 1)
        journal = self.home/added.pop()
        self.assertEqual(journal.parent, self.registry.parent/'backups')
        self.assertEqual(json.loads(journal.read_text()), {
            str(self.instructions): state.encode(original['AGENTS.md']),
            str(self.registry): state.encode(original[str(self.registry.relative_to(self.home))]),
        })
        self.assertFalse((self.home/'skills/coding').exists())
        self.assertEqual([row['package'] for row in self.call('check')['packages']], ['code-review'])
