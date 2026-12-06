#!/usr/bin/env python3
"""Keep a carried copy of this skill in step with an upstream release.

`report` is read-only: it says which release the repository carries, which is the latest,
what changed between them, and whether the carried copy drifted from its pinned release.
`apply` replaces the carried copy and updates the pin together, preserving the files the
pin declares as local adaptations. It writes only inside the carried directory and the pin
file, and never commits: the result is one working-tree change for the repository's own
review path.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import secrets
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

import versioning

CARRIED = versioning.CARRIED_SKILL
RELEASE_TAG = re.compile(rf'refs/tags/({versioning.SEMVER})(\^\{{\}})?')
EXIT_BEHIND = 3
EXIT_DRIFT = 4


def _git(*args: str, cwd: Path | None = None) -> str:
    # Upstream sources are operator input: allow only local and HTTPS transports, never
    # command-running ones such as ext:: or ssh with a crafted host.
    environment = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='file:https')
    result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True,
                            env=environment)
    if result.returncode:
        raise ValueError(f'git {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}')
    return result.stdout


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split('.'))


def releases(source: str) -> dict[str, str]:
    """Release tags of the upstream, each mapped to the commit it names."""
    found: dict[str, str] = {}
    for line in _git('ls-remote', '--tags', '--', source).splitlines():
        sha, _, ref = line.partition('\t')
        match = RELEASE_TAG.fullmatch(ref)
        if match and (match.group(2) or match.group(1) not in found):
            found[match.group(1)] = sha  # a peeled entry wins: it is the commit itself
    if not found:
        raise ValueError(f'no release tags found at {source}')
    return found


def github_project(url: str) -> str:
    versioning.validate_repository_url(url)
    parsed = urlsplit(url)
    project = parsed.path.strip('/').removesuffix('.git')
    if parsed.netloc != 'github.com' or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', project):
        raise ValueError('release verification requires a canonical GitHub repository URL')
    return project


def published_tags(url: str) -> set[str]:
    project = github_project(url)
    data = subprocess.check_output(['gh', 'api', '--hostname', 'github.com', '--paginate', '--slurp',
                                    f'repos/{project}/releases?per_page=100'], text=True)
    return {release['tag_name'] for page in json.loads(data) for release in page
            if release['published_at'] and not release['draft'] and not release['prerelease']}


def safe_destination(root: Path, relative: str) -> Path:
    if not versioning.safe_relative(relative):
        raise ValueError('invalid destination path')
    path = root
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('destination must not contain a symlink')
    return path


@contextmanager
def destination_parent(root: Path, relative: Path, create=False):
    """Anchor every filesystem mutation to directory handles opened without following links."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in relative.parent.parts:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def replace_file(root: Path, path: Path, content: bytes, mode: int) -> None:
    with destination_parent(root, path.relative_to(root), create=True) as parent:
        temporary = '.sync-' + secrets.token_hex(16)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, 'wb') as staged:
                staged.write(content)
                os.fchmod(staged.fileno(), mode)
            os.replace(temporary, path.name, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try:
                os.unlink(temporary, dir_fd=parent)
            except FileNotFoundError:
                pass


def verify_publication(project: str, tag: str, sha: str) -> None:
    def api(path: str):
        data = subprocess.check_output(['gh', 'api', '--hostname', 'github.com',
                                        f'repos/{project}/{path}'.rstrip('/')], text=True)
        return json.loads(data)

    branch = api('')['default_branch']
    comparison = api(f'compare/{sha}...{quote(branch, safe="")}')
    if comparison['merge_base_commit']['sha'] != sha:
        raise ValueError('release is outside default branch history')
    for workflow in ('security.yml', 'release.yml'):
        runs = api(f'actions/workflows/{workflow}/runs?event=push&head_sha={sha}&per_page=100')
        tagged = [run for run in runs['workflow_runs'] if run['head_branch'] == tag
                  and run['head_sha'] == sha]
        if not tagged or tagged[0]['conclusion'] != 'success':
            raise ValueError(f'release {tag} lacks successful tag verification for {workflow}')


class Upstream:
    """A throwaway local mirror of the release tags, outside the target repository."""

    def __init__(self, source: str, canonical: str):
        if not isinstance(source, str) or not source or source.startswith('-'):
            raise ValueError('upstream source must be a repository URL or path, not an option')
        self.source = source
        self.project = github_project(canonical)
        approved = published_tags(canonical)
        canonical_refs = releases(canonical)
        self.releases = {tag: sha for tag, sha in canonical_refs.items() if tag in approved}
        if not self.releases:
            raise ValueError('no published stable release tags')
        self.directory = Path(tempfile.mkdtemp(prefix='skill-ownership-sync-'))
        _git('init', '--quiet', '--bare', str(self.directory))

    def close(self) -> None:
        shutil.rmtree(self.directory, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def fetch(self, version: str) -> None:
        if version not in self.releases:
            raise ValueError(f'no release {version} at {self.source}')
        _git('fetch', '--quiet', '--depth', '1', '--', self.source,
             f'+refs/tags/{version}:refs/tags/{version}', cwd=self.directory)

    def files(self, version: str) -> dict[str, tuple[bytes, bool]]:
        """Carried files of a release: relative path to (content, executable)."""
        verify_publication(self.project, version, self.releases[version])
        self.fetch(version)
        commit = self.releases[version]
        if _git('rev-parse', f'{version}^{{commit}}', cwd=self.directory).strip() != commit:
            raise ValueError('fetched release differs from its published tag')
        listing = _git('ls-tree', '-r', '-z', commit, '--', CARRIED, cwd=self.directory)
        result = {}
        for entry in filter(None, listing.split('\0')):
            meta, _, path = entry.partition('\t')
            mode, kind, sha = meta.split()
            if kind != 'blob' or mode == '120000':
                raise ValueError(f'release {version} carries a non-regular file: {path}')
            content = subprocess.run(['git', 'cat-file', 'blob', sha], cwd=self.directory,
                                     capture_output=True, check=True).stdout
            result[path[len(CARRIED) + 1:]] = (content, mode == '100755')
        if 'SKILL.md' not in result:
            raise ValueError(f'release {version} has no {CARRIED}/SKILL.md')
        return result


def carried_files(repository: Path) -> dict[str, bytes]:
    directory = safe_destination(repository, CARRIED)
    if directory.is_symlink():
        raise ValueError(f'{CARRIED} must not be a symlink')
    if not directory.is_dir():
        return {}
    files = {}
    for path in sorted(directory.rglob('*')):
        relative = path.relative_to(directory).as_posix()
        if path.is_symlink():
            raise ValueError(f'{CARRIED}/{relative} must not be a symlink')
        if '__pycache__' in path.parts or path.is_dir():
            continue
        if not path.is_file():
            raise ValueError('carried entry is not a regular file')
        files[relative] = path.read_bytes()
    return files


def drift(repository: Path, pinned: dict[str, tuple[bytes, bool]], adaptations: set[str]) -> list[str]:
    """Carried files that differ from the pinned release and are not declared adaptations."""
    local = carried_files(repository)
    names = set(local) | set(pinned)
    return sorted(name for name in names if name not in adaptations
                  and local.get(name) != (pinned[name][0] if name in pinned else None))


def _load(repository: Path) -> dict | None:
    path = safe_destination(repository, versioning.PIN_RELATIVE)
    if not path.exists() and not path.is_symlink():
        return None
    return versioning.load_pin(path)


def report(repository: Path, source: str | None = None) -> dict:
    """Read-only: what the repository carries, what is latest, what changed, what drifted."""
    repository = Path(repository)
    pin = _load(repository)
    if pin is None:
        raise ValueError(f'pin is missing: {versioning.PIN_RELATIVE}; adopt with sync --apply '
                         f'--upstream <repository>')
    with Upstream(source or pin['upstream_repository'], pin['upstream_repository']) as upstream:
        current = pin['version']
        if upstream.releases.get(current) != pin['commit']:
            raise ValueError(f'pin commit {pin["commit"]} does not match upstream release '
                             f'{current} ({upstream.releases.get(current, "no such release")})')
        latest = max(upstream.releases, key=version_key)
        pinned = upstream.files(current)
        adaptations = {entry['path'] for entry in pin['local_adaptations']}
        changed = []
        if latest != current:
            newer = upstream.files(latest)
            for name in sorted(set(pinned) | set(newer)):
                if name not in pinned:
                    changed.append(f'A {name}')
                elif name not in newer:
                    changed.append(f'D {name}')
                elif pinned[name] != newer[name]:
                    changed.append(f'M {name}')
            changed.sort()
        return {'schema': 'skill-ownership-sync/v1', 'upstream': upstream.source,
                'current': current, 'commit': pin['commit'], 'latest': latest,
                'status': 'current' if latest == current else 'behind',
                'changed': changed, 'drift': drift(repository, pinned, adaptations),
                'local_adaptations': sorted(adaptations)}


def exit_code(result: dict) -> int:
    if result['drift']:
        return EXIT_DRIFT
    return EXIT_BEHIND if result['status'] == 'behind' else 0


def render(result: dict) -> str:
    lines = [f'carried release: {result["current"]} ({result["commit"]})',
             f'latest release:  {result["latest"]}',
             f'status:          {result["status"]}']
    if result['changed']:
        lines.append(f'changed between {result["current"]} and {result["latest"]}:')
        lines.extend(f'  {change}' for change in result['changed'])
    if result['local_adaptations']:
        lines.append('declared local adaptations (preserved by sync):')
        lines.extend(f'  {name}' for name in result['local_adaptations'])
    if result['drift']:
        lines.append('undeclared drift from the pinned release (declare it in the pin or '
                     'restore the file):')
        lines.extend(f'  {name}' for name in result['drift'])
    elif result['status'] == 'current':
        lines.append('clean: the carried copy matches its pinned release')
    return '\n'.join(lines) + '\n'


def _snapshot(repository: Path) -> tuple[dict[str, tuple[bytes, int]], bytes | None]:
    """The carried files with their modes, and the pin bytes, before an apply writes."""
    directory = safe_destination(repository, CARRIED)
    files = {name: (content, (directory / name).stat().st_mode & 0o777)
             for name, content in carried_files(repository).items()}
    pin = safe_destination(repository, versioning.PIN_RELATIVE)
    return files, (pin.read_bytes() if pin.is_file() else None)


def _restore(repository: Path, snapshot: tuple[dict[str, tuple[bytes, int]], bytes | None]) -> None:
    """Put back every carried file and the pin that differ from the snapshot."""
    files, pin_bytes = snapshot
    directory = safe_destination(repository, CARRIED)
    current = carried_files(repository)
    for name in current:
        if name not in files:
            path = directory / name
            with destination_parent(repository, path.relative_to(repository)) as parent:
                os.unlink(path.name, dir_fd=parent)
    for name, (content, mode) in files.items():
        if current.get(name) != content:
            replace_file(repository, directory / name, content, mode)
    if directory.is_dir():
        for parent in sorted((p for p in directory.rglob('*') if p.is_dir()), reverse=True):
            if not any(parent.iterdir()):
                with destination_parent(repository, parent.relative_to(repository)) as fd:
                    os.rmdir(parent.name, dir_fd=fd)
    pin = safe_destination(repository, versioning.PIN_RELATIVE)
    if pin_bytes is None and pin.is_file():
        with destination_parent(repository, pin.relative_to(repository)) as parent:
            os.unlink(pin.name, dir_fd=parent)
    elif pin_bytes is not None and (not pin.is_file() or pin.read_bytes() != pin_bytes):
        replace_file(repository, pin, pin_bytes, 0o644)


def apply(repository: Path, source: str | None = None, to: str | None = None,
          repository_url: str | None = None) -> dict:
    """Apply a release, or leave the carried copy and pin as they were if any step fails.

    Local adaptation: upstream writes the carried files before the pin, so a failure in
    between left a carried copy that no longer matched its pin.
    """
    repository = Path(repository)
    snapshot = _snapshot(repository)
    try:
        return _apply_release(repository, source, to, repository_url)
    except BaseException:
        _restore(repository, snapshot)
        raise


def _apply_release(repository: Path, source: str | None = None, to: str | None = None,
                   repository_url: str | None = None) -> dict:
    """Replace the carried copy with a release and update the pin in the same change."""
    repository = Path(repository)
    pin = _load(repository)
    if pin is None and not source:
        raise ValueError('first adoption needs --upstream <repository>')
    canonical = pin['upstream_repository'] if pin else repository_url or source
    versioning.validate_repository_url(canonical)
    if source and source.startswith(('https:', 'http:')):
        versioning.validate_repository_url(source)
    with Upstream(source or canonical, canonical) as upstream:
        target = to or max(upstream.releases, key=version_key)
        if target not in upstream.releases:
            raise ValueError(f'no release {target} at {upstream.source}')
        adaptations: set[str] = set()
        if pin is not None:
            if version_key(target) < version_key(pin['version']):
                raise ValueError(f'refusing a downgrade from {pin["version"]} to {target}')
            if upstream.releases.get(pin['version']) != pin['commit']:
                raise ValueError(f'pin commit {pin["commit"]} does not match upstream release '
                                 f'{pin["version"]}')
            adaptations = {entry['path'] for entry in pin['local_adaptations']}
            undeclared = drift(repository, upstream.files(pin['version']), adaptations)
            if undeclared:
                raise ValueError('refusing to overwrite undeclared local changes: '
                                 + ', '.join(undeclared))
            if target == pin['version']:
                return {'from': pin['version'], 'to': target, 'changed': [],
                        'preserved': sorted(adaptations)}
        elif carried_files(repository):
            raise ValueError(f'{CARRIED} exists without a pin; remove it or add a pin first')
        release = upstream.files(target)
        directory = safe_destination(repository, CARRIED)
        before = carried_files(repository)
        for name in release:
            safe_destination(directory, name)
        for name in before:
            if name not in adaptations and name not in release:
                path = directory / name
                with destination_parent(repository, path.relative_to(repository)) as parent:
                    os.unlink(path.name, dir_fd=parent)
        changed = sorted(name for name in set(before) | set(release)
                         if name not in adaptations
                         and before.get(name) != (release[name][0] if name in release else None))
        for name, (content, executable) in release.items():
            if name in adaptations and name in before:
                continue
            path = directory / name
            replace_file(repository, path, content, 0o755 if executable else 0o644)
        for parent in sorted((p for p in directory.rglob('*') if p.is_dir()), reverse=True):
            if not any(parent.iterdir()):
                with destination_parent(repository, parent.relative_to(repository)) as fd:
                    os.rmdir(parent.name, dir_fd=fd)
        if 'SKILL.md' in adaptations:
            with tempfile.TemporaryDirectory() as stage:
                adapted = Path(stage) / 'SKILL.md'
                adapted.write_bytes(before['SKILL.md'])
                versioning.set_version(adapted, target)
                replace_file(repository, directory / 'SKILL.md', adapted.read_bytes(), 0o644)
        new_pin = {'schema': versioning.PIN_SCHEMA,
                   'upstream_repository': (pin['upstream_repository'] if pin
                                           else repository_url or source),
                   'commit': upstream.releases[target], 'version': target,
                   'local_adaptations': pin['local_adaptations'] if pin else []}
        pin_path = safe_destination(repository, versioning.PIN_RELATIVE)
        replace_file(repository, pin_path, (json.dumps(new_pin, indent=2) + '\n').encode(), 0o644)
        return {'from': pin['version'] if pin else None, 'to': target, 'changed': changed,
                'preserved': sorted(adaptations & set(before))}
