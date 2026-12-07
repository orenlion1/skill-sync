"""Collect candidate objects and hosted material without executing their contents."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

# The scanner comes from the same protected revision as this entry point.
from importlib import import_module

scanner = import_module('scan-institutional-data')
REPOSITORY = 'orenlion1/skill-sync'
MAX_LOG_BYTES = 32 * 1024 * 1024
STATUS = 'Trusted institutional data'
PRIVATE_STATUS = 'Private institutional data'
# Verified before deletion in protected inventory run 47691174260.
REMOVED_LOG_ATTEMPTS = {(47435887056, 1), (47435905010, 1), (47436873576, 1)}


def run(*args, env=None):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, env=env, timeout=120)


def api(path, *args):
    return run('gh', 'api', 'repos/' + REPOSITORY + '/' + path, *args)


def list_rows(path, key=None):
    pages = json.loads(api(path, '--paginate', '--slurp'))
    return [row for page in pages for row in (page[key] if key else page)]


def event_payload():
    return json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())


def private_event():
    repository = event_payload().get('repository')
    return isinstance(repository, dict) and repository.get('private') is True


def require_repository_visibility(private):
    # Workflow reruns may carry a payload saved before a visibility change.
    current = json.loads(run('gh', 'api', 'repos/' + REPOSITORY))
    if (not isinstance(current, dict) or current.get('full_name') != REPOSITORY
            or current.get('private') is not private):
        raise ValueError('current repository visibility differs from the scan policy')


def candidate():
    if os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch':
        return None
    row = event_payload()['workflow_run']
    sha = row['head_sha']
    if (row['path'].split('@')[0] != '.github/workflows/security.yml'
            or row['repository']['full_name'] != REPOSITORY
            or row['event'] not in {'pull_request', 'merge_group', 'push', 'workflow_dispatch'}
            or not re.fullmatch('[a-f0-9]{40}', sha)):
        raise ValueError('unexpected workflow identity')
    return sha


def pushed_candidate():
    """A commit this repository pushed: the only candidates the private fingerprints may judge.

    A public verdict on attacker-chosen text would reveal which guesses match, so forks and
    pull request runs never reach the secret; their commits need a maintainer import.
    """
    row = event_payload()['workflow_run']
    sha = candidate()
    if (os.environ['GITHUB_EVENT_NAME'] != 'workflow_run' or row.get('event') != 'push'
            or (row.get('head_repository') or {}).get('full_name') != REPOSITORY):
        raise ValueError('private scans only judge commits pushed to this repository')
    return sha


def scan_candidate_private(directory):
    policy = scanner.load_policy(scanner.DEFAULT_POLICY, require_private=True, include_private=True)
    with open(os.devnull, 'w') as sink, redirect_stdout(sink):
        result = scanner.Scanner(directory / 'history.git', policy).scan(staged=False)
        name = event_payload()['workflow_run']['head_branch'] or ''
        result = int(bool(result or scanner.content_rules(name, policy)))
    print(f"Private disclosure scan {'blocked publication' if result else 'passed'}; details omitted.")
    return result


def fetch_git(directory, sha):
    auth = base64.b64encode(('x-access-token:' + os.environ['GH_TOKEN']).encode()).decode()
    env = dict(os.environ, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='http.extraHeader',
               GIT_CONFIG_VALUE_0='Authorization: Basic ' + auth)
    url = 'https://github.com/' + REPOSITORY + '.git'
    if sha is None:
        run('git', 'clone', '--quiet', '--mirror', url, str(directory), env=env)
        # The checkout and inventory must agree on the protected base revision.
        head = run('git', '-C', str(directory), 'rev-parse', 'HEAD').decode().strip()
        if head != os.environ['GITHUB_SHA']:
            raise ValueError('protected main moved')
        refs = run('git', '-C', str(directory), 'for-each-ref', '--format=%(objectname)')
        commits = run('git', '-C', str(directory), 'rev-list', '--all', '--count').decode().strip()
        print(f'Collected {len(refs.splitlines())} advertised refs and {commits} reachable commits.')
    else:
        run('git', 'init', '--quiet', '--bare', str(directory))
        run('git', '-C', str(directory), 'fetch', '--quiet', '--tags', url, sha, env=env)
        head = run('git', '-C', str(directory), 'rev-parse', 'FETCH_HEAD^{commit}').decode().strip()
        if head != sha:
            raise ValueError('candidate changed')
        run('git', '-C', str(directory), 'update-ref', 'HEAD', sha)


def collect_hosted(directory):
    directory.mkdir()

    def save(label, data):
        (directory / label).write_bytes(data)

    def fields(label, row, *names):
        save(label, '\n'.join(str(row.get(key) or '') for key in names).encode())

    repo = json.loads(run('gh', 'api', 'repos/' + REPOSITORY))
    fields('repository', repo, 'name', 'description', 'homepage')
    if repo['has_discussions']:
        raise ValueError('separate discussions review required')
    if list_rows('actions/artifacts?per_page=100', 'artifacts'):
        raise ValueError('separate artifact review required')
    for row in list_rows('releases?per_page=100'):
        if row['assets']:
            raise ValueError('separate release asset review required')
        fields('release-' + str(row['id']), row, 'name', 'body', 'tag_name', 'target_commitish')
    for row in list_rows('issues?state=all&per_page=100'):
        number = int(row['number'])
        fields(f'issue-{number}', row, 'title', 'body')
        if 'pull_request' in row:
            for endpoint in ('reviews', 'comments'):
                for comment in list_rows(f'pulls/{number}/{endpoint}?per_page=100'):
                    fields(f'pr-{endpoint}-{int(comment["id"])}', comment, 'body', 'path')
    for path, name in (('issues/comments', 'issue-comment'), ('comments', 'commit-comment')):
        for row in list_rows(path + '?per_page=100'):
            fields(f'{name}-{int(row["id"])}', row, 'body', 'path')
    count = 0
    for row in list_rows('actions/runs?per_page=100', 'workflow_runs'):
        run_id = int(row['id'])
        fields(f'run-{run_id}', row, 'name', 'display_title', 'head_branch')
        if run_id == int(os.environ['GITHUB_RUN_ID']):
            continue
        if row['status'] != 'completed':
            raise ValueError('another workflow log is still changing')
        for attempt in range(1, int(row['run_attempt']) + 1):
            endpoint = f'actions/runs/{run_id}/attempts/{attempt}'
            try:
                payload = api(endpoint + '/logs')
            except subprocess.CalledProcessError as error:
                if json.loads(error.output or b'{}').get('status') != '404':
                    raise
                if (run_id, attempt) in REMOVED_LOG_ATTEMPTS:
                    print(f'Confirmed reviewed deletion for run {run_id}, attempt {attempt}.')
                    continue
                # An invalid workflow can have deployment/check metadata but no runner jobs.
                if list_rows(endpoint + '/jobs?per_page=100', 'jobs'):
                    raise
                continue
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                entries = archive.infolist()
                if sum(item.file_size for item in entries) > MAX_LOG_BYTES:
                    raise ValueError('oversize log archive')
                for index, item in enumerate(entries):
                    if not item.is_dir():
                        save(f'log-{run_id}-{attempt}-{index}', archive.read(item))
            count += 1
    print(f'Collected {count} completed Actions log attempts and hosted metadata.')


def scan(directory, private):
    if private:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink):
            result = scan_inventory(directory, private=True)
        verdict = 'blocked publication' if result else 'passed'
        print(f'Private disclosure scan {verdict}; details omitted.')
        return result
    return scan_inventory(directory, private=False)


def scan_inventory(directory, private):
    policy = scanner.load_policy(scanner.DEFAULT_POLICY, require_private=private, include_private=private)
    result = scanner.Scanner(directory / 'history.git', policy).scan(staged=False)
    if os.environ['GITHUB_EVENT_NAME'] == 'workflow_run':
        name = event_payload()['workflow_run']['head_branch'] or ''
        if scanner.content_rules(name, policy):
            print('Candidate ref metadata blocked; details omitted.')
            return 1
        return result
    hit = False
    for path in (directory / 'hosted').iterdir():
        text = path.read_text(errors='strict')
        if any('institution-fingerprint' in scanner.content_rules(line, policy)
               for line in text.splitlines()):
            hit = True
    return int(bool(result or hit))


def require_mode(private):
    if private != private_event() or (not private and os.environ['GITHUB_EVENT_NAME'] != 'workflow_run'):
        raise ValueError('invalid disclosure policy mode for event')


def main():
    try:
        command = sys.argv[1]
        directory = Path(os.environ['RUNNER_TEMP']) / 'disclosure-inventory'
        if command in ('collect-public', 'collect-private'):
            private = command == 'collect-private'
            require_mode(private)
            require_repository_visibility(private)
            sha = candidate()
            directory.mkdir(mode=0o700)
            fetch_git(directory / 'history.git', sha)
            if sha is None:
                collect_hosted(directory / 'hosted')
        elif command in ('scan-public', 'scan-private'):
            private = command == 'scan-private'
            require_mode(private)
            return scan(directory, private)
        elif command == 'collect-candidate':
            sha = pushed_candidate()
            directory.mkdir(mode=0o700)
            fetch_git(directory / 'history.git', sha)
        elif command == 'scan-candidate-private':
            pushed_candidate()
            return scan_candidate_private(directory)
        elif command in ('report', 'report-private'):
            sha = pushed_candidate() if command == 'report-private' else candidate()
            if sha is None:
                raise ValueError('missing candidate')
            state = 'success' if os.environ['SCAN_OUTCOME'] == 'success' else 'failure'
            target = f'https://github.com/{REPOSITORY}/actions/runs/{int(os.environ["GITHUB_RUN_ID"])}'
            context = PRIVATE_STATUS if command == 'report-private' else STATUS
            api('statuses/' + sha, '--method', 'POST', '-f', 'context=' + context,
                '-f', 'state=' + state, '-f', 'target_url=' + target)
        else:
            raise ValueError('unknown command')
        return 0
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, subprocess.SubprocessError):
        print('Disclosure inventory or verification could not complete; details omitted.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
