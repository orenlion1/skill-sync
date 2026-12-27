"""Public CLI tests using real Git releases and isolated receiving repositories."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'skills/skill-sync/scripts/skill_sync.py'


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE).decode().strip()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / 'source'
        self.target = self.base / 'target'
        for directory in (self.source, self.target):
            directory.mkdir()
            git(directory, 'init', '-b', 'main')
            git(directory, 'config', 'user.email', 'fixture@example.invalid')
            git(directory, 'config', 'user.name', 'Fixture')
        self.write('LICENSE', 'MIT fixture\n')
        for name in ('profile-manager', 'support'):
            self.write('skills/' + name + '/SKILL.md', '---\nname: ' + name + '\ndescription: "Fixture."\n---\n# ' + name + '\n')
            self.write('skills/' + name + '/LICENSE', 'MIT fixture notice\n')
        self.catalog = {'schema': 'skill-sync-catalog/v1', 'id': 'fixture',
                        'roots': ['profile-manager'], 'packages': {
                            'profile-manager': {'dependencies': ['support'], 'host_files': []},
                            'support': {'dependencies': [], 'host_files': []}}}
        self.write_catalog()
        self.release('1.0.0')

    def write(self, path, content):
        p = self.source / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def write_catalog(self):
        self.write('skill-sync-catalog.json', json.dumps(self.catalog))

    def release(self, version):
        self.write('VERSION', version + '\n')
        git(self.source, 'add', '.')
        git(self.source, 'commit', '-m', 'Fixture release ' + version)
        git(self.source, 'tag', '-a', version, '-m', version)

    def run_cli(self, command, *args, code=0, bind=True, publisher='https://example.invalid/fixture', env=None):
        options = ['--upstream-url', publisher, *args]
        if bind:
            if '--to' in options:
                version = options[options.index('--to') + 1]
            else:
                version = git(self.source, 'tag', '--sort=-version:refname').splitlines()[0]
                options.extend(['--to', version])
            if '--expect-commit' not in options:
                options.extend(['--expect-commit', git(self.source, 'rev-parse', version + '^{commit}')])
        result = subprocess.run([sys.executable, str(CLI), command, '--repository', str(self.target),
                                 '--upstream', str(self.source), *options], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return json.loads(result.stdout) if code in (0, 3, 4) else result.stderr

    def adopt(self, *args, code=0):
        return self.run_cli('adopt', '--skill', 'profile-manager', *args, code=code)

    def lock(self):
        return self.target / 'policy/skill-sync/fixture.json'

    def test_preview_adopt_dependencies_and_repeat(self):
        preview = self.adopt()
        self.assertEqual(preview['packages'], ['profile-manager', 'support'])
        self.assertEqual(preview['commit'], git(self.source, 'rev-parse', '1.0.0^{commit}'))
        self.assertFalse((self.target / 'skills').exists())
        self.adopt('--apply')
        self.assertTrue((self.target / 'skills/support/SKILL.md').is_file())
        self.assertEqual((self.target / 'skills/support/LICENSE').read_text(), 'MIT fixture notice\n')
        before = self.lock().read_bytes()
        self.adopt('--apply')
        self.assertEqual(before, self.lock().read_bytes())
        self.run_cli('check')

    def github_environment(self, responses):
        directory = self.base / 'bin'
        directory.mkdir(exist_ok=True)
        cli = directory / 'gh'
        cli.write_text('#!' + sys.executable + '\n'
                       'import json, sys\n'
                       'from pathlib import Path\n'
                       'responses = json.loads(Path(__file__).with_name("api.json").read_text())\n'
                       'if sys.argv[-1] not in responses:\n'
                       '    sys.exit(1)\n'
                       'print(json.dumps(responses[sys.argv[-1]]))\n')
        cli.chmod(0o755)
        (directory / 'api.json').write_text(json.dumps(responses))
        return dict(os.environ, PATH=str(directory) + os.pathsep + os.environ['PATH'])

    def github_responses(self, repository, version):
        endpoint = 'repos/' + repository
        commit = git(self.source, 'rev-parse', version + '^{commit}')
        tag = git(self.source, 'rev-parse', 'refs/tags/' + version)
        return {endpoint: {'full_name': repository}, endpoint + '/releases?per_page=100': [[
                    {'tag_name': version, 'draft': False, 'prerelease': False, 'published_at': '2026-01-01T00:00:00Z'}]],
                endpoint + '/git/ref/tags/' + version: {
                    'ref': 'refs/tags/' + version, 'object': {'type': 'tag', 'sha': tag}},
                endpoint + '/git/tags/' + tag: {'sha': tag, 'object': {'type': 'commit', 'sha': commit}}}

    def test_github_uses_highest_published_stable_release_and_binds_apply(self):
        self.release('1.1.0')
        repository = 'example/fixture'
        publisher = 'https://github.com/' + repository
        responses = self.github_responses(repository, '1.0.0')
        responses['repos/' + repository + '/releases?per_page=100'].append([
            {'tag_name': '1.1.0', 'draft': True, 'prerelease': False, 'published_at': None},
            {'tag_name': '1.2.0', 'draft': False, 'prerelease': True, 'published_at': '2026-02-01T00:00:00Z'},
        ])
        env = self.github_environment(responses)
        preview = self.run_cli('adopt', '--skill', 'profile-manager', bind=False, publisher=publisher, env=env)
        self.assertEqual(preview['target'], '1.0.0')
        self.assertIn('no published stable release', self.run_cli(
            'adopt', '--skill', 'profile-manager', '--to', '1.1.0', code=1, bind=False, publisher=publisher, env=env))
        self.assertIn('apply requires', self.run_cli(
            'adopt', '--skill', 'profile-manager', '--apply', code=1, bind=False, publisher=publisher, env=env))
        self.run_cli('adopt', '--skill', 'profile-manager', '--apply', '--to', preview['target'],
                     '--expect-commit', preview['commit'], bind=False, publisher=publisher, env=env)
        self.assertEqual(json.loads(self.lock().read_bytes())['commit'], preview['commit'])

    def test_github_rejects_mirror_commit_and_different_lock_publisher(self):
        self.adopt('--apply')
        lock_before = self.lock().read_bytes()
        self.write('skills/profile-manager/new.txt', 'new')
        self.release('1.1.0')
        repository = 'example/fixture'
        publisher = 'https://github.com/' + repository
        responses = self.github_responses(repository, '1.1.0')
        tag = git(self.source, 'rev-parse', 'refs/tags/1.1.0')
        tag_data = responses['repos/' + repository + '/git/tags/' + tag]['object']
        tag_data['sha'] = git(self.source, 'rev-parse', '1.0.0^{commit}')
        rejected = self.run_cli('update', '--to', '1.1.0', '--expect-commit', tag_data['sha'], '--apply', code=1,
                                bind=False, publisher=publisher, env=self.github_environment(responses))
        self.assertIn('Git transport differs', rejected)
        tag_data['sha'] = git(self.source, 'rev-parse', '1.1.0^{commit}')
        rejected = self.run_cli('update', '--to', '1.1.0', '--expect-commit', tag_data['sha'], '--apply', code=1,
                                bind=False, publisher=publisher, env=self.github_environment(responses))
        self.assertIn('cannot change pinned upstream', rejected)
        self.assertEqual(self.lock().read_bytes(), lock_before)
        self.assertFalse((self.target / 'skills/profile-manager/new.txt').exists())

    def test_own_github_release_requires_success_on_exact_tag_and_commit(self):
        repository = 'orenlion1/skill-sync'
        publisher = 'https://github.com/' + repository
        commit = git(self.source, 'rev-parse', '1.0.0^{commit}')
        responses = self.github_responses(repository, '1.0.0')
        endpoint = ('repos/' + repository + '/actions/workflows/release.yml/runs?per_page=100'
                    '&event=push&status=success&branch=1.0.0&head_sha=' + commit)
        run = {'event': 'push', 'head_branch': '1.0.0', 'head_sha': commit, 'conclusion': 'failure',
               'head_repository': {'full_name': repository}}
        responses[endpoint] = {'workflow_runs': [run]}
        options = ['--skill', 'profile-manager', '--to', '1.0.0', '--expect-commit', commit, '--apply']
        rejected = self.run_cli('adopt', *options, code=1, bind=False, publisher=publisher,
                                env=self.github_environment(responses))
        self.assertIn('no successful exact-tag run', rejected)
        self.assertFalse(self.lock().exists())
        run['conclusion'] = 'success'
        self.run_cli('adopt', *options, bind=False, publisher=publisher, env=self.github_environment(responses))

    def test_skill_ownership_release_requires_both_tag_runs(self):
        self.assert_official_publisher_runs('orenlion1/skill-ownership')

    def test_workflow_skills_release_requires_both_tag_runs(self):
        self.assert_official_publisher_runs('orenlion1/workflow-skills')

    def assert_official_publisher_runs(self, repository):
        publisher = 'https://github.com/' + repository
        commit = git(self.source, 'rev-parse', '1.0.0^{commit}')
        responses = self.github_responses(repository, '1.0.0')
        runs = {}
        for workflow in ('release.yml', 'security.yml'):
            endpoint = ('repos/' + repository + '/actions/workflows/' + workflow + '/runs?per_page=100'
                        '&event=push&status=success&branch=1.0.0&head_sha=' + commit)
            runs[workflow] = {'event': 'push', 'head_branch': '1.0.0', 'head_sha': commit,
                              'conclusion': 'success', 'head_repository': {'full_name': repository}}
            responses[endpoint] = {'workflow_runs': [runs[workflow]]}
        runs['security.yml']['conclusion'] = 'failure'
        options = ['--skill', 'profile-manager', '--to', '1.0.0', '--expect-commit', commit, '--apply']
        rejected = self.run_cli('adopt', *options, code=1, bind=False, publisher=publisher,
                                env=self.github_environment(responses))
        self.assertIn('no successful exact-tag run: security.yml', rejected)
        self.assertFalse(self.lock().exists())
        runs['security.yml']['conclusion'] = 'success'
        self.run_cli('adopt', *options, bind=False, publisher=publisher, env=self.github_environment(responses))

    def test_check_without_upstream_reads_every_lock_and_reports_the_worst(self):
        sys.path.insert(0, str(CLI.parent))
        try:
            import skill_sync
        finally:
            sys.path.remove(str(CLI.parent))
        self.adopt('--apply')
        second = json.loads(self.lock().read_text())
        second['catalog'] = 'second'
        (self.target / 'policy/skill-sync/second.json').write_text(json.dumps(second))
        statuses = {'fixture': ({'catalog': 'fixture', 'status': 'current'}, 0),
                    'second': ({'catalog': 'second', 'status': 'update-available'}, 3)}
        seen = []
        def operate(args):
            # Locks are read in sorted order: fixture.json, then second.json.
            seen.append((args.upstream, args.upstream_url))
            return statuses[('fixture', 'second')[len(seen) - 1]]
        args = skill_sync.argparse.Namespace(repository=str(self.target), upstream=None, upstream_url=None,
                                             to=None, expect_commit=None, skill=None, apply=False,
                                             command='check')
        with unittest.mock.patch.object(skill_sync, 'operate', side_effect=operate):
            result, code = skill_sync.check_all(args)
        self.assertEqual(code, 3)
        self.assertEqual([r['status'] for r in result['catalogs']], ['current', 'update-available'])
        self.assertEqual(seen, [('https://example.invalid/fixture', None)] * 2)
        statuses['fixture'] = ({'catalog': 'fixture', 'status': 'drift'}, 4)
        seen.clear()
        with unittest.mock.patch.object(skill_sync, 'operate', side_effect=operate):
            self.assertEqual(skill_sync.check_all(args)[1], 4)
        (self.target / 'policy/skill-sync/second.json').write_text('{}')
        seen.clear()
        with unittest.mock.patch.object(skill_sync, 'operate', side_effect=operate):
            result, code = skill_sync.check_all(args)
        self.assertEqual(code, 1)
        self.assertEqual(result['catalogs'][1]['status'], 'error')
        rejected = subprocess.run([sys.executable, str(CLI), 'check', '--repository', str(self.target),
                                   '--to', '1.0.0'], capture_output=True, text=True)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("each lock's own publisher", rejected.stderr)

    def test_offline_selection_requires_explicit_version_and_reviewed_commit(self):
        rejected = self.run_cli('adopt', '--skill', 'profile-manager', code=1, bind=False)
        self.assertIn('require explicit --to and trusted --expect-commit', rejected)
        preview = self.adopt()
        self.release('1.1.0')
        rejected = self.run_cli('adopt', '--skill', 'profile-manager', '--to', '1.1.0', '--expect-commit',
                                preview['commit'], '--apply', code=1, bind=False)
        self.assertIn('Git transport differs', rejected)
        self.assertFalse(self.lock().exists())

    def test_update_preserves_private_and_host_files_and_handles_deletion(self):
        self.write('skills/profile-manager/old.txt', 'old')
        self.release('1.0.1')
        self.adopt('--apply')
        for name in ('.env', 'profile-manager.json', 'docs/tasks/TASK-existing.md', 'AGENTS.md'):
            p = self.target / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('keep exact bytes\n')
        (self.source / 'skills/profile-manager/old.txt').unlink()
        self.write('skills/profile-manager/new.txt', 'new')
        self.release('1.1.0')
        self.run_cli('check', code=3)
        self.run_cli('update')
        self.assertTrue((self.target / 'skills/profile-manager/old.txt').exists())
        self.run_cli('update', '--apply')
        self.assertFalse((self.target / 'skills/profile-manager/old.txt').exists())
        for name in ('.env', 'profile-manager.json', 'docs/tasks/TASK-existing.md', 'AGENTS.md'):
            self.assertEqual((self.target / name).read_text(), 'keep exact bytes\n')
        self.run_cli('check')

    def test_on_demand_refresh_stays_local_and_uses_the_reviewed_release(self):
        self.adopt('--apply')
        git(self.target, 'add', '.')
        git(self.target, 'commit', '-m', 'Baseline')
        baseline = git(self.target, 'rev-parse', 'HEAD')
        self.write('skills/support/guide.md', 'Reviewed')
        self.release('1.1.0')
        check = self.run_cli('check', code=3)
        binding = ('--to', check['target'], '--expect-commit', check['commit'])
        preview = self.run_cli('update', *binding, bind=False)
        self.assertEqual(preview, check)
        self.assertEqual(git(self.target, 'status', '--porcelain'), '')

        # A newer release between preview and apply must not change the selection.
        self.write('skills/support/guide.md', 'Later')
        self.release('1.2.0')
        self.run_cli('update', *binding, '--apply', bind=False)
        self.assertEqual((self.target / 'skills/support/guide.md').read_text(), 'Reviewed')
        self.assertEqual(json.loads(self.lock().read_text())['commit'], check['commit'])
        self.assertEqual(git(self.target, 'rev-parse', 'HEAD'), baseline)
        self.assertEqual(git(self.target, 'diff', '--cached', '--name-only'), '')
        subprocess.run([sys.executable, str(CLI), 'verify', '--repository', str(self.target)],
                       check=True, capture_output=True)
        self.assertEqual(self.run_cli('check', code=3)['target'], '1.2.0')

    def rename_package(self, renames=None):
        (self.source / 'skills/profile-manager').rename(self.source / 'skills/config-manager')
        self.write('skills/config-manager/SKILL.md', '---\nname: config-manager\ndescription: "Fixture."\n---\n')
        self.catalog['packages']['config-manager'] = self.catalog['packages'].pop('profile-manager')
        self.catalog['roots'] = ['config-manager']
        self.write_catalog()
        if renames is not None:
            self.write('skill-sync-renames.json', json.dumps(
                {'schema': 'skill-sync-renames/v1', 'renames': renames}))

    def test_update_follows_a_declared_rename_and_reports_host_references(self):
        self.write('skills/profile-manager/references/guide.md', 'Guide')
        self.release('1.0.1')
        self.adopt('--apply')
        (self.target / 'AGENTS.md').write_text('Route to Profile Manager in skills/profile-manager/SKILL.md\n')
        (self.target / 'README.md').write_text('Unrelated\n')
        (self.target / 'profile-manager.json').write_text('{}\n')
        for link in ('.claude/skills/profile-manager', '.agents/settings'):
            (self.target / link).parent.mkdir(parents=True, exist_ok=True)
            (self.target / link).symlink_to(os.path.relpath(self.target / 'skills/profile-manager', (self.target / link).parent))
        git(self.target, 'add', '.')
        self.rename_package({'profile-manager': 'config-manager'})
        self.release('1.1.0')
        check = self.run_cli('check', code=3)
        self.assertEqual(check['renamed'], {'profile-manager': 'config-manager'})
        self.assertEqual(check['host_references'], ['.agents/settings', '.claude/skills/profile-manager',
                                                    'AGENTS.md', 'profile-manager.json'])
        self.assertTrue((self.target / 'skills/profile-manager').exists())
        self.run_cli('update', '--apply')
        self.assertFalse((self.target / 'skills/profile-manager').exists())
        self.assertTrue((self.target / 'skills/config-manager/references/guide.md').is_file())
        lock = json.loads(self.lock().read_text())
        self.assertEqual((lock['roots'], lock['packages']), (['config-manager'], ['config-manager', 'support']))
        self.assertIn('Profile Manager', (self.target / 'AGENTS.md').read_text())
        self.assertTrue((self.target / 'profile-manager.json').exists())
        subprocess.run([sys.executable, str(CLI), 'verify', '--repository', str(self.target)],
                       check=True, capture_output=True)
        after = self.run_cli('check')
        self.assertEqual((after['status'], after['renamed']), ('current', {}))

    def test_rename_without_a_declaration_or_onto_unmanaged_files_fails_closed(self):
        self.adopt('--apply')
        before = self.lock().read_bytes()
        self.rename_package()
        self.release('1.1.0')
        self.assertIn('not an adoptable root', self.run_cli('update', '--apply', code=1))
        self.write('skill-sync-renames.json', json.dumps(
            {'schema': 'skill-sync-renames/v1', 'renames': {'profile-manager': 'config-manager'}}))
        self.release('1.2.0')
        local = self.target / 'skills/config-manager/SKILL.md'
        local.parent.mkdir()
        local.write_text('mine')
        self.assertIn('unmanaged package collision', self.run_cli('update', '--apply', code=1))
        self.assertEqual((local.read_text(), self.lock().read_bytes()), ('mine', before))
        shutil.rmtree(local.parent)
        lock = json.loads(before)
        lock['local_adaptations'] = [{'path': 'skills/profile-manager/SKILL.md', 'reason': 'Local policy'}]
        self.lock().write_text(json.dumps(lock))
        self.assertIn('adapted path removed', self.run_cli('update', '--apply', code=1))
        self.assertTrue((self.target / 'skills/profile-manager/SKILL.md').is_file())

    def test_adopting_a_retired_name_selects_its_replacement(self):
        self.rename_package({'profile-manager': 'config-manager'})
        self.release('1.1.0')
        result = self.adopt('--apply')
        self.assertEqual(result['roots'], ['config-manager'])
        self.assertEqual(result['renamed'], {'profile-manager': 'config-manager'})

    def test_source_rejects_invalid_renames(self):
        for renames, message in (({'support': 'profile-manager'}, 'still published'),
                                 ({'old-name': 'absent'}, 'not a published package')):
            self.write('skill-sync-renames.json', json.dumps(
                {'schema': 'skill-sync-renames/v1', 'renames': renames}))
            result = subprocess.run([sys.executable, str(CLI), 'validate', '--source', str(self.source)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(message, result.stderr)

    def test_unrelated_release_does_not_change_lock(self):
        self.adopt('--apply')
        before = self.lock().read_bytes()
        self.write('unrelated.md', 'unrelated')
        self.release('1.0.1')
        result = self.run_cli('check')
        self.assertEqual(result['status'], 'current')
        self.run_cli('update', '--apply')
        self.assertEqual(self.lock().read_bytes(), before)

    def test_drift_refuses_all_writes_and_declared_adaptation_is_preserved(self):
        self.adopt('--apply')
        path = self.target / 'skills/support/SKILL.md'
        path.write_text(path.read_text() + 'Local policy\n')
        before = self.lock().read_bytes()
        self.write('skills/profile-manager/new.txt', 'new')
        self.release('1.1.0')
        self.run_cli('check', code=4)
        self.run_cli('update', '--apply', code=1)
        self.assertEqual(self.lock().read_bytes(), before)
        self.assertFalse((self.target / 'skills/profile-manager/new.txt').exists())
        lock = json.loads(before)
        lock['local_adaptations'] = [{'path': 'skills/support/SKILL.md', 'reason': 'Local policy'}]
        self.lock().write_text(json.dumps(lock))
        self.run_cli('update', '--apply')
        self.assertTrue(path.read_text().endswith('Local policy\n'))

    def test_collision_symlink_and_malformed_lock_fail_before_writes(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (self.target / 'skills').symlink_to(outside, target_is_directory=True)
        self.adopt('--apply', code=1)
        self.assertEqual(list(outside.iterdir()), [])
        (self.target / 'skills').unlink()
        p = self.target / 'skills/support'
        p.mkdir(parents=True)
        (p / 'local').write_text('mine')
        self.adopt('--apply', code=1)
        self.assertFalse(self.lock().exists())
        shutil.rmtree(self.target / 'skills')
        self.adopt('--apply')
        self.lock().write_text('{"schema": "bad"}')
        self.run_cli('update', '--apply', code=1)

    def test_retag_downgrade_and_missing_dependency_fail(self):
        self.adopt('--apply')
        self.write('skills/profile-manager/next', 'changed')
        self.release('1.1.0')
        self.run_cli('update', '--apply')
        self.run_cli('update', '--to', '1.0.0', '--apply', code=1)
        git(self.source, 'tag', '-f', '1.1.0', '1.0.0^{}')
        self.run_cli('check', code=1)

    def test_source_rejects_undeclared_links_and_missing_dependencies(self):
        self.catalog['packages']['profile-manager']['dependencies'] = ['absent']
        self.write_catalog()
        self.release('1.1.0')
        self.adopt('--apply', code=1)
        self.assertFalse(self.lock().exists())

    def test_required_dependency_file_and_source_case_collisions_fail(self):
        self.write('skills/profile-manager/SKILL.md',
                   '---\nname: profile-manager\ndescription: "Fixture."\n---\n'
                   '[Required validator](../support/scripts/missing.py)\n')
        self.release('1.1.0')
        self.adopt('--apply', code=1)
        self.assertFalse(self.lock().exists())
        self.write('skills/support/scripts/missing.py', '# supplied validator\n')
        self.write('skills/support/Case.txt', 'one')
        # Test a true source-tree case collision using a Git index entry, including on macOS.
        git(self.source, 'add', '.')
        blob = subprocess.check_output(['git', '-C', str(self.source), 'hash-object', '-w', '--stdin'], input=b'two').decode().strip()
        git(self.source, 'update-index', '--add', '--cacheinfo', '100644,' + blob + ',skills/support/case.txt')
        self.write('VERSION', '1.2.0\n')
        git(self.source, 'add', 'VERSION')
        git(self.source, 'commit', '-m', 'Case collision fixture')
        git(self.source, 'tag', '1.2.0')
        self.adopt('--apply', code=1)
        self.assertFalse(self.lock().exists())

    def test_destination_case_collision_fails_without_writes(self):
        (self.target / 'Skills').mkdir()
        self.adopt('--apply', code=1)
        self.assertEqual(list((self.target / 'Skills').iterdir()), [])
        self.assertFalse(self.lock().exists())

    def test_readback_failure_rolls_back_files_and_lock(self):
        import importlib.util
        from unittest.mock import patch
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        spec = importlib.util.spec_from_file_location('sync_transaction_test', CLI)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        path = 'skills/sample/file.txt'
        target = self.target / path
        target.parent.mkdir(parents=True)
        target.write_bytes(b'old')
        lock = self.target / 'policy/skill-sync/fixture.json'
        lock.parent.mkdir(parents=True)
        lock.write_bytes(b'old lock')
        original = module.safe_path
        calls = 0
        def fail_readback(root, selected):
            nonlocal calls
            calls += 1
            if calls == 4:
                raise OSError('simulated read-back failure')
            return original(root, selected)
        with patch.object(module, 'safe_path', side_effect=fail_readback):
            with self.assertRaises(OSError):
                module.apply_files(self.target, lock, {path: (b'old', 0o644)},
                                   {path: (b'new', 0o644)}, b'new lock')
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(lock.read_bytes(), b'old lock')

    def test_exports_are_reproducible_and_include_license(self):
        self.write('skills/support/.gitignore', 'ignored.txt\n')
        git(self.source, 'add', '.')
        git(self.source, 'commit', '-m', 'Track export fixture ignore rules')
        commit = git(self.source, 'rev-parse', 'HEAD')
        license_path = 'skills/support/LICENSE'
        committed_license = (self.source / license_path).read_bytes()
        self.write(license_path, 'Staged edit\n')
        git(self.source, 'add', license_path)
        self.write(license_path, 'Working copy edit\n')
        self.write('skills/support/ignored.txt', 'Ignored fixture\n')
        self.write('skills/support/untracked.txt', 'Untracked fixture\n')
        for name in ('export-a', 'export-b'):
            result = subprocess.run([sys.executable, str(CLI), 'export', '--source', str(self.source),
                                     '--output', str(self.base / name)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['commit'], commit)
        first = self.base / 'export-a/fixture-1.0.0.tar.gz'
        second = self.base / 'export-b/fixture-1.0.0.tar.gz'
        self.assertEqual(first.read_bytes(), second.read_bytes())
        import tarfile
        with tarfile.open(first) as archive:
            self.assertIn('LICENSE', archive.getnames())
            self.assertIn('manifest.json', archive.getnames())
            self.assertNotIn('skills/support/ignored.txt', archive.getnames())
            self.assertNotIn('skills/support/untracked.txt', archive.getnames())
            self.assertEqual(archive.extractfile(license_path).read(), committed_license)


if __name__ == '__main__':
    unittest.main()
