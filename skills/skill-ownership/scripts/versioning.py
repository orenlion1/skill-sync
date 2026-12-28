#!/usr/bin/env python3
"""Version metadata: frontmatter shape, VERSION agreement, and the downstream lock.

A carried copy says which release it is in one place only: a single quoted
`metadata.version` in its SKILL.md frontmatter. Where it came from lives in the
Skill Sync lock that carries it, never in frontmatter. Every reader here fails closed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

SEMVER = r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)'
VERSION_LINE = re.compile(rf'  version: "({SEMVER})"')
CARRIED_SKILL = 'skills/skill-ownership'
PACKAGE = 'skill-ownership'
LOCK_DIRECTORY = 'policy/skill-sync'
LOCK_SCHEMA = 'skill-sync-lock/v1'
LOCK_KEYS = {'schema', 'upstream', 'catalog', 'version', 'commit', 'roots', 'packages',
             'files', 'local_adaptations'}
# Retired: releases before Skill Sync carried this skill recorded it here.
LEGACY_PIN_RELATIVE = 'policy/skill-ownership-pin.json'


def read_regular(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError(f'{path}: expected a readable regular file under 1 MiB')
    return path.read_text(encoding='utf-8')


def _metadata_lines(path: Path) -> tuple[list[str], int, list[int]]:
    """Return all lines, the index of `metadata:`, and the indexes of its block lines."""
    lines = read_regular(path).splitlines(keepends=True)
    bare = [line.rstrip('\n') for line in lines]
    if not bare or bare[0] != '---' or '---' not in bare[1:]:
        raise ValueError(f'{path}: missing closed frontmatter')
    closing = bare.index('---', 1)
    heads = [i for i in range(1, closing) if re.match(r'metadata\s*:', bare[i])]
    if not heads:
        raise ValueError(f'{path}: metadata is missing')
    if len(heads) != 1 or bare[heads[0]] != 'metadata:':
        raise ValueError(f'{path}: metadata must be a unique block mapping')
    block = []
    for i in range(heads[0] + 1, closing):
        if bare[i].strip() and not bare[i].startswith((' ', '\t')):
            break
        if bare[i].strip():
            block.append(i)
    return lines, heads[0], block


def declared_version(path: Path) -> str:
    """The version a skill declares, or ValueError naming the shape rule it breaks."""
    lines, _, block = _metadata_lines(path)
    versions = [i for i in block if re.match(r'\s*version\s*:', lines[i])]
    others = [i for i in block if i not in versions]
    if others:
        raise ValueError(f'{path}: metadata holds a key other than version')
    if len(versions) != 1:
        raise ValueError(f'{path}: metadata needs exactly one version')
    match = VERSION_LINE.fullmatch(lines[versions[0]].rstrip('\n'))
    if not match:
        raise ValueError(f'{path}: metadata.version must be a quoted SemVer string, '
                         f'for example version: "0.1.0"')
    return match.group(1)


def frontmatter_errors(path: Path) -> list[str]:
    try:
        declared_version(path)
    except (OSError, ValueError, UnicodeError) as error:
        return [str(error)]
    return []


def set_version(path: Path, version: str) -> None:
    """Rewrite the version value and nothing else; refuse anything not already well formed."""
    if not re.fullmatch(SEMVER, version):
        raise ValueError(f'expected stable unprefixed SemVer, got {version!r}')
    declared_version(path)
    lines, _, block = _metadata_lines(path)
    index = block[0]
    lines[index] = f'  version: "{version}"' + ('\n' if lines[index].endswith('\n') else '')
    path.write_text(''.join(lines), encoding='utf-8')


def skill_files(repository: Path, skills_dir: str = 'skills') -> list[Path]:
    catalog = repository / skills_dir
    if catalog.is_symlink() or not catalog.is_dir():
        return []
    carried = set()
    lock_directory = repository / LOCK_DIRECTORY
    if lock_directory.exists():
        if lock_directory.is_symlink() or not lock_directory.is_dir():
            raise ValueError('invalid carried lock directory')
        for pin in sorted(lock_directory.glob('*.json')):
            lock = load_lock(pin)
            for package in lock['packages']:
                if package in carried or package == PACKAGE:
                    raise ValueError('duplicate or native package in carried locks')
                carried.add(package)
    return sorted(p / 'SKILL.md' for p in catalog.iterdir()
                  if p.is_dir() and not p.name.startswith('.') and p.name not in carried)


def agreement_errors(repository: Path, tag: str | None = None) -> tuple[list[str], int]:
    """Upstream rule: native skill versions and the tag agree; carried skills retain their pins."""
    try:
        raw = read_regular(repository / 'VERSION')
    except (OSError, ValueError) as error:
        return [str(error)], 0
    version = raw.strip()
    if not re.fullmatch(SEMVER, version) or raw != version + '\n':
        return ['VERSION must contain one stable SemVer value and a trailing newline'], 0
    errors = []
    skills = skill_files(repository)
    if not skills:
        return [f'no skills found under {repository / "skills"}'], 0
    for skill in skills:
        name = f'skills/{skill.parent.name}'
        try:
            declared = declared_version(skill)
        except (OSError, ValueError, UnicodeError) as error:
            errors.append(str(error))
            continue
        if declared != version:
            errors.append(f'{name}: metadata.version {declared!r} differs from VERSION '
                          f'{version!r}')
    if tag is not None and tag != version:
        errors.append(f'tag {tag!r} differs from VERSION {version!r}')
    return errors, len(skills)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate lock key: {key}')
        result[key] = value
    return result


def validate_repository_url(repository: str) -> None:
    parsed = urlsplit(repository) if isinstance(repository, str) else None
    if (parsed is None or parsed.scheme != 'https' or not parsed.hostname
            or parsed.username is not None or parsed.password is not None or parsed.query
            or parsed.fragment or not parsed.path.strip('/') or re.search(r'\s', repository)):
        raise ValueError('invalid lock upstream: expected a plain https URL')


def safe_relative(path: str) -> bool:
    """True for a normalized relative POSIX path that cannot leave its base directory."""
    pure = PurePosixPath(path)
    return (bool(path) and not pure.is_absolute() and '\\' not in path
            and all(part not in ('', '.', '..') for part in pure.parts)
            and str(pure) == path)


def load_lock(path: Path) -> dict:
    """Parse and validate a Skill Sync lock; ValueError names the offending field."""
    lock = json.loads(read_regular_bounded(path), object_pairs_hook=_unique_object)
    if not isinstance(lock, dict) or set(lock) != LOCK_KEYS:
        raise ValueError(f'{path.name}: lock must hold exactly: ' + ', '.join(sorted(LOCK_KEYS)))
    if lock['schema'] != LOCK_SCHEMA:
        raise ValueError(f'{path.name}: unsupported lock schema: {lock["schema"]!r}')
    validate_repository_url(lock['upstream'])
    if not isinstance(lock['commit'], str) or not re.fullmatch(r'[0-9a-f]{40}', lock['commit']):
        raise ValueError(f'{path.name}: invalid lock commit: expected a full lowercase SHA')
    if not isinstance(lock['version'], str) or not re.fullmatch(SEMVER, lock['version']):
        raise ValueError(f'{path.name}: invalid lock version: {lock["version"]!r}')
    for key in ('roots', 'packages'):
        if (not isinstance(lock[key], list) or not lock[key]
                or not all(isinstance(value, str) for value in lock[key])):
            raise ValueError(f'{path.name}: lock {key} must be a nonempty list of names')
    files = lock['files']
    if not isinstance(files, dict) or not files:
        raise ValueError(f'{path.name}: lock files must be a nonempty object')
    for name, spec in files.items():
        if (not isinstance(name, str) or not safe_relative(name) or not isinstance(spec, dict)
                or set(spec) != {'sha256', 'mode'} or not isinstance(spec['sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', spec['sha256'])
                or spec['mode'] not in (0o644, 0o755)):
            raise ValueError(f'{path.name}: invalid lock file entry: {name!r}')
    adaptations = lock['local_adaptations']
    if not isinstance(adaptations, list):
        raise ValueError(f'{path.name}: lock local_adaptations must be a list')
    for entry in adaptations:
        if (not isinstance(entry, dict) or set(entry) != {'path', 'reason'}
                or not isinstance(entry['path'], str) or entry['path'] not in files
                or not isinstance(entry['reason'], str) or not entry['reason'].strip()):
            raise ValueError(f'{path.name}: lock local_adaptations entries need a locked '
                             'path and a nonempty reason')
    return lock


def read_regular_bounded(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError(f'{path}: expected a readable regular file under 8 MiB')
    return path.read_text(encoding='utf-8')


def carried_files(repository: Path) -> dict:
    """Current bytes of the carried copy, as Skill Sync hashes them."""
    directory = repository / CARRIED_SKILL
    found = {}
    for parent, dirs, files in os.walk(directory, followlinks=False):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for name in dirs + files:
            if (Path(parent) / name).is_symlink():
                raise ValueError(f'symlink in carried copy: {Path(parent) / name}')
        for name in files:
            if name.endswith(('.pyc', '.pyo')):
                continue
            path = Path(parent) / name
            mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
            found[path.relative_to(repository).as_posix()] = {
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'mode': mode}
    return found


def find_lock(repository: Path) -> tuple[Path | None, dict | None]:
    """The one Skill Sync lock that carries this skill, or (None, None)."""
    directory = repository / LOCK_DIRECTORY
    if not directory.is_dir() or directory.is_symlink():
        return None, None
    found = []
    for path in sorted(directory.glob('*.json')):
        lock = load_lock(path)
        if PACKAGE in lock['packages']:
            found.append((path, lock))
    if len(found) > 1:
        raise ValueError('more than one Skill Sync lock carries skills/skill-ownership: '
                         + ', '.join(path.name for path, _ in found))
    return found[0] if found else (None, None)


def lock_errors(repository: Path) -> list[str]:
    """Downstream rule: one Skill Sync lock carries this skill and matches its bytes."""
    if (repository / LEGACY_PIN_RELATIVE).exists() or (repository / LEGACY_PIN_RELATIVE).is_symlink():
        return [f'{LEGACY_PIN_RELATIVE} is retired; migrate the carried copy to a Skill Sync '
                'lock (skills/skill-ownership/references/carrying.md#migrate-a-legacy-pin)']
    try:
        path, lock = find_lock(repository)
        if lock is None:
            return [f'no Skill Sync lock in {LOCK_DIRECTORY}/ carries {CARRIED_SKILL}; adopt it '
                    'with Skill Sync (skills/skill-ownership/references/carrying.md)']
        carried = declared_version(repository / CARRIED_SKILL / 'SKILL.md')
        current = carried_files(repository)
    except (OSError, ValueError, UnicodeError) as error:
        return [str(error)]
    errors = []
    if lock['version'] != carried:
        errors.append(f'{path.name}: lock version {lock["version"]!r} does not match the '
                      f'carried copy\'s metadata.version {carried!r}')
    prefix = CARRIED_SKILL + '/'
    locked = {name: spec for name, spec in lock['files'].items() if name.startswith(prefix)}
    adapted = {entry['path'] for entry in lock['local_adaptations']}
    drift = sorted(name for name in set(current) | set(locked)
                   if name not in adapted and current.get(name) != locked.get(name))
    if drift:
        errors.append(f'{path.name}: undeclared drift from the locked release: '
                      + ', '.join(drift))
    return errors
