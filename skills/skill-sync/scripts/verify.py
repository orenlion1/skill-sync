#!/usr/bin/env python3
"""Offline integrity check for Skill Sync locks; no publisher or credential access.

This standalone helper may also be carried as scripts/verify-skill-locks.py by hosts
that do not install the updater. Source: orenlion1/skill-sync, MIT License.
Offline verification proves agreement with the reviewed lock, not publisher authenticity.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import urlsplit

LOCK_KEYS = {'schema', 'upstream', 'catalog', 'version', 'commit', 'roots', 'packages',
             'files', 'local_adaptations'}
NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


class DriftError(ValueError):
    def __init__(self, catalog, paths):
        self.catalog, self.paths = catalog, paths
        super().__init__('carried file drift')


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def verify(root):
    if Path(root).is_symlink():
        raise ValueError('symlink repository root')
    root = Path(root).resolve(strict=True)
    if (root / 'policy').is_symlink() or (root / 'skills').is_symlink():
        raise ValueError('symlink in managed directory ancestry')
    directory = root / 'policy/skill-sync'
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('missing regular lock directory')
    locks = sorted(directory.glob('*.json'))
    if not locks:
        raise ValueError('no locks verified')
    owners = set()
    for path in locks:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError('invalid lock file')
        lock = json.loads(path.read_bytes(), object_pairs_hook=unique)
        if (not isinstance(lock, dict) or set(lock) != LOCK_KEYS
                or lock.get('schema') != 'skill-sync-lock/v1' or lock.get('catalog') != path.stem
                or not NAME.fullmatch(path.stem)
                or not isinstance(lock.get('packages'), list) or not lock['packages']
                or not isinstance(lock.get('files'), dict) or not lock['files']):
            raise ValueError('invalid lock')
        upstream = lock['upstream']
        url = urlsplit(upstream) if isinstance(upstream, str) else None
        if (not url or url.scheme != 'https' or not url.hostname or not url.path.strip('/')
                or url.username or url.password or url.query or url.fragment
                or re.search(r'\s', upstream)
                or not isinstance(lock['version'], str)
                or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', lock['version'])
                or not isinstance(lock['commit'], str) or not re.fullmatch('[0-9a-f]{40}', lock['commit'])):
            raise ValueError('invalid lock provenance')
        packages = lock['packages']
        if any(not isinstance(p, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', p)
               or p in owners for p in packages) or len(set(packages)) != len(packages):
            raise ValueError('invalid or multiply owned package')
        owners.update(packages)
        roots = lock['roots']
        if (not isinstance(roots, list) or not roots or any(not isinstance(p, str) for p in roots)
                or len(set(roots)) != len(roots) or not set(roots) <= set(packages)):
            raise ValueError('invalid root selection')
        adaptations = lock.get('local_adaptations')
        if not isinstance(adaptations, list) or any(
                not isinstance(a, dict) or set(a) != {'path', 'reason'}
                or a['path'] not in lock['files'] or not isinstance(a['reason'], str) or not a['reason'].strip()
                for a in adaptations):
            raise ValueError('invalid adaptation')
        adapted = {a['path'] for a in adaptations}
        if len(adapted) != len(adaptations):
            raise ValueError('duplicate adaptation')
        actual = {}
        for package in packages:
            folder = root / 'skills' / package
            if folder.is_symlink():
                raise ValueError('unsafe package')
            if not folder.is_dir():
                raise DriftError(lock['catalog'], ['skills/' + package])
            for file in folder.rglob('*'):
                if file.is_symlink():
                    raise ValueError('symlink in carried package')
                if file.is_dir() or '__pycache__' in file.parts or file.suffix in ('.pyc', '.pyo'):
                    continue
                if not file.is_file() or file.stat().st_size > 8 * 1024 * 1024:
                    raise ValueError('invalid carried file')
                actual[file.relative_to(root).as_posix()] = {
                    'sha256': hashlib.sha256(file.read_bytes()).hexdigest(),
                    'mode': 0o755 if file.stat().st_mode & 0o111 else 0o644}
        for name, spec in lock['files'].items():
            relative = PurePosixPath(name)
            if (relative.is_absolute() or '..' in relative.parts or '\\' in name or relative.as_posix() != name
                    or not any(name.startswith('skills/' + p + '/') for p in packages)
                    or not isinstance(spec, dict) or set(spec) != {'sha256', 'mode'}
                    or not isinstance(spec['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', spec['sha256'])
                    or spec['mode'] not in (0o644, 0o755)):
                raise ValueError('invalid pinned file')
        changed = sorted(set(actual) ^ set(lock['files']) | {
            name for name, spec in lock['files'].items()
            if name in actual and name not in adapted and spec != actual[name]})
        if changed:
            raise DriftError(lock['catalog'], changed)
    return len(locks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', required=True)
    args = parser.parse_args()
    try:
        print('Verified %d Skill Sync lock(s) offline.' % verify(args.repository))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('skill-sync verify: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
