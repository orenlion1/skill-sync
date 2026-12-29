#!/usr/bin/env python3
"""Merge Dependabot pull requests that GitHub's branch rules allow, and report the rest."""
import argparse
import json
import os
import subprocess
import sys

BOT = 'app/dependabot'
FIELDS = 'number,state,author,headRefOid,isCrossRepository,mergeStateStatus,statusCheckRollup'
FINISHED = {'SUCCESS', 'SKIPPED', 'NEUTRAL', 'STALE', 'FAILURE', 'ERROR', 'CANCELLED', 'TIMED_OUT',
            'ACTION_REQUIRED', 'STARTUP_FAILURE'}


def gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, timeout=60).stdout


def only_dependabot_commits(repository, number):
    """A commit pushed by anyone else needs a person to look at it."""
    commits = json.loads(gh('api', f'repos/{repository}/pulls/{number}/commits?per_page=100'))
    return bool(commits) and all(
        (commit.get('author') or {}).get('login') == 'dependabot[bot]'
        and commit['commit']['verification']['verified'] for commit in commits)


def attempt(repository, number):
    """Return (settled, message). Unsettled pull requests need a person."""
    pull = json.loads(gh('pr', 'view', str(number), '--repo', repository, '--json', FIELDS))
    if pull['state'] != 'OPEN':
        return True, 'already closed'
    if pull['author']['login'] != BOT or pull['isCrossRepository'] \
            or not only_dependabot_commits(repository, number):
        return False, 'contains commits that Dependabot did not make'
    if pull['mergeStateStatus'] == 'BEHIND':
        return False, 'is behind main; comment "@dependabot rebase" on it'
    results = [check.get('conclusion') or check.get('state') or '' for check in pull['statusCheckRollup']]
    if pull['mergeStateStatus'] not in ('CLEAN', 'UNSTABLE') \
            and any(result not in FINISHED for result in results):
        return True, 'checks are still running'
    # Ask GitHub instead of trusting the displayed state, which can say BLOCKED when the rules pass.
    # Branch rules still apply, and a head that moved since the checks ran is refused.
    gh('api', '--method', 'PUT', f'repos/{repository}/pulls/{number}/merge',
       '-f', 'merge_method=squash', '-f', f'sha={pull["headRefOid"]}')
    return True, 'merged'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', default=os.environ.get('GITHUB_REPOSITORY'))
    parser.add_argument('--fail-on-unmerged', action='store_true',
                        help='Exit 1 when a pull request needs a person, so GitHub emails about the run')
    args = parser.parse_args()
    if not args.repository:
        parser.error('--repository is required')
    pulls = json.loads(gh('pr', 'list', '--repo', args.repository, '--base', 'main', '--state', 'open',
                          '--limit', '100', '--json', 'number,author'))
    unmerged = False
    for number in sorted(pull['number'] for pull in pulls if pull['author']['login'] == BOT):
        try:
            settled, message = attempt(args.repository, number)
        except subprocess.CalledProcessError as error:
            settled, message = False, 'the merge attempt failed: ' + ' '.join(f'{error.stderr} {error.stdout}'.split())[:300]
        print(f'{"" if settled else "::error::"}Pull request #{number}: {message}')
        unmerged |= not settled
    return int(unmerged and args.fail_on_unmerged)


if __name__ == '__main__':
    sys.exit(main())
