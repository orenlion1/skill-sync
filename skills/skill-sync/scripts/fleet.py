"""Coordinate explicit repositories without changing their branches or Git history."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

from catalog import encoded, loads, require
from publishers import canonical_url
from releases import git

REPOSITORY = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')


def read_document(path):
    path = Path(path)
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 8 * 1024 * 1024,
            'expected bounded regular JSON file')
    return loads(path.read_bytes())


def inventory(path, workspace):
    document = read_document(path)
    require(isinstance(document, dict) and set(document) == {'schema', 'upstream', 'repositories'}
            and document['schema'] == 'skill-sync-fleet/v1', 'invalid fleet inventory')
    canonical_url(document['upstream'])
    require(isinstance(document['repositories'], list) and document['repositories'], 'empty fleet')
    base = Path(workspace).resolve(strict=True)
    seen_paths, seen_repositories = set(), set()
    entries = []
    for row in document['repositories']:
        require(isinstance(row, dict) and set(row) == {'repository', 'path', 'checks'}, 'invalid fleet entry')
        repository, relative = row['repository'], row['path']
        require(isinstance(repository, str) and REPOSITORY.fullmatch(repository), 'invalid repository identity')
        require(isinstance(relative, str) and relative and not Path(relative).is_absolute()
                and all(p not in ('.', '..') for p in Path(relative).parts), 'invalid fleet path')
        target = base / relative
        require(not any(p.is_symlink() for p in [target, *target.parents] if p != base.parent),
                'symlink in fleet path')
        target = target.resolve()
        require(target.is_relative_to(base) and target != base, 'fleet path escapes workspace')
        require(str(target) not in seen_paths and repository.casefold() not in seen_repositories,
                'duplicate fleet repository or path')
        checks = row['checks']
        require(isinstance(checks, list) and all(isinstance(c, list) and c and
                all(isinstance(a, str) and a and not any(ord(x) < 32 for x in a) for a in c)
                for c in checks), 'checks must be explicit argument arrays')
        seen_paths.add(str(target)); seen_repositories.add(repository.casefold())
        entries.append({**row, 'root': str(target)})
    return document, entries


def state(root):
    return {'head': git('rev-parse', 'HEAD', cwd=root),
            'status': git('status', '--porcelain=v1', '--untracked-files=all', cwd=root),
            'diff': hashlib.sha256(subprocess.check_output(
                ['git', '-C', str(root), 'diff', 'HEAD', '--binary'])).hexdigest()}


def receiver(row, clone):
    root = Path(row['root'])
    if not root.exists() and clone:
        root.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['gh', 'repo', 'clone', row['repository'], str(root)],
                       check=True, capture_output=True, timeout=180)
    require(root.is_dir() and not root.is_symlink(), 'receiving checkout is unavailable')
    require(Path(git('rev-parse', '--show-toplevel', cwd=root)).resolve() == root,
            'target must be a Git repository root')
    remote = git('remote', 'get-url', 'origin', cwd=root)
    for prefix in ('git@github.com:', 'ssh://git@github.com/'):
        if remote.startswith(prefix):
            remote = 'https://github.com/' + remote[len(prefix):]
    require(canonical_url(remote) == canonical_url('https://github.com/' + row['repository']),
            'receiving remote differs from inventory')
    return root


def options(root, upstream, command, *, apply=False, target=None, commit=None):
    return argparse.Namespace(repository=str(root), upstream=upstream, upstream_url=None,
                              command=command, apply=apply, to=target, expect_commit=commit, skill=None)


def run(args, sync):
    document, entries = inventory(args.inventory, args.workspace)
    fingerprint = hashlib.sha256(encoded(document)).hexdigest()
    plan = None
    if args.action == 'apply':
        require(args.apply and args.plan, 'fleet apply requires --apply and the reviewed --plan')
        require(not args.clone_missing, 'apply cannot create checkouts')
        plan = read_document(args.plan)
        require(isinstance(plan, dict) and plan.get('schema') == 'skill-sync-fleet-plan/v1'
                and plan.get('inventory_sha256') == fingerprint
                and plan.get('workspace') == str(Path(args.workspace).resolve())
                and isinstance(plan.get('repositories'), list), 'plan differs from inventory or workspace')
        require([r.get('repository') for r in plan['repositories']] == [r['repository'] for r in entries],
                'plan repository selection differs')
    else:
        require(not args.apply and not args.plan and not args.run_checks,
                'apply options require fleet apply')
    results, codes = [], []
    for index, row in enumerate(entries):
        outcome = {'repository': row['repository'], 'root': row['root']}
        try:
            root = receiver(row, args.clone_missing)
            before = state(root)
            if args.action == 'check':
                result, code = sync.operate(options(root, document['upstream'], 'check'))
            elif args.action == 'plan':
                require(not before['status'], 'receiving checkout has local changes')
                result, code = sync.operate(options(root, document['upstream'], 'update'))
                result['receiver_state'] = before
            else:
                reviewed = plan['repositories'][index]
                require(reviewed.get('root') == row['root'] and reviewed.get('status') != 'error',
                        'plan has no usable receiver preview')
                require(before == reviewed.get('receiver_state') and not before['status'],
                        'receiving checkout changed since preview')
                preview_args = options(root, document['upstream'], 'update', target=reviewed.get('target'),
                                       commit=reviewed.get('commit'))
                require(preview_args.to and preview_args.expect_commit, 'plan lacks target version or commit')
                preview, _ = sync.operate(preview_args)
                for key in ('catalog', 'upstream', 'target', 'commit', 'roots', 'packages', 'changed', 'drift'):
                    require(preview.get(key) == reviewed.get(key), 'receiving package preview changed: ' + key)
                preview_args.apply = True
                result, code = sync.operate(preview_args)
                if args.run_checks:
                    checks = []
                    for command in row['checks']:
                        checked = subprocess.run(command, cwd=root, capture_output=True, timeout=600)
                        # Host commands can emit sensitive data: return only command and exit status.
                        checks.append({'command': command, 'returncode': checked.returncode})
                        if checked.returncode:
                            code = 1
                            break
                    result['checks'] = checks
                    if code:
                        result['status'] = 'checks-failed'
            outcome.update(result)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            outcome.update(status='error', error=str(error))
            code = 1
        results.append(outcome); codes.append(code)
    report = {'schema': 'skill-sync-fleet-plan/v1' if args.action == 'plan' else 'skill-sync-fleet-result/v1',
              'inventory_sha256': fingerprint, 'workspace': str(Path(args.workspace).resolve()),
              'repositories': results}
    return report, next((code for code in (1, 4, 3) if code in codes), 0)
