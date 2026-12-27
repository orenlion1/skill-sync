"""Read stable release tags into memory without executing upstream code."""
import io
import os
from pathlib import Path
import selectors
import subprocess
import tarfile
import tempfile
import time

from catalog import MAX_FILE, MAX_TOTAL, RENAMES_FILE, VERSION, relative, require, snapshot

TIMEOUT = 120


def read_process(command, *, cwd=None, binary=False, env=None):
    """Bound command output and runtime without exposing transport credentials."""
    deadline = time.monotonic() + TIMEOUT
    output = bytearray()
    tool = 'Git' if command[0] == 'git' else 'GitHub CLI'
    with subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process, selectors.DefaultSelector() as selector:
        try:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(tool + ' operation timed out')
                if not selector.select(remaining):
                    raise TimeoutError(tool + ' operation timed out')
                chunk = os.read(process.stdout.fileno(), min(65536, MAX_TOTAL - len(output) + 1))
                if not chunk:
                    break
                require(len(output) + len(chunk) <= MAX_TOTAL, tool + ' output exceeds size limit')
                output.extend(chunk)
            try:
                status = process.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                raise TimeoutError(tool + ' operation timed out') from None
            require(status == 0, tool + ' operation failed; check upstream access and release availability')
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
    return bytes(output) if binary else output.decode().strip()


def git(*args, cwd=None, binary=False, protocol=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        env.pop(key, None)
    if protocol:
        env['GIT_ALLOW_PROTOCOL'] = protocol
    return read_process(['git', *args], cwd=cwd, binary=binary, env=env)


def read_committed_tree(root, commit):
    # git archive fails on a missing path, so request the optional file only when it exists.
    optional = git('ls-tree', '--name-only', commit, '--', RENAMES_FILE, cwd=root).split()
    payload = git('--no-replace-objects', 'archive', '--format=tar', commit, 'VERSION', 'LICENSE',
                  'skill-sync-catalog.json', 'skills', *optional, cwd=root, binary=True)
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
    return tree


class Releases:
    def __init__(self, source, protocol):
        self.source = source
        self.protocol = protocol
        self.tags = {}
        peeled = {}
        with tempfile.TemporaryDirectory(prefix='skill-sync-refs-') as directory:
            refs = git('ls-remote', '--tags', '--', source, cwd=directory, protocol=protocol)
        for line in refs.splitlines():
            sha, ref = line.split('\t')
            tag = ref.removeprefix('refs/tags/')
            if tag.endswith('^{}'):
                peeled[tag[:-3]] = sha
            elif VERSION.fullmatch(tag):
                self.tags[tag] = sha
        self.tags.update({k: v for k, v in peeled.items() if k in self.tags})
        require(bool(self.tags), 'upstream has no stable release tags')

    def read(self, version):
        require(version in self.tags, 'upstream release is missing: ' + version)
        with tempfile.TemporaryDirectory(prefix='skill-sync-release-') as directory:
            git('init', '--quiet', '--bare', directory)
            git('fetch', '--quiet', '--depth=1', '--', self.source,
                'refs/tags/' + version, cwd=directory, protocol=self.protocol)
            commit = git('rev-parse', 'FETCH_HEAD^{commit}', cwd=directory)
            require(commit == self.tags[version], 'release changed during fetch')
            tree = read_committed_tree(directory, commit)
        manifest = snapshot(tree)
        require(manifest['version'] == version, 'release tag differs from VERSION')
        return commit, manifest, tree
