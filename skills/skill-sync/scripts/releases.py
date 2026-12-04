"""Read stable release tags into memory without executing upstream code."""
import io
import os
from pathlib import Path
import selectors
import subprocess
import tarfile
import tempfile
import time

from catalog import MAX_FILE, MAX_TOTAL, VERSION, relative, require, snapshot, version_key

TIMEOUT = 120


def git(*args, cwd=None, binary=False):
    """Bound stdout while reading, discard private stderr, and reap on every exit path."""
    deadline = time.monotonic() + TIMEOUT
    output = bytearray()
    with subprocess.Popen(['git', *args], cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process, selectors.DefaultSelector() as selector:
        try:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Git operation timed out')
                if not selector.select(remaining):
                    raise TimeoutError('Git operation timed out')
                chunk = os.read(process.stdout.fileno(), min(65536, MAX_TOTAL - len(output) + 1))
                if not chunk:
                    break
                require(len(output) + len(chunk) <= MAX_TOTAL, 'Git output exceeds size limit')
                output.extend(chunk)
            try:
                status = process.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                raise TimeoutError('Git operation timed out') from None
            require(status == 0, 'Git operation failed; check upstream access and release availability')
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
    return bytes(output) if binary else output.decode().strip()


class Releases:
    def __init__(self, source):
        require(isinstance(source, str) and source and not source.startswith('-'), 'invalid upstream')
        self.source = source
        self.tags = {}
        peeled = {}
        for line in git('ls-remote', '--tags', '--', source).splitlines():
            sha, ref = line.split('\t')
            tag = ref.removeprefix('refs/tags/')
            if tag.endswith('^{}'):
                peeled[tag[:-3]] = sha
            elif VERSION.fullmatch(tag):
                self.tags[tag] = sha
        self.tags.update({k: v for k, v in peeled.items() if k in self.tags})
        require(bool(self.tags), 'upstream has no stable release tags')
        self.latest = max(self.tags, key=version_key)

    def read(self, version):
        require(version in self.tags, 'upstream release is missing: ' + version)
        with tempfile.TemporaryDirectory(prefix='skill-sync-release-') as directory:
            git('init', '--quiet', '--bare', directory)
            git('fetch', '--quiet', '--depth=1', '--', self.source,
                'refs/tags/' + version, cwd=directory)
            commit = git('rev-parse', 'FETCH_HEAD^{commit}', cwd=directory)
            require(commit == self.tags[version], 'release changed during fetch')
            payload = git('archive', '--format=tar', commit, 'VERSION', 'LICENSE',
                          'skill-sync-catalog.json', 'skills', cwd=directory, binary=True)
        require(len(payload) <= MAX_TOTAL, 'release archive exceeds size limit')
        tree = {}
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:') as archive:
            for item in archive:
                if item.isdir():
                    continue
                relative(item.name)
                require(item.isfile() and item.size <= MAX_FILE, 'unsafe release member: ' + item.name)
                require(item.name not in tree, 'duplicate release member')
                tree[item.name] = (archive.extractfile(item).read(), 0o755 if item.mode & 0o111 else 0o644)
        manifest = snapshot(tree)
        require(manifest['version'] == version, 'release tag differs from VERSION')
        return commit, manifest, tree
