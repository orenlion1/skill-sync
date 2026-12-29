#!/usr/bin/env python3
"""Keep a copied agent fix workflow equal to the template the carried release ships.

GitHub runs workflows only from `.github/workflows/`, so an adopter copies the template and a
Skill Sync update cannot reach that copy. This check fails until the copy catches up. A host
may choose the action pins, runner, Python version and opening comment; nothing else.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from versioning import CARRIED_SKILL, read_regular

WORKFLOWS = '.github/workflows'
TEMPLATE = f'{CARRIED_SKILL}/templates/workflows/skill-ownership-fix.yml'
# Every release of the template sets this marker, so a renamed copy is still recognized.
MARKER = re.compile(r'''^\s*MARKER:\s*['"]?\[skill-ownership-fix\]['"]?\s*$''', re.M)
USES = re.compile(r'^(\s*(?:- )?uses: )([\w./-]+)@([\w./-]+)([ \t]+#[^\n]*)?$', re.M)
HOST_VALUES = {key: re.compile(rf'^(\s*{key}: )(\S[^\n]*)$', re.M)
               for key in ('runs-on', 'python-version')}
COMMIT = re.compile(r'[0-9a-f]{40}')
UPDATE = f'python3 {CARRIED_SKILL}/scripts/ownership.py workflows --repository . --update'


def workflow_files(repository: Path) -> list[Path]:
    directory = repository / WORKFLOWS
    if not directory.exists():
        return []
    if not directory.resolve().is_relative_to(repository.resolve()):
        raise ValueError(f'{WORKFLOWS}: expected a directory inside the repository')
    return sorted(path for path in directory.iterdir() if path.suffix in ('.yml', '.yaml'))


def find_copies(repository: Path) -> list[Path]:
    return [path for path in workflow_files(repository) if MARKER.search(read_regular(path))]


def body(text: str) -> str:
    """Drop the opening comment, which a host may reword."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line and not line.startswith('#')),
                 len(lines))
    return '\n'.join(lines[start:]).rstrip() + '\n'


def comparable(text: str) -> str:
    text = USES.sub(r'\1\2@host', body(text))
    for pattern in HOST_VALUES.values():
        text = pattern.sub(r'\1host', text)
    return text


def action_pins(texts: list[str]) -> dict[str, str]:
    """Map each action to the first commit pin found, with its version comment."""
    pins: dict[str, str] = {}
    for text in texts:
        for _, action, reference, comment in USES.findall(text):
            if COMMIT.fullmatch(reference):
                pins.setdefault(action, f'@{reference}{comment}')
    return pins


def render(repository: Path, copy: Path) -> tuple[str, list[str]]:
    """Return the template with the host's choices kept, and the actions left unpinned."""
    text = read_regular(repository / TEMPLATE)
    current = read_regular(copy)
    others = [read_regular(path) for path in workflow_files(repository) if path != copy]
    pins = action_pins([current, *others])
    text = USES.sub(lambda m: m[1] + m[2] + pins.get(m[2], f'@{m[3]}{m[4] or ""}'), text)
    for key, pattern in HOST_VALUES.items():
        chosen = pattern.search(current)
        if chosen:
            text = pattern.sub(lambda m, value=chosen[2]: m[1] + value, text)
    unpinned = {action for _, action, reference, _ in USES.findall(text)
                if not COMMIT.fullmatch(reference)}
    return text, sorted(unpinned)


def outdated(repository: Path) -> tuple[list[Path], list[Path]]:
    """Return every copy, and those that differ from the carried template."""
    copies = find_copies(repository)
    if not copies:
        return [], []
    expected = comparable(read_regular(repository / TEMPLATE))
    return copies, [path for path in copies if comparable(read_regular(path)) != expected]


def errors(repository: Path) -> tuple[list[str], int]:
    copies, stale = outdated(repository)
    return [f'{path.relative_to(repository)} differs from the carried template, so it lacks '
            f'fixes in this release or has local changes; run: {UPDATE}'
            for path in stale], len(copies)


def update(repository: Path) -> list[tuple[Path, list[str]]]:
    """Rewrite every outdated copy; return each with the actions it leaves unpinned."""
    written = []
    for path in outdated(repository)[1]:
        text, unpinned = render(repository, path)
        if comparable(text) != comparable(read_regular(repository / TEMPLATE)):
            raise ValueError(f'{path}: the updated copy does not match the template')
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix='.workflow-')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                stream.write(text)
            os.chmod(temporary, path.stat().st_mode & 0o777)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        written.append((path, unpinned))
    return written
