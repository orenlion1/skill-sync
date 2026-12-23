"""Git replacement refs, local secret files and scanner versions cannot weaken the scans."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ScanHardeningTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'repo'
        self.git('init', '-q', '-b', 'main', str(self.repo), cwd=self.root)
        self.git('config', 'user.name', 'Example')
        self.git('config', 'user.email', 'dev@example.com')
        self.commit('README.md')

    def git(self, *arguments, cwd=None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        return subprocess.run(['git', *arguments], cwd=cwd or self.repo, check=True, text=True,
                              capture_output=True, env=environment).stdout.strip()

    def commit(self, name):
        (self.repo / name).write_text('Synthetic text\n', encoding='utf-8')
        self.git('add', '-f', name)
        self.git('commit', '-q', '-m', 'Synthetic change')
        return self.git('rev-parse', 'HEAD')

    def scan(self):
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(('GIT_', 'DISCLOSURE_'))}
        return subprocess.run([sys.executable, '-I', str(ROOT / 'scripts/scan-institutional-data.py'),
                               '--repository', str(self.repo)],
                              capture_output=True, text=True, env=environment, timeout=60)

    def test_replacement_refs_cannot_hide_history(self):
        clean = self.git('rev-parse', 'HEAD')
        self.assertEqual(0, self.scan().returncode)
        hidden = self.commit('.secrets')
        self.git('replace', hidden, clean)
        self.git('rm', '-q', '--cached', '.secrets')
        result = self.scan()
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('rule=replacement-ref', result.stdout)
        self.assertIn('rule=private-path', result.stdout)

    def test_local_secret_files_are_blocked_but_examples_pass(self):
        self.commit('.settings.example')
        self.assertEqual(0, self.scan().returncode)
        for name in ('.secrets', '.settings.local', 'private-fingerprints.json'):
            with self.subTest(name=name):
                (self.repo / name).write_text('Synthetic text\n', encoding='utf-8')
                self.git('add', '-f', name)
                self.assertIn('rule=private-path', self.scan().stdout)
                self.git('rm', '-q', '--cached', name)

    def test_secret_scan_rejects_other_gitleaks_versions(self):
        scanner = self.root / 'gitleaks'
        scanner.write_text('#!/bin/sh\necho 8.30.0\n', encoding='utf-8')
        scanner.chmod(0o700)
        result = subprocess.run(['bash', str(ROOT / 'scripts/scan-secrets.sh'), str(self.repo)],
                                capture_output=True, text=True, timeout=60,
                                env={**os.environ, 'GITLEAKS_BIN': str(scanner)})
        self.assertEqual(2, result.returncode)
        self.assertIn('requires Gitleaks 8.30.1', result.stderr)


if __name__ == '__main__':
    unittest.main()
