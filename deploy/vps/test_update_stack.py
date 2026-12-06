"""Protect release invariants: preserve credentials/DB and restore config on failed health."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('update_stack', Path(__file__).with_name('update-stack.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.config = root / 'compose.env'
        self.images = root / 'images.env'
        self.backups = root / 'backups'
        self.old = 'BACKEND_IMAGE=teza-backend:' + 'a' * 40 + '\nWEB_IMAGE=teza-web:' + 'b' * 40 + '\nDB_IMAGE=postgres@sha256:old\nEDITOR_PASSWORD=synthetic-secret\nPOSTGRES_PASSWORD=synthetic-db-secret\n'
        self.config.write_text(self.old)
        self.images.write_text('BACKEND_IMAGE=teza-backend:' + 'c' * 40 + '\nWEB_IMAGE=teza-web:' + 'd' * 40 + '\nDB_IMAGE=must-not-replace-database\n')
        for key, value in {'CONFIG': self.config, 'IMAGES': self.images, 'BACKUPS': self.backups}.items():
            patcher = patch.object(module, key, value); patcher.start(); self.addCleanup(patcher.stop)

    def perform(self, fail=False):
        calls = []
        def fake_run(*args):
            calls.append((args, self.config.read_text()))
            if fail and 'up' in args and sum('up' in command for command, _ in calls) == 1:
                raise subprocess.CalledProcessError(1, 'synthetic health failure')
        with patch.object(module, 'run', side_effect=fake_run), patch.object(module, 'check_proxy'), patch.object(module.subprocess, 'run'):
            if fail:
                with self.assertRaises(subprocess.CalledProcessError): module.update()
            else:
                module.update()
        return calls

    def test_changes_only_application_images_after_backup(self):
        calls = self.perform()
        content = self.config.read_text()
        self.assertIn('EDITOR_PASSWORD=synthetic-secret', content)
        self.assertIn('POSTGRES_PASSWORD=synthetic-db-secret', content)
        self.assertIn('DB_IMAGE=postgres@sha256:old', content)
        self.assertIn('BACKEND_IMAGE=teza-backend:' + 'c' * 40, content)
        backup_index = next(i for i, (args, _) in enumerate(calls) if args == ('/usr/local/lib/teza/backup.sh',))
        up_index = next(i for i, (args, _) in enumerate(calls) if 'up' in args)
        self.assertLess(backup_index, up_index)
        saved = next(self.backups.glob('*/compose.env'))
        self.assertEqual(saved.read_text(), self.old)
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)

    def test_failed_health_restores_previous_images_without_restoring_database(self):
        calls = self.perform(fail=True)
        self.assertEqual(self.config.read_text(), self.old)
        up_calls = [(args, content) for args, content in calls if 'up' in args]
        self.assertEqual(len(up_calls), 2)
        self.assertIn('BACKEND_IMAGE=teza-backend:' + 'c' * 40, up_calls[0][1])
        self.assertEqual(up_calls[1][1], self.old)
        self.assertFalse(any('pg_restore' in args for args, _ in calls))

    def test_invalid_tag_is_rejected_before_backup_or_config_change(self):
        self.images.write_text('BACKEND_IMAGE=untrusted:latest\nWEB_IMAGE=teza-web:' + 'd' * 40 + '\n')
        with patch.object(module, 'run') as run:
            with self.assertRaises(ValueError): module.update()
        run.assert_not_called()
        self.assertEqual(self.config.read_text(), self.old)
