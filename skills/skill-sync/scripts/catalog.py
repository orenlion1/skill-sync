"""Validated catalog snapshots and reproducible exports. No third-party dependencies."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
import unicodedata
from urllib.parse import urlsplit

NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
VERSION = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z')
LINK = re.compile(r'\]\(([^)\s]+)\)')
# Separate from the catalog, whose strict v1 schema older receivers would reject if it gained a key.
RENAMES_FILE = 'skill-sync-renames.json'
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 80 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def loads(content):
    return json.loads(content, object_pairs_hook=unique_object)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def relative(value):
    require(isinstance(value, str) and value and '\\' not in value,
            'expected a normalized relative path')
    p = PurePosixPath(value)
    require(not p.is_absolute() and str(p) == value and '..' not in p.parts
            and not any(ord(c) < 32 for c in value), 'unsafe path: ' + value)
    return value


def name(value):
    require(isinstance(value, str) and NAME.fullmatch(value), 'invalid catalog or package name')
    return value


def version_key(value):
    require(isinstance(value, str) and VERSION.fullmatch(value), 'expected stable unprefixed SemVer')
    return tuple(map(int, value.split('.')))


def upstream_url(value):
    parsed = urlsplit(value or '')
    require(parsed.scheme == 'https' and parsed.hostname and parsed.path.strip('/')
            and not parsed.username and not parsed.password and not parsed.query
            and not parsed.fragment and not re.search(r'\s', value), 'expected canonical HTTPS upstream URL')
    return value.rstrip('/').removesuffix('.git')


def entry(content, mode=0o644):
    return {'sha256': hashlib.sha256(content).hexdigest(), 'mode': mode}


def read_tree(root):
    """Only explicit catalog paths; never traverse private host files or ignored caches."""
    root = Path(root)
    result = {}
    for filename in ('skill-sync-catalog.json', 'VERSION', 'LICENSE'):
        p = root / filename
        require(p.is_file() and not p.is_symlink(), 'missing or unsafe source file: ' + filename)
        result[filename] = (p.read_bytes(), 0o644)
    renames = root / RENAMES_FILE
    if os.path.lexists(renames):
        require(renames.is_file() and not renames.is_symlink(), 'unsafe source file: ' + RENAMES_FILE)
        result[RENAMES_FILE] = (renames.read_bytes(), 0o644)
    catalog = loads(result['skill-sync-catalog.json'][0])
    require(isinstance(catalog, dict) and isinstance(catalog.get('packages'), dict), 'invalid catalog')
    for package in catalog['packages']:
        name(package)
        directory = root / 'skills' / package
        require(not (root / 'skills').is_symlink() and directory.is_dir()
                and not directory.is_symlink(), 'missing or unsafe package: ' + package)
        for parent, dirs, files in os.walk(directory, followlinks=False):
            dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git', '.codegraph')]
            for item in dirs + files:
                p = Path(parent) / item
                require(not p.is_symlink(), 'source symlink: ' + str(p.relative_to(root)))
            for filename in files:
                if filename.endswith(('.pyc', '.pyo')):
                    continue
                p = Path(parent) / filename
                require(p.is_file() and p.stat().st_size <= MAX_FILE, 'invalid source file')
                result[p.relative_to(root).as_posix()] = (p.read_bytes(), 0o755 if p.stat().st_mode & 0o111 else 0o644)
    require(sum(len(v[0]) for v in result.values()) <= MAX_TOTAL, 'catalog exceeds size limit')
    return result


def read_renames(tree, packages):
    """Map each retired package name straight to its current name; a retired name is never reused."""
    if RENAMES_FILE not in tree:
        return {}
    document = loads(tree[RENAMES_FILE][0])
    require(isinstance(document, dict) and set(document) == {'schema', 'renames'}
            and document['schema'] == 'skill-sync-renames/v1'
            and isinstance(document['renames'], dict), 'invalid renames schema')
    for old, new in document['renames'].items():
        require(name(old) not in packages, 'renamed package still published: ' + old)
        require(name(new) in packages, 'rename target is not a published package: ' + new)
    return document['renames']


def snapshot(tree):
    """Validate dependencies separately from optional integration/documentation links."""
    catalog = loads(tree['skill-sync-catalog.json'][0])
    require(isinstance(catalog, dict) and set(catalog) == {'schema', 'id', 'roots', 'packages'}
            and catalog['schema'] == 'skill-sync-catalog/v1', 'invalid catalog schema')
    name(catalog['id'])
    packages = catalog['packages']
    require(isinstance(packages, dict) and packages, 'empty package catalog')
    require(isinstance(catalog['roots'], list) and catalog['roots']
            and len(set(catalog['roots'])) == len(catalog['roots'])
            and set(catalog['roots']) <= set(packages), 'invalid catalog roots')
    version = tree['VERSION'][0].decode().strip()
    version_key(version)
    require(tree['VERSION'][0] == (version + '\n').encode(), 'noncanonical VERSION')
    manifest = {'schema': 'skill-sync-manifest/v1', 'id': catalog['id'],
                'version': version, 'roots': catalog['roots'], 'packages': {},
                'renames': read_renames(tree, packages)}
    for package, spec in sorted(packages.items()):
        name(package)
        require(isinstance(spec, dict) and {'dependencies', 'host_files'} <= set(spec)
                and set(spec) <= {'dependencies', 'host_files', 'integrations'}, 'invalid package specification')
        dependencies = spec['dependencies']
        integrations = spec.get('integrations', [])
        for values in (dependencies, integrations, spec['host_files']):
            require(isinstance(values, list) and all(isinstance(v, str) for v in values)
                    and len(set(values)) == len(values), 'invalid package requirements')
        require(set(dependencies) <= set(packages) and package not in dependencies,
                'missing or self dependency: ' + package)
        require(not set(dependencies) & set(integrations), 'dependency is also optional: ' + package)
        for value in integrations:
            name(value)
        for value in spec['host_files']:
            relative(value)
        prefix = 'skills/' + package + '/'
        files = {p: entry(*value) for p, value in sorted(tree.items()) if p.startswith(prefix)
                 and '__pycache__' not in PurePosixPath(p).parts and not p.endswith(('.pyc', '.pyo'))}
        folded = [unicodedata.normalize('NFC', p).casefold() for p in files]
        require(len(set(folded)) == len(folded), 'case or Unicode collision in package: ' + package)
        require(prefix + 'SKILL.md' in files, 'package lacks SKILL.md: ' + package)
        require(prefix + 'LICENSE' in files, 'package lacks carried license notice: ' + package)
        # Markdown references do not imply installation. Cross-package links must be classified.
        for path in files:
            if not path.endswith('.md'):
                continue
            for link in LINK.findall(tree[path][0].decode()):
                target = link.split('#')[0]
                if not target or urlsplit(target).scheme:
                    continue
                parts = []
                for part in (PurePosixPath(path).parent / target).parts:
                    if part == '..':
                        require(bool(parts), 'link escapes source tree: ' + path)
                        parts.pop()
                    elif part != '.':
                        parts.append(part)
                resolved = '/'.join(parts)
                if len(parts) >= 2 and parts[0] == 'skills' and parts[1] != package:
                    require(parts[1] in dependencies + integrations,
                            'unclassified sibling link: ' + path + ' -> ' + target)
                    if parts[1] in dependencies:
                        require(resolved in tree, 'missing required dependency file: ' + path + ' -> ' + target)
                elif not resolved.startswith(prefix):
                    require(resolved in spec['host_files'], 'undeclared host link: ' + path + ' -> ' + target)
                else:
                    require(resolved in tree, 'missing package reference: ' + path + ' -> ' + target)
        manifest['packages'][package] = {**spec, 'integrations': integrations, 'files': files}
    return manifest


def closure(manifest, roots):
    found = set()
    def visit(package):
        require(package in manifest['packages'], 'unknown package: ' + package)
        if package in found:
            return
        found.add(package)
        for dependency in manifest['packages'][package]['dependencies']:
            visit(dependency)
    for root in roots:
        visit(root)
    return sorted(found)


def selected_files(manifest, packages, tree, url):
    """Carry maintained source bytes exactly; optional documentation is never an install edge."""
    return {path: tree[path] for package in packages
            for path in manifest['packages'][package]['files']}


def export(tree, output):
    manifest = snapshot(tree)
    output = Path(output)
    require(not output.exists(), 'export destination already exists')
    payload = {'manifest.json': (encoded(manifest), 0o644), 'LICENSE': tree['LICENSE']}
    for package in manifest['packages'].values():
        for path in package['files']:
            payload[path] = tree[path]
    data = io.BytesIO()
    with gzip.GzipFile(fileobj=data, mode='wb', filename='', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as archive:
            for path, (content, mode) in sorted(payload.items()):
                item = tarfile.TarInfo(path)
                item.size, item.mode, item.mtime = len(content), mode, 0
                archive.addfile(item, io.BytesIO(content))
    filename = manifest['id'] + '-' + manifest['version'] + '.tar.gz'
    output.mkdir(parents=True)
    (output / filename).write_bytes(data.getvalue())
    (output / 'manifest.json').write_bytes(encoded(manifest))
    (output / 'SHA256SUMS').write_text(hashlib.sha256(data.getvalue()).hexdigest() + '  ' + filename + '\n')
    return {'archive': str(output / filename), 'packages': sorted(manifest['packages']), 'version': manifest['version']}
