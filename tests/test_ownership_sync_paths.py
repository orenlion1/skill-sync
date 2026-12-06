"""Containment regressions for the carried ownership updater, using real Git releases."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/skill-ownership/scripts'
with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    spec = importlib.util.spec_from_file_location('ownership_sync_paths', SCRIPTS / 'sync.py')
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)


class OwnershipSyncPathTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / 'source'
        self.target = self.base / 'target'
        self.outside = self.base / 'outside'
        for directory in (self.source, self.target, self.outside):
            directory.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.write_source('SKILL.md', 'fixture version one\n')
        self.release('1.0.0')

    def git(self, *args):
        return subprocess.check_output(
            ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false',
             '-C', str(self.source), *args], stderr=subprocess.PIPE)

    def write_source(self, name, content):
        path = self.source / sync.CARRIED / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def release(self, version):
        self.git('add', '.')
        self.git('commit', '-qm', 'Fixture release ' + version)
        self.git('tag', version)

    def apply(self):
        return sync.apply(self.target, source=str(self.source),
                          repository_url='https://github.com/example/fixture')

    def test_changed_release_is_rejected(self):
        with sync.Upstream(str(self.source)) as upstream:
            self.write_source('SKILL.md', 'second revision')
            self.release('2.0.0')
            self.git('tag', '-f', '1.0.0')
            with self.assertRaisesRegex(ValueError, 'changed during fetch'):
                upstream.files('1.0.0')

    def test_option_like_upstream_is_rejected_before_git_runs(self):
        marker = self.outside / 'ran'
        with patch.object(sync.subprocess, 'run', wraps=sync.subprocess.run) as run:
            with self.assertRaisesRegex(ValueError, 'option'):
                sync.releases(f'--upload-pack=touch {marker}')
        run.assert_not_called()
        self.assertFalse(marker.exists())

    def test_upstream_is_passed_after_option_terminator(self):
        with patch.object(sync.subprocess, 'run', wraps=sync.subprocess.run) as run:
            with sync.Upstream(str(self.source)) as upstream:
                upstream.fetch('1.0.0')
        remote_calls = [call.args[0] for call in run.call_args_list
                        if str(self.source) in call.args[0]]
        self.assertTrue(remote_calls)
        for command in remote_calls:
            self.assertEqual(command[command.index(str(self.source)) - 1], '--')

    def test_command_transport_is_refused(self):
        marker = self.outside / 'ran'
        with self.assertRaisesRegex(ValueError, 'ls-remote failed'):
            sync.releases(f'ext::sh -c touch% {marker}')
        self.assertFalse(marker.exists())

    def test_pin_failure_restores_previous_tree(self):
        self.apply()
        pin = self.target / sync.versioning.PIN_RELATIVE
        original = pin.read_bytes()
        self.write_source('SKILL.md', 'second revision')
        self.release('2.0.0')
        replace = sync.os.replace

        def fail_pin(source, target):
            if target == pin.resolve():
                raise OSError('pin write failed')
            replace(source, target)

        with patch.object(sync.os, 'replace', side_effect=fail_pin):
            with self.assertRaises(OSError):
                self.apply()
        self.assertEqual(pin.read_bytes(), original)
        self.assertEqual((self.target / sync.CARRIED / 'SKILL.md').read_text(), 'fixture version one\n')

    def test_skills_ancestor_symlink_refuses_adoption_without_external_writes(self):
        (self.target / 'skills').symlink_to(self.outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertFalse((self.target / 'policy').exists())

    def test_policy_ancestor_symlink_refuses_before_carried_files_are_written(self):
        (self.target / 'policy').symlink_to(self.outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertFalse((self.target / 'skills').exists())

    def test_new_upstream_directory_cannot_follow_local_symlink(self):
        self.apply()
        carried = self.target / sync.CARRIED
        (carried / 'references').symlink_to(self.outside, target_is_directory=True)
        original = (carried / 'SKILL.md').read_bytes()
        pin_path = self.target / sync.versioning.PIN_RELATIVE
        pin = pin_path.read_bytes()
        self.write_source('SKILL.md', 'fixture version two\n')
        self.write_source('references/new.md', 'new reference\n')
        self.release('1.1.0')
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertEqual((carried / 'SKILL.md').read_bytes(), original)
        self.assertEqual(pin_path.read_bytes(), pin)

    def test_dangling_symlink_is_rejected_before_other_files_change(self):
        self.apply()
        carried = self.target / sync.CARRIED
        missing = self.outside / 'missing'
        (carried / 'references').symlink_to(missing, target_is_directory=True)
        self.write_source('SKILL.md', 'fixture version two\n')
        self.write_source('references/new.md', 'new reference\n')
        self.release('1.1.0')
        with self.assertRaises(ValueError):
            self.apply()
        self.assertFalse(missing.exists())
        self.assertEqual((carried / 'SKILL.md').read_text(), 'fixture version one\n')

    def test_regular_adoption_and_update_still_preserve_host_files(self):
        (self.target / 'host.txt').write_text('preserve\n')
        self.apply()
        self.write_source('references/new.md', 'new reference\n')
        self.release('1.1.0')
        self.apply()
        self.assertEqual((self.target / sync.CARRIED / 'references/new.md').read_text(),
                         'new reference\n')
        pin = json.loads((self.target / sync.versioning.PIN_RELATIVE).read_text())
        self.assertEqual(pin['version'], '1.1.0')
        self.assertEqual((self.target / 'host.txt').read_text(), 'preserve\n')


if __name__ == '__main__':
    unittest.main()
