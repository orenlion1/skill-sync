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
    def test_archive_exceptions_require_exact_attempt_and_not_found(self):
        approved = min(inventory.REMOVED_LOG_ATTEMPTS)[0]
        for run_id, attempts, status, passes in (
            (approved, 1, '404', True), (approved, 2, '404', False),
            (approved + 1, 1, '404', False), (approved, 1, '403', False),
        ):
            def rows(path, key=None):
                if key == 'workflow_runs':
                    return [dict(id=run_id, run_attempt=attempts, status='completed')]
                return [{}] if key == 'jobs' else []

            failure = subprocess.CalledProcessError(1, 'gh', output=json.dumps({'status': status}).encode())
            with (self.subTest(run=run_id, attempts=attempts, status=status),
                  tempfile.TemporaryDirectory() as directory,
                  patch.dict(os.environ, GITHUB_RUN_ID='0'),
                  patch.object(inventory, 'run', return_value=b'{"has_discussions": false}'),
                  patch.object(inventory, 'list_rows', side_effect=rows),
                  patch.object(inventory, 'api', side_effect=failure)):
                hosted = Path(directory) / 'hosted'
                if passes:
                    inventory.collect_hosted(hosted)
                else:
                    with self.assertRaises(subprocess.CalledProcessError):
                        inventory.collect_hosted(hosted)

    def test_workflow_keeps_candidate_code_out_of_the_secret_job(self):
        public = (ROOT / '.github/workflows/security.yml').read_text()
        protected = (ROOT / '.github/workflows/private-disclosure.yml').read_text()
        _, jobs = protected.split('  candidate:', 1)
        public_job, private_job = jobs.split('  institutional:', 1)
        self.assertNotIn('secrets.' + SECRET, public)
        self.assertNotIn('environment:', public_job)
        self.assertNotIn('secrets.', public_job)
        self.assertIn("toJSON(github.event.repository.private) != 'true'", public_job)
        self.assertIn("toJSON(github.event.repository.private) == 'true'", private_job)
        for job in (public_job, private_job):
            self.assertIn("github.ref == 'refs/heads/main'", job)
            self.assertIn('ref: ${{ github.sha }}', job)
            self.assertIn('disclosure_inventory.py report', job)
        self.assertIn('environment: disclosure', private_job)
        self.assertIn('secrets.' + SECRET, private_job)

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

    def test_preflight_requires_live_visibility_to_match_the_selected_policy(self):
        for selected in (True, False):
            for live in (True, False, None, 'true', 1):
                response = {'full_name': inventory.REPOSITORY, 'private': live}
                with (self.subTest(selected=selected, live=live),
                      patch.object(inventory, 'run', return_value=json.dumps(response).encode())):
                    if live is selected:
                        inventory.require_repository_visibility(selected)
                    else:
                        with self.assertRaises(ValueError):
                            inventory.require_repository_visibility(selected)

    def test_candidate_scan_uses_only_public_policy_without_explicit_private_visibility(self):
        fingerprint = 'syntheticinstitution'
        with tempfile.TemporaryDirectory() as directory:
            work = initialize_inventory(directory, message=fingerprint)
            payload = work / 'event.json'
            environment = dict(os.environ, RUNNER_TEMP=directory, GITHUB_EVENT_PATH=str(payload),
                               GITHUB_EVENT_NAME='workflow_run')
            environment[SECRET] = private_fingerprints(fingerprint)
            command = [sys.executable, str(ROOT / 'scripts/disclosure_inventory.py'), 'scan-public']
            for metadata in ({}, {'private': False}):
                with self.subTest(metadata=metadata):
                    payload.write_text(json.dumps({'repository': metadata, 'workflow_run': {'head_branch': 'test'}}))
                    result = subprocess.run(command, env=environment, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('institution-fingerprint', result.stdout + result.stderr)

    def test_public_candidate_scan_enforces_the_public_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            work = initialize_inventory(directory)
            payload = work / 'event.json'
            payload.write_text(json.dumps({'repository': {'private': False},
                                           'workflow_run': {'head_branch': 'FIXTURE' + '-123'}}))
            environment = dict(os.environ, RUNNER_TEMP=directory, GITHUB_EVENT_PATH=str(payload),
                               GITHUB_EVENT_NAME='workflow_run')
            command = [sys.executable, str(ROOT / 'scripts/disclosure_inventory.py'), 'scan-public']
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('Candidate ref metadata blocked', result.stdout)

    def test_hosted_scan_requires_private_fingerprints_and_redacts_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            work = initialize_inventory(directory)
            hosted = work / 'hosted'
            hosted.mkdir()
            (hosted / 'fixture').write_text('SYNTHETIC' + '-Institution occurred')
            payload = work / 'event.json'
            payload.write_text(json.dumps({'repository': {'private': True}}))
            command = [sys.executable, str(ROOT / 'scripts/disclosure_inventory.py'), 'scan-private']
            environment = dict(os.environ, RUNNER_TEMP=directory, GITHUB_EVENT_PATH=str(payload),
                               GITHUB_EVENT_NAME='workflow_dispatch')
            environment.pop(SECRET, None)
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            environment[SECRET] = private_fingerprints('syntheticinstitution')
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('Private disclosure scan blocked publication', result.stdout)
            self.assertNotIn('SYNTHETIC', result.stdout + result.stderr)
            self.assertNotIn('institution-fingerprint', result.stdout + result.stderr)


    def test_private_candidate_scan_judges_only_commits_pushed_here_and_redacts(self):
        fingerprint = 'syntheticinstitution'
        with tempfile.TemporaryDirectory() as directory:
            work = initialize_inventory(directory, message=fingerprint)
            payload = work / 'event.json'
            command = [sys.executable, str(ROOT / 'scripts/disclosure_inventory.py'), 'scan-candidate-private']
            environment = dict(os.environ, RUNNER_TEMP=directory, GITHUB_EVENT_PATH=str(payload),
                               GITHUB_EVENT_NAME='workflow_run')
            environment.pop(SECRET, None)

            def run(event='push', head=inventory.REPOSITORY, secret=True):
                row = {'path': '.github/workflows/security.yml', 'event': event, 'head_sha': 'a' * 40,
                       'head_branch': 'test', 'repository': {'full_name': inventory.REPOSITORY},
                       'head_repository': {'full_name': head}}
                payload.write_text(json.dumps({'repository': {'private': False}, 'workflow_run': row}))
                env = dict(environment, **({SECRET: private_fingerprints(fingerprint)} if secret else {}))
                return subprocess.run(command, env=env, capture_output=True, text=True)

            result = run()
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('Private disclosure scan blocked publication', result.stdout)
            self.assertNotIn(fingerprint, (result.stdout + result.stderr).lower())
            self.assertNotIn('institution-fingerprint', result.stdout + result.stderr)
            self.assertEqual(run(secret=False).returncode, 2)
            self.assertEqual(run(event='pull_request').returncode, 2)
            self.assertEqual(run(head='example/fork').returncode, 2)

    def test_private_candidate_job_reads_the_secret_only_for_pushes_here(self):
        protected = (ROOT / '.github/workflows/private-disclosure.yml').read_text()
        job = protected.split('  private-candidate:', 1)[1]
        self.assertIn("github.event.workflow_run.event == 'push'", job)
        self.assertIn('github.event.workflow_run.head_repository.full_name == github.repository', job)
        self.assertIn("github.ref == 'refs/heads/main'", job)
        self.assertIn('ref: ${{ github.sha }}', job)
        self.assertIn('environment: disclosure', job)
        self.assertIn('secrets.' + SECRET, job)
        self.assertIn('disclosure_inventory.py report-private', job)

def initialize_inventory(directory, message='Public fixture'):
    work = Path(directory) / 'disclosure-inventory'
    work.mkdir()
    repo = work / 'history.git'
    subprocess.run(['git', 'init', '--quiet', '--bare', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Fixture',
                    '-c', 'user.email=test@example.com', 'commit', '--allow-empty', '-qm', message],
                   env=dict(os.environ, GIT_INDEX_FILE=str(work / 'index'), GIT_WORK_TREE=str(work)),
                   check=True)
    return work


def private_fingerprints(fingerprint):
    return json.dumps([{'length': len(fingerprint),
                        'sha256': hashlib.sha256(fingerprint.encode()).hexdigest()}])
