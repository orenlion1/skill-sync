"""Fleet previews bind both release identity and receiving state before writes."""
import argparse
import contextlib
import copy
import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import test_skill_sync as fixtures
from test_skill_sync import CLI, git

sys.path.insert(0, str(CLI.parent))
sync = importlib.import_module('skill_sync')
fleet = importlib.import_module('fleet')
offline = importlib.import_module('verify')


class FleetTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.SyncTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        fixture.adopt('--apply')
        git(fixture.target, 'remote', 'add', 'origin', 'https://github.com/example/target.git')
        git(fixture.target, 'add', '.')
        git(fixture.target, 'commit', '-m', 'Carry fixture')
        self.inventory = fixture.base / 'fleet.json'
        self.document = {'schema': 'skill-sync-fleet/v1',
                         'upstream': 'https://example.invalid/fixture',
                         'repositories': [{'repository': 'example/target', 'path': 'target',
                                           'checks': [[sys.executable, '-c', 'pass']]}]}
        self.inventory.write_text(json.dumps(self.document))

    def args(self, action, **overrides):
        return argparse.Namespace(action=action, inventory=str(self.inventory),
                                  workspace=str(self.fixture.base), plan=None, apply=False,
                                  run_checks=False, clone_missing=False, **overrides)

    @contextlib.contextmanager
    def transport(self):
        original = sync.operate
        def operate(args):
            args = copy.copy(args)
            args.upstream = str(self.fixture.source)
            args.upstream_url = 'https://example.invalid/fixture'
            args.to = args.to or git(self.fixture.source, 'tag', '--sort=-version:refname').splitlines()[0]
            args.expect_commit = args.expect_commit or git(self.fixture.source, 'rev-parse', args.to + '^{commit}')
            return original(args)
        with patch.object(sync, 'operate', side_effect=operate):
            yield

    def test_offline_verify_reports_drift_without_a_network_read(self):
        result, code = sync.verify_local(self.fixture.target)
        self.assertEqual(code, 0)
        self.assertEqual(result['catalogs'][0]['status'], 'verified')
        (self.fixture.target / 'skills/profile-manager/SKILL.md').write_text('changed')
        result, code = sync.verify_local(self.fixture.target)
        self.assertEqual(code, 4)
        self.assertIn('skills/profile-manager/SKILL.md', result['catalogs'][0]['drift'])

    def test_plan_then_apply_uses_the_reviewed_release_even_if_a_new_one_appears(self):
        fixture = self.fixture
        fixture.write('skills/profile-manager/new.txt', 'reviewed')
        fixture.release('1.1.0')
        with self.transport():
            result, code = fleet.run(self.args('plan'), sync)
            self.assertEqual(code, 0)
            self.assertFalse((fixture.target / 'skills/profile-manager/new.txt').exists())
            plan = fixture.base / 'plan.json'
            plan.write_text(json.dumps(result))
            fixture.write('skills/profile-manager/new.txt', 'unreviewed')
            fixture.release('1.2.0')
            args = self.args('apply'); args.plan = str(plan); args.apply = True; args.run_checks = True
            applied, code = fleet.run(args, sync)
        self.assertEqual(code, 0, applied)
        self.assertEqual((fixture.target / 'skills/profile-manager/new.txt').read_text(), 'reviewed')
        self.assertEqual(json.loads(fixture.lock().read_text())['version'], '1.1.0')
        self.assertEqual(applied['repositories'][0]['checks'][0]['returncode'], 0)

    def test_changed_receiver_blocks_apply_before_any_write(self):
        with self.transport():
            result, _ = fleet.run(self.args('plan'), sync)
            plan = self.fixture.base / 'plan.json'; plan.write_text(json.dumps(result))
            original = self.fixture.lock().read_bytes()
            (self.fixture.target / 'unrelated.txt').write_text('preserve')
            args = self.args('apply'); args.plan = str(plan); args.apply = True
            applied, code = fleet.run(args, sync)
        self.assertEqual(code, 1)
        self.assertEqual(self.fixture.lock().read_bytes(), original)
        self.assertIn('changed', applied['repositories'][0]['error'])

    def test_wrong_remote_and_duplicate_paths_fail_closed(self):
        self.document['repositories'].append(dict(self.document['repositories'][0]))
        self.inventory.write_text(json.dumps(self.document))
        with self.assertRaises(ValueError):
            fleet.run(self.args('plan'), sync)

    def test_standalone_verifier_rejects_missing_provenance_and_symlinked_ancestors(self):
        root = self.fixture.target
        self.assertEqual(offline.verify(root), 1)
        original = self.fixture.lock().read_bytes()
        for field in ('upstream', 'version', 'commit', 'roots'):
            lock = json.loads(original); del lock[field]
            self.fixture.lock().write_text(json.dumps(lock))
            with self.assertRaises(ValueError):
                offline.verify(root)
        self.fixture.lock().write_bytes(original)
        for directory in ('skills', 'policy'):
            external = self.fixture.base / ('external-' + directory)
            (root / directory).rename(external)
            (root / directory).symlink_to(external, target_is_directory=True)
            with self.assertRaises(ValueError):
                offline.verify(root)
            (root / directory).unlink(); external.rename(root / directory)

    def test_missing_adapted_file_is_drift_in_both_verifiers(self):
        root = self.fixture.target
        lock = json.loads(self.fixture.lock().read_bytes())
        path = 'skills/profile-manager/SKILL.md'
        lock['local_adaptations'] = [{'path': path, 'reason': 'Host behavior'}]
        self.fixture.lock().write_text(json.dumps(lock))
        (root / path).unlink()
        with self.assertRaises(offline.DriftError):
            offline.verify(root)
        result, code = sync.verify_local(root)
        self.assertEqual(code, 4)
        self.assertIn(path, result['catalogs'][0]['drift'])

    def test_one_unavailable_repository_does_not_hide_other_results(self):
        self.document['repositories'].append({'repository': 'example/missing', 'path': 'missing', 'checks': []})
        self.inventory.write_text(json.dumps(self.document))
        with self.transport():
            result, code = fleet.run(self.args('check'), sync)
        self.assertEqual(code, 1)
        self.assertEqual(len(result['repositories']), 2)
        self.assertEqual(result['repositories'][0]['status'], 'current')
        self.assertEqual(result['repositories'][1]['status'], 'error')


if __name__ == '__main__':
    unittest.main()
