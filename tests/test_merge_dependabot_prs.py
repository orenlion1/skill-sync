"""Check which Dependabot pull requests merge, using a stand-in for the GitHub CLI."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('merge_dependabot', ROOT / 'scripts/merge-dependabot-prs.py')
MERGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MERGE)


class MergeDependabotPullRequests(unittest.TestCase):
    def run_script(self, *arguments, author='app/dependabot', commit_author='dependabot[bot]',
                   committer='web-flow', verified=True, commits=1, merge_error=None, **changes):
        pull = {'number': 7, 'state': 'OPEN', 'author': {'login': author}, 'headRefOid': 'a' * 40,
                'isCrossRepository': False, 'mergeStateStatus': 'CLEAN',
                'statusCheckRollup': [{'conclusion': 'SUCCESS'}], **changes}
        merges, shown = [], io.StringIO()

        def gh(*args):
            if args[:2] == ('pr', 'list'):
                return json.dumps([pull])
            if args[:2] == ('pr', 'view'):
                return json.dumps(pull)
            if args[0] == 'api' and args[1].endswith('/commits?per_page=100'):
                return json.dumps([{'author': {'login': commit_author}, 'committer': {'login': committer},
                                    'commit': {'verification': {'verified': verified}}}] * commits)
            merges.append(args)
            if merge_error:
                raise subprocess.CalledProcessError(1, 'gh', stderr=merge_error)
            return ''

        with (patch.object(MERGE, 'gh', gh), contextlib.redirect_stdout(shown),
              patch('sys.argv', ['merge', '--repository', 'example/repo', *arguments])):
            return MERGE.main(), merges, shown.getvalue()

    def test_a_passing_pull_request_merges_at_the_checked_commit(self):
        for state in ('CLEAN', 'UNSTABLE', 'BLOCKED'):
            with self.subTest(state=state):
                status, merges, _ = self.run_script('--fail-on-unmerged', mergeStateStatus=state)
                self.assertEqual((status, len(merges)), (0, 1))
                self.assertEqual(merges[0], (
                    'api', '--method', 'PUT', 'repos/example/repo/pulls/7/merge',
                    '-f', 'merge_method=squash', '-f', 'sha=' + 'a' * 40))

    def test_only_untouched_dependabot_pull_requests_merge(self):
        self.assertEqual(self.run_script('--fail-on-unmerged', author='someone')[:2], (0, []))
        # The second case is a commit that names Dependabot as author but is signed by someone else.
        for changes in ({'commit_author': 'someone'}, {'committer': 'someone'}, {'verified': False},
                        {'isCrossRepository': True}, {'commits': 0}, {'commits': 100}):
            with self.subTest(changes=changes):
                self.assertEqual(self.run_script('--fail-on-unmerged', **changes)[:2], (1, []))

    def test_running_checks_wait_without_an_alert(self):
        running = {'status': 'IN_PROGRESS', 'conclusion': ''}
        for state in ('BLOCKED', 'UNSTABLE'):
            for checks in ([running], [{'conclusion': 'SUCCESS'}, running], []):
                with self.subTest(state=state, checks=checks):
                    status, merges, _ = self.run_script('--fail-on-unmerged', mergeStateStatus=state,
                                                        statusCheckRollup=checks)
                    self.assertEqual((status, merges), (0, []))

    def test_a_failed_check_stops_the_merge_even_when_the_rules_do_not_require_it(self):
        for failed in ({'conclusion': 'FAILURE'}, {'conclusion': 'CANCELLED'}, {'state': 'ERROR'}):
            with self.subTest(failed=failed):
                status, merges, shown = self.run_script(
                    '--fail-on-unmerged', mergeStateStatus='UNSTABLE',
                    statusCheckRollup=[{'conclusion': 'SUCCESS'}, failed])
                self.assertEqual((status, merges), (1, []))
                self.assertIn('has a failed check', shown)

    def test_a_pull_request_that_cannot_merge_fails_only_the_daily_run(self):
        for changes in ({'mergeStateStatus': 'BEHIND'}, {'merge_error': 'refused'},
                        {'mergeStateStatus': 'BLOCKED', 'merge_error': 'refused',
                         'statusCheckRollup': [{'state': 'FAILURE'}]}):
            with self.subTest(changes=changes):
                status, _, shown = self.run_script('--fail-on-unmerged', **changes)
                self.assertEqual(status, 1)
                self.assertIn('::error::Pull request #7', shown)
                self.assertEqual(self.run_script(**changes)[0], 0)

    def test_the_workflow_runs_only_trusted_code_and_alerts_on_the_schedule(self):
        text = (ROOT / '.github/workflows/merge-dependabot.yml').read_text(encoding='utf-8')
        self.assertIn('ref: ${{ github.sha }}', text)
        self.assertIn('persist-credentials: false', text)
        self.assertIn('schedule:', text)
        self.assertNotIn('pull_request', text)
        self.assertNotIn('head_sha', text)
        self.assertNotIn('secrets.', text)


if __name__ == '__main__':
    unittest.main()
