"""Exercise the trusted workflow's secret and candidate boundaries."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import disclosure_inventory as inventory

SECRET = 'DISCLOSURE_PRIVATE_FINGERPRINTS'


class DisclosureInventoryTests(unittest.TestCase):
    def test_workflow_keeps_candidate_code_out_of_the_secret_job(self):
        public = (ROOT / '.github/workflows/security.yml').read_text()
        protected = (ROOT / '.github/workflows/private-disclosure.yml').read_text()
        self.assertNotIn('secrets.' + SECRET, public)
        self.assertIn("github.ref == 'refs/heads/main'", protected)
        self.assertIn('environment: disclosure', protected)
        self.assertIn('ref: ${{ github.sha }}', protected)
        self.assertIn('secrets.' + SECRET, protected)

    def test_candidate_requires_the_expected_event_and_repository(self):
        row = {'path': '.github/workflows/security.yml', 'event': 'pull_request',
               'head_sha': 'a' * 40, 'repository': {'full_name': inventory.REPOSITORY}}
        with tempfile.TemporaryDirectory() as directory:
            payload = Path(directory) / 'event.json'
            with patch.dict(os.environ, GITHUB_EVENT_PATH=str(payload), GITHUB_EVENT_NAME='workflow_run'):
                payload.write_text(json.dumps({'workflow_run': row}))
                self.assertEqual(inventory.candidate(), 'a' * 40)
                row['repository']['full_name'] = 'example/other'
                payload.write_text(json.dumps({'workflow_run': row}))
                with self.assertRaises(ValueError):
                    inventory.candidate()

    def test_hosted_scan_requires_private_fingerprints_and_redacts_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / 'disclosure-inventory'
            work.mkdir()
            hosted = work / 'hosted'
            hosted.mkdir()
            (hosted / 'fixture').write_text('SYNTHETIC' + '-Institution occurred')
            repo = work / 'history.git'
            subprocess.run(['git', 'init', '--quiet', '--bare', str(repo)], check=True)
            subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Fixture',
                            '-c', 'user.email=test@example.com', 'commit', '--allow-empty',
                            '-qm', 'Public fixture'], env=dict(os.environ, GIT_INDEX_FILE=str(work/'index'),
                            GIT_WORK_TREE=str(work)), check=True)
            command = [sys.executable, str(ROOT / 'scripts/disclosure_inventory.py'), 'scan']
            environment = dict(os.environ, RUNNER_TEMP=directory)
            environment.pop(SECRET, None)
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            fingerprint = 'syntheticinstitution'
            environment[SECRET] = json.dumps([{'length': len(fingerprint),
                                               'sha256': hashlib.sha256(fingerprint.encode()).hexdigest()}])
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('match in 1 hosted inputs', result.stdout)
            self.assertNotIn('SYNTHETIC', result.stdout + result.stderr)
