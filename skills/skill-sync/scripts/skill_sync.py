#!/usr/bin/env python3
"""Publish, adopt and update versioned carried skills. Mutations require --apply."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from catalog import (closure, encoded, entry, export, loads, name, read_tree, relative,
                     require, selected_files, snapshot, upstream_url, version_key)
from publishers import canonical_url, resolve_release, source_identity
from releases import Releases, git, read_committed_tree

LOCK_SCHEMA = 'skill-sync-lock/v1'


def safe_path(root, path):
    relative(path)
    target = root
    for part in Path(path).parts:
        if target.is_dir():
            folded = unicodedata.normalize('NFC', part).casefold()
            require(not any(p.name != part and unicodedata.normalize('NFC', p.name).casefold() == folded
                            for p in target.iterdir()), 'case or Unicode path collision: ' + path)
        target = target / part
        require(not target.is_symlink(), 'symlink in receiving path: ' + path)
        if target != root / path:
            require(not target.exists() or target.is_dir(), 'non-directory ancestor: ' + path)
    return target


def read_lock(root, catalog_id):
    path = safe_path(root, 'policy/skill-sync/' + name(catalog_id) + '.json')
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_size <= 8 * 1024 * 1024, 'invalid lock file')
    lock = loads(path.read_bytes())
    require(isinstance(lock, dict) and set(lock) == {'schema', 'upstream', 'catalog', 'version',
            'commit', 'roots', 'packages', 'files', 'local_adaptations'}
            and lock['schema'] == LOCK_SCHEMA and lock['catalog'] == catalog_id, 'invalid skill-sync lock')
    upstream_url(lock['upstream'])
    version_key(lock['version'])
    require(isinstance(lock['commit'], str) and re.fullmatch('[0-9a-f]{40}', lock['commit']), 'invalid locked commit')
    for key in ('roots', 'packages'):
        require(isinstance(lock[key], list) and lock[key] and all(isinstance(p, str) for p in lock[key])
                and len(set(lock[key])) == len(lock[key]), 'invalid locked package selection')
        for package in lock[key]:
            name(package)
    require(isinstance(lock['files'], dict) and lock['files'], 'invalid locked files')
    for path, spec in lock['files'].items():
        relative(path)
        require(any(path.startswith('skills/' + p + '/') for p in lock['packages']), 'locked file outside carried packages')
        require(isinstance(spec, dict) and set(spec) == {'sha256', 'mode'}
                and isinstance(spec['sha256'], str) and re.fullmatch('[0-9a-f]{64}', spec['sha256'])
                and spec['mode'] in (0o644, 0o755), 'invalid locked file digest/mode')
    require(isinstance(lock['local_adaptations'], list), 'invalid local adaptations')
    seen = set()
    for adaptation in lock['local_adaptations']:
        require(isinstance(adaptation, dict) and set(adaptation) == {'path', 'reason'}
                and isinstance(adaptation['reason'], str) and adaptation['reason'].strip(), 'adaptation requires reason')
        path = relative(adaptation['path'])
        require(path in lock['files'] and path not in seen, 'adaptation must name a unique pinned file')
        seen.add(path)
    return lock


def local_files(root, packages):
    found = {}
    for package in packages:
        directory = safe_path(root, 'skills/' + package)
        if not directory.exists():
            continue
        require(directory.is_dir(), 'carried package is not a directory')
        for parent, dirs, files in os.walk(directory, followlinks=False):
            # Caches are generated runtime state, never package contents.
            dirs[:] = [d for d in dirs if d != '__pycache__']
            for value in dirs + files:
                p = Path(parent) / value
                require(not p.is_symlink(), 'symlink in carried package')
            for value in files:
                if value.endswith(('.pyc', '.pyo')):
                    continue
                p = Path(parent) / value
                require(p.is_file() and p.stat().st_size <= 8 * 1024 * 1024, 'invalid carried file')
                found[p.relative_to(root).as_posix()] = (p.read_bytes(), 0o755 if p.stat().st_mode & 0o111 else 0o644)
    return found


def drift(root, lock, current):
    adaptations = {a['path'] for a in lock['local_adaptations']}
    return sorted(path for path in set(current) | set(lock['files']) if path not in adaptations
                  and (entry(*current[path]) if path in current else None) != lock['files'].get(path))


def verify_lock(lock, releases):
    require(releases.tags.get(lock['version']) == lock['commit'], 'pinned release was removed or retagged')
    _, manifest, tree = releases.read(lock['version'])
    require(lock['packages'] == closure(manifest, lock['roots']), 'locked dependency selection differs from release')
    files = selected_files(manifest, lock['packages'], tree, lock['upstream'])
    require(lock['files'] == {p: entry(*value) for p, value in files.items()}, 'locked checksums differ from pinned release')


def apply_files(root, lock_path, before, after, lock_bytes):
    """Stage then replace; roll back file bytes/modes on a normal write failure."""
    paths = sorted(set(before) | set(after))
    backup_lock = lock_path.read_bytes() if lock_path.exists() else None
    for path in paths:
        safe_path(root, path)
    safe_path(root, lock_path.relative_to(root).as_posix())
    with tempfile.TemporaryDirectory(prefix='skill-sync-stage-') as temp:
        stage = Path(temp)
        for path, (content, mode) in after.items():
            p = stage / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
            p.chmod(mode)
        changed = []
        try:
            for path in paths:
                if before.get(path) == after.get(path):
                    continue
                p = safe_path(root, path)
                if path in before:
                    require(p.is_file() and (p.read_bytes(), 0o755 if p.stat().st_mode & 0o111 else 0o644) == before[path],
                            'receiving file changed after preview: ' + path)
                else:
                    require(not p.exists(), 'new collision after preview: ' + path)
                if path not in after:
                    p.unlink()
                else:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    # Keep rename on the destination filesystem.
                    fd, temporary = tempfile.mkstemp(prefix='.skill-sync-', dir=p.parent)
                    try:
                        with os.fdopen(fd, 'wb') as out:
                            out.write((stage / path).read_bytes())
                        os.chmod(temporary, after[path][1])
                        os.replace(temporary, p)
                    finally:
                        if os.path.exists(temporary):
                            os.unlink(temporary)
                changed.append(path)
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix='.skill-sync-lock-', dir=lock_path.parent)
            try:
                with os.fdopen(fd, 'wb') as out:
                    out.write(lock_bytes)
                os.chmod(temporary, 0o644)
                os.replace(temporary, lock_path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            # Read-back is part of apply; do not claim a successful write from rename alone.
            for path, value in after.items():
                p = safe_path(root, path)
                require((p.read_bytes(), 0o755 if p.stat().st_mode & 0o111 else 0o644) == value,
                        'written file failed read-back: ' + path)
            require(lock_path.read_bytes() == lock_bytes, 'lock read-back failed')
        except BaseException:
            for path in reversed(changed):
                p = root / path
                if path in before:
                    p.write_bytes(before[path][0])
                    p.chmod(before[path][1])
                elif p.exists():
                    p.unlink()
            if backup_lock is not None:
                lock_path.write_bytes(backup_lock)
            elif lock_path.exists():
                lock_path.unlink()
            raise


def host_references(root, retired, carried):
    """Tracked host files whose text, path or link target names a retired package; never edited."""
    if not retired:
        return []
    pattern = '|'.join(old.replace('-', '[-_ ]') for old in sorted(retired))
    scope = ['--', '.', ':(exclude)policy/skill-sync', *(':(exclude)skills/' + package for package in carried)]

    def paths(*command):
        result = subprocess.run(['git', '-C', str(root), *command, *scope], capture_output=True, timeout=120)
        require(result.returncode in (0, 1), 'cannot search the receiving repository for renamed packages')
        return {os.fsdecode(path) for path in result.stdout.split(b'\0') if path}

    # git grep skips symlinks, which hosts use to expose carried skills to agents.
    named = {path for path in paths('ls-files', '-z') if re.search(pattern, path, re.I)
             or (root / path).is_symlink() and re.search(pattern, os.readlink(root / path), re.I)}
    return sorted(named | paths('grep', '-lzIiE', '-e', pattern))


def remove_empty_packages(root, packages):
    """Drop directories emptied by a rename or removal; anything left inside keeps its folder."""
    for package in packages:
        directory = safe_path(root, 'skills/' + package)
        for parent, _, _ in os.walk(directory, topdown=False):
            if not os.listdir(parent):
                os.rmdir(parent)


def operate(args):
    root = Path(args.repository).absolute()
    require(root.is_dir() and not root.is_symlink(), 'receiving repository must be a real directory')
    require(subprocess.run(['git', '-C', str(root), 'rev-parse', '--show-toplevel'], capture_output=True).stdout.decode().strip()
            == str(root.resolve()), 'target must be a Git repository root')
    require(not args.apply or (args.to and args.expect_commit),
            'apply requires --to and --expect-commit from the reviewed preview')
    source, protocol, publisher = source_identity(args.upstream, args.upstream_url)
    version, expected_commit, latest = resolve_release(publisher, args.to, args.expect_commit)
    releases = Releases(source, protocol)
    require(releases.tags.get(version) == expected_commit, 'Git transport differs from the verified release commit')
    commit, manifest, tree = releases.read(version)
    lock_path = safe_path(root, 'policy/skill-sync/' + manifest['id'] + '.json')
    lock = read_lock(root, manifest['id'])
    if lock:
        require(canonical_url(lock['upstream']) == publisher, 'cannot change pinned upstream')
        verify_lock(lock, releases)
        require(version_key(version) >= version_key(lock['version']), 'refusing release downgrade')
    else:
        require(args.command == 'adopt', 'no lock; adopt selected skills first')
    renames = manifest['renames']
    requested = (lock['roots'] if lock else []) + (args.skill or [])
    renamed = {p: renames[p] for p in requested + (lock['packages'] if lock else []) if p in renames}
    roots = sorted({renames.get(p, p) for p in requested})
    require(bool(roots), 'adoption requires --skill')
    require(set(roots) <= set(manifest['roots']), 'selected package is not an adoptable root')
    packages = closure(manifest, roots)
    url = lock['upstream'] if lock else publisher
    files = selected_files(manifest, packages, tree, url)
    expected = {p: entry(*v) for p, v in files.items()}
    before = local_files(root, sorted(set(packages) | set(lock['packages'] if lock else [])))
    pinned_current = {p: v for p, v in before.items()
                      if lock and any(p.startswith('skills/' + package + '/') for package in lock['packages'])}
    undeclared = drift(root, lock, pinned_current) if lock else []
    # Existing unpinned directories are collisions even when their bytes happen to match.
    for package in set(packages) - set(lock['packages'] if lock else []):
        require(not safe_path(root, 'skills/' + package).exists(), 'unmanaged package collision: ' + package)
    adaptations = lock['local_adaptations'] if lock else []
    unchanged = lock is not None and roots == lock['roots'] and expected == lock['files'] and packages == lock['packages']
    result = {'catalog': manifest['id'], 'upstream': url, 'current': lock['version'] if lock else None,
              'latest': latest, 'target': version, 'commit': commit, 'packages': packages, 'roots': roots,
              'status': 'drift' if undeclared else 'current' if unchanged else 'update-available',
              'renamed': renamed,
              'host_references': host_references(root, renamed, set(packages) | set(lock['packages'] if lock else [])),
              'drift': undeclared, 'apply': bool(args.apply),
              'host_files': sorted({p for package in packages for p in manifest['packages'][package]['host_files']}),
              'changed': sorted(p for p in set(before) | set(files) if before.get(p) != files.get(p))}
    if args.command == 'check':
        return result, 4 if undeclared else 0 if unchanged else 3
    require(not undeclared, 'refusing to overwrite undeclared local drift: ' + ', '.join(undeclared))
    if not args.apply or unchanged:
        return result, 0
    for adaptation in adaptations:
        path = adaptation['path']
        require(path in files and path in before, 'adapted path removed upstream or locally; resolve before update: ' + path)
        files[path] = before[path]
    new_lock = {'schema': LOCK_SCHEMA, 'upstream': url, 'catalog': manifest['id'], 'version': version,
                'commit': commit, 'roots': roots, 'packages': packages, 'files': expected,
                'local_adaptations': adaptations}
    apply_files(root, lock_path, before, files, encoded(new_lock))
    remove_empty_packages(root, sorted(set(lock['packages'] if lock else []) - set(packages)))
    return result, 0


def check_all(args):
    """Check every lock in the receiving repository against its own recorded publisher."""
    root = Path(args.repository).absolute()
    directory = safe_path(root, 'policy/skill-sync')
    require(directory.is_dir(), 'no Skill Sync locks to check')
    results, codes = [], []
    for path in sorted(directory.glob('*.json')):
        catalog_id = path.name.removesuffix('.json')
        try:
            lock = read_lock(root, catalog_id)
            one = argparse.Namespace(**{**vars(args), 'upstream': lock['upstream'], 'upstream_url': None})
            result, code = operate(one)
            require(result['catalog'] == catalog_id, 'lock name differs from its catalog')
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            result, code = {'catalog': catalog_id, 'status': 'error', 'error': str(error)}, 1
        results.append(result)
        codes.append(code)
    require(bool(results), 'no Skill Sync locks to check')
    # One unknown result makes the whole report unknown; drift outranks an available update.
    code = next((c for c in (1, 4, 3) if c in codes), 0)
    return {'catalogs': results}, code


def verify_local(repository):
    """Use the same offline validator as hosts carrying only the standalone helper."""
    import verify
    root = Path(repository).absolute()
    try:
        verify.verify(root)
    except verify.DriftError as error:
        return {'catalogs': [{'catalog': error.catalog, 'status': 'drift', 'drift': error.paths}],
                'verification': 'offline-files-only'}, 4
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {'catalogs': [{'status': 'error', 'error': str(error)}],
                'verification': 'offline-files-only'}, 1
    results = []
    for path in sorted((root / 'policy/skill-sync').glob('*.json')):
        lock = loads(path.read_bytes())
        results.append({'catalog': lock['catalog'], 'status': 'verified', 'drift': [],
                        'local_adaptations': lock['local_adaptations']})
    return {'catalogs': results, 'verification': 'offline-files-only'}, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    verify = commands.add_parser('verify', help='verify every carried lock offline')
    verify.add_argument('--repository', required=True)
    fleet = commands.add_parser('fleet', help='check, plan or apply an explicit repository inventory')
    fleet.add_argument('action', choices=('check', 'plan', 'apply'))
    fleet.add_argument('--inventory', required=True)
    fleet.add_argument('--workspace', required=True)
    fleet.add_argument('--plan')
    fleet.add_argument('--apply', action='store_true')
    fleet.add_argument('--run-checks', action='store_true')
    fleet.add_argument('--clone-missing', action='store_true')
    for command in ('validate', 'export'):
        sub = commands.add_parser(command)
        sub.add_argument('--source', default='.')
        if command == 'export':
            sub.add_argument('--output', required=True)
    for command in ('adopt', 'check', 'update'):
        sub = commands.add_parser(command)
        sub.add_argument('--repository', required=True)
        sub.add_argument('--upstream', required=command != 'check',
                         help='publisher to read; check without it reads every lock\'s own')
        sub.add_argument('--upstream-url', help='canonical publisher URL when using a local Git mirror')
        sub.add_argument('--to', help='stable release version')
        sub.add_argument('--expect-commit', help='reviewed full release commit SHA')
        sub.add_argument('--skill', action='append')
        sub.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'fleet':
            import fleet
            result, code = fleet.run(args, sys.modules[__name__])
        elif args.command == 'verify':
            result, code = verify_local(args.repository)
        elif args.command == 'validate':
            manifest = snapshot(read_tree(args.source))
            result, code = {'catalog': manifest['id'], 'packages': sorted(manifest['packages'])}, 0
        elif args.command == 'export':
            source = Path(args.source).resolve(strict=True)
            require(Path(git('rev-parse', '--show-toplevel', cwd=source)).resolve() == source,
                    'export source must be a Git repository root')
            commit = git('rev-parse', 'HEAD^{commit}', cwd=source)
            result = export(read_committed_tree(source, commit), args.output)
            result['commit'] = commit
            code = 0
        else:
            require(args.command == 'adopt' or not args.skill, '--skill is only for adoption; updates keep the selected compatible set')
            require(args.command != 'check' or not args.apply, 'check is read-only')
            if args.command == 'check' and args.upstream is None:
                require(not (args.upstream_url or args.to or args.expect_commit),
                        'checking every lock reads each lock\'s own publisher')
                result, code = check_all(args)
            else:
                result, code = operate(args)
        sys.stdout.write(encoded(result).decode())
        return code
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print('skill-sync: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
