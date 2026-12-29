"""The GitHub text scan reads untrusted text as data and never reports what matched."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/scan-github-text.py'
NAME = 'Synthetic Tenant'
CANONICAL = 'synthetictenant'

GH = """#!/usr/bin/env python3
import json, os, sys
assert 'DISCLOSURE_PRIVATE_FINGERPRINTS' not in os.environ
print(json.dumps([json.loads(os.environ['PAGES']).get(sys.argv[-1].split('?')[0].split('/', 3)[3], [])]))
"""
GITLEAKS = """#!/bin/sh
test -z "$DISCLOSURE_PRIVATE_FINGERPRINTS" || exit 9
if grep -q SYNTHETIC-SECRET; then exit 3; fi
exit "${GITLEAKS_RESULT:-0}"
"""


class GitHubTextScanTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, source in (('gh', GH), ('gitleaks', GITLEAKS)):
            (self.root / name).write_text(source, encoding='utf-8')
            (self.root / name).chmod(0o700)

    def scan(self, *arguments, pages=None, private=True, **extra):
        environment = {key: value for key, value in os.environ.items()
                       if key not in ('DISCLOSURE_PRIVATE_FINGERPRINTS', 'GITHUB_ACTIONS')}
        environment.update(PATH=f"{self.root}{os.pathsep}{environment['PATH']}",
                           PAGES=json.dumps(pages or {}), **extra)
        if private:
            environment['DISCLOSURE_PRIVATE_FINGERPRINTS'] = json.dumps([
                {'length': len(CANONICAL), 'sha256': hashlib.sha256(CANONICAL.encode()).hexdigest()}])
        return subprocess.run([sys.executable, '-I', str(SCRIPT), *arguments],
                              capture_output=True, text=True, env=environment, timeout=30)

    def event(self, payload, **options):
        path = self.root / 'event.json'
        path.write_text(json.dumps(payload), encoding='utf-8')
        return self.scan('--event', str(path), **options)

    @staticmethod
    def text(body, association='OWNER', **extra):
        return {'title': 'Change', 'body': body, 'author_association': association,
                'html_url': 'https://github.com/example/repo/issues/7', **extra}

    def test_trusted_event_text_is_blocked_without_revealing_it(self):
        for kind in ('pull_request', 'issue', 'comment'):
            with self.subTest(kind=kind):
                result = self.event({kind: self.text(f'About {NAME}.')})
                self.assertEqual(1, result.returncode, result.stderr)
                self.assertNotIn(NAME, result.stdout + result.stderr)
                self.assertNotIn('issues/7', result.stdout + result.stderr)
                self.assertEqual(0, self.event({kind: self.text('Ordinary text.')}).returncode)

    def test_titles_and_secrets_are_scanned(self):
        self.assertEqual(1, self.event({'issue': self.text('', title=NAME)}).returncode)
        self.assertEqual(1, self.event({'issue': self.text('SYNTHETIC-SECRET')}).returncode)

    def test_only_the_exact_claude_code_footer_links_are_exempt(self):
        code = 'https:' + '//claude.com/claude-code'
        session = 'https:' + '//claude.ai/code/session_0123abc'
        footer = f'Generated with [Claude Code]({code})\n\n{session}'
        self.assertEqual(0, self.event({'issue': self.text(footer)}).returncode)
        for other in (code + '/other', code + '?q=1', code.replace('claude-code', 'other')):
            with self.subTest(url=other):
                self.assertEqual(1, self.event({'issue': self.text(other)}).returncode)

    def test_outsider_text_gives_the_same_answer_whether_or_not_it_matches(self):
        results = [self.event({'issue': self.text(body, association='NONE')})
                   for body in (NAME, 'Ordinary text.')]
        self.assertEqual([0, 0], [result.returncode for result in results])
        self.assertEqual(results[0].stdout, results[1].stdout)

    def test_comment_author_decides_not_the_issue_author(self):
        payload = {'issue': self.text('Ordinary text.'), 'comment': self.text(NAME, association='NONE')}
        self.assertEqual(0, self.event(payload).returncode)
        payload = {'issue': self.text('Ordinary', association='NONE'), 'comment': self.text(NAME)}
        self.assertEqual(1, self.event(payload).returncode)

    def test_sweep_covers_every_kind_of_text(self):
        pull = self.text('Ordinary text.', number=7, pull_request={})
        kinds = {'issues': [self.text(NAME, number=8)], 'issues/comments': [self.text(NAME)],
                 'pulls/comments': [self.text(NAME)], 'pulls/7/reviews': [self.text(NAME)],
                 'releases': [{'name': 'Release', 'body': NAME}]}
        for path, values in kinds.items():
            with self.subTest(path=path):
                pages = {'issues': [pull], path: values + ([pull] if path == 'issues' else [])}
                result = self.scan('--repository', 'example/repo', pages=pages)
                self.assertEqual(1, result.returncode, result.stderr)
        self.assertEqual(0, self.scan('--repository', 'example/repo', pages={'issues': [pull]}).returncode)

    def test_locations_are_only_available_locally(self):
        pages = {'issues': [self.text(NAME, number=7)]}
        arguments = ('--repository', 'example/repo', '--show-locations')
        self.assertIn('issues/7', self.scan(*arguments, pages=pages).stdout)
        result = self.scan(*arguments, pages=pages, GITHUB_ACTIONS='true')
        self.assertEqual(2, result.returncode)
        self.assertNotIn('issues/7', result.stdout + result.stderr)

    def test_incomplete_scans_fail_closed(self):
        event = {'issue': self.text('Ordinary text.')}
        self.assertEqual(2, self.event(event, private=False).returncode)
        self.assertEqual(2, self.event(event, GITLEAKS_RESULT='1').returncode)
        self.assertEqual(2, self.event({'action': 'opened'}).returncode)

    def test_workflow_never_uses_pull_request_code_or_interpolates_text(self):
        workflow = (ROOT / '.github/workflows/github-text.yml').read_text(encoding='utf-8')
        self.assertEqual(1, workflow.count('actions/checkout@'))
        self.assertIn('ref: refs/heads/main', workflow)
        self.assertIn('persist-credentials: false', workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertNotIn('write', workflow)
        # GitHub refuses this trigger on public repositories, so the scan would silently never run.
        self.assertNotIn('pull_request_target', workflow)
        self.assertIn("github.event.workflow_run.event == 'pull_request'", workflow)
        self.assertNotIn('--show-locations', workflow)
        expressions = set(re.findall(r'\$\{\{\s*(.*?)\s*\}\}', workflow))
        self.assertEqual({'secrets.DISCLOSURE_PRIVATE_FINGERPRINTS', 'github.token'}, expressions)

    def test_sweep_ignores_outsider_text(self):
        # A pull request from anyone starts the sweep, so its verdict must not depend on their text.
        outsider = self.text(NAME, association='NONE', number=9, pull_request={})
        trusted = self.text('Ordinary text.', number=8)
        pages = {'issues': [trusted, outsider], 'issues/comments': [outsider],
                 'pulls/comments': [outsider], 'pulls/9/reviews': [outsider]}
        with_guess = self.scan('--repository', 'example/repo', pages=pages)
        without = self.scan('--repository', 'example/repo', pages={'issues': [trusted]})
        self.assertEqual((0, without.stdout), (with_guess.returncode, with_guess.stdout))


if __name__ == '__main__':
    unittest.main()
