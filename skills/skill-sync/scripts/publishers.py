"""Resolve release identity independently of the Git transport used to fetch it."""
import re
from pathlib import Path
from urllib.parse import urlsplit

from catalog import VERSION, loads, require, upstream_url, version_key
from releases import read_process

COMMIT = re.compile(r'[0-9a-f]{40}')
GITHUB = 'https://github.com/'
GITHUB_REPO = re.compile(r'[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+')
# Tag-triggered runs that must succeed on the exact release commit before adoption.
VERIFY_RELEASE = {'orenlion1/skill-sync': ('release.yml',),
                  'orenlion1/skill-ownership': ('release.yml', 'security.yml'),
                  'orenlion1/workflow-skills': ('release.yml', 'security.yml')}


def canonical_url(value):
    url = upstream_url(value)
    parsed = urlsplit(url)
    if parsed.hostname.rstrip('.') in ('github.com', 'www.github.com', 'ssh.github.com'):
        repository = parsed.path.removeprefix('/')
        require(parsed.netloc.lower() == 'github.com' and GITHUB_REPO.fullmatch(repository)
                and repository.rsplit('/', 1)[1] not in ('.', '..'), 'invalid GitHub publisher URL')
        return GITHUB + repository.lower()
    return url


def source_identity(source, publisher):
    """Accept explicit HTTPS, GitHub SSH, and deliberately selected local mirrors."""
    canonical = canonical_url(publisher) if publisher else None
    require(source and not source.startswith('-') and not any(ord(c) < 32 for c in source),
            'invalid Git upstream')
    if source.startswith('https://'):
        inferred = canonical_url(source)
        protocol = 'https'
        if inferred.startswith(GITHUB):
            source = inferred
    else:
        for prefix in ('git@github.com:', 'ssh://git@github.com/', 'ssh://git@ssh.github.com:443/'):
            if source.startswith(prefix):
                inferred = canonical_url(GITHUB + source.removeprefix(prefix))
                source = prefix + inferred.removeprefix(GITHUB) + '.git'
                protocol = 'ssh'
                break
        else:
            require(Path(source).is_dir() and canonical is not None,
                    'use HTTPS, GitHub SSH, or a local Git mirror with --upstream-url')
            return str(Path(source).resolve()), 'file', canonical
    require(canonical is None or canonical == inferred, 'Git transport differs from canonical publisher')
    return source, protocol, inferred


def github_get(endpoint, *, paginate=False):
    options = ['--paginate', '--slurp'] if paginate else []
    return loads(read_process(['gh', 'api', '--hostname', 'github.com', '--method', 'GET',
                               *options, endpoint]))


def published_release(entry):
    return (isinstance(entry, dict) and isinstance(entry.get('tag_name'), str)
            and VERSION.fullmatch(entry['tag_name']) and entry.get('draft') is False
            and entry.get('prerelease') is False and isinstance(entry.get('published_at'), str)
            and bool(entry['published_at']))


def tag_commit(endpoint, version):
    reference = 'refs/tags/' + version
    result = github_get(endpoint + '/git/ref/tags/' + version)
    require(result['ref'] == reference, 'canonical Git tag reference differs from release')
    obj = result['object']
    for _ in range(8):
        require(isinstance(obj, dict) and isinstance(obj.get('sha'), str) and COMMIT.fullmatch(obj['sha']),
                'invalid canonical Git object')
        if obj.get('type') == 'commit':
            return obj['sha']
        require(obj.get('type') == 'tag', 'canonical release tag does not refer to a commit')
        tag = github_get(endpoint + '/git/tags/' + obj['sha'])
        require(tag['sha'] == obj['sha'], 'canonical annotated tag object differs from reference')
        obj = tag['object']
    raise ValueError('canonical release tag nesting exceeds limit')


def verify_publisher_workflow(repository, endpoint, version, commit):
    for workflow in VERIFY_RELEASE.get(repository, ()):
        result = github_get(endpoint + '/actions/workflows/' + workflow + '/runs?per_page=100'
                            '&event=push&status=success&branch=' + version + '&head_sha=' + commit)
        require(any(run.get('event') == 'push' and run.get('head_branch') == version
                    and run.get('head_sha') == commit and run.get('conclusion') == 'success'
                    and (run.get('head_repository') or {}).get('full_name', '').lower() == repository
                    for run in result['workflow_runs']),
                'canonical release verification has no successful exact-tag run: ' + workflow)


def resolve_release(publisher, version, expected):
    """Return the eligible version, exact commit and authoritative latest where available."""
    if version:
        version_key(version)
    require(expected is None or COMMIT.fullmatch(expected), 'expected a full lowercase --expect-commit SHA')
    if not publisher.startswith(GITHUB):
        require(version and expected, 'non-GitHub publishers require explicit --to and trusted --expect-commit')
        return version, expected, None
    repository = publisher.removeprefix(GITHUB)
    endpoint = 'repos/' + repository
    identity = github_get(endpoint)
    require(identity['full_name'].lower() == repository, 'canonical GitHub repository identity differs')
    pages = github_get(endpoint + '/releases?per_page=100', paginate=True)
    require(isinstance(pages, list) and all(isinstance(page, list) for page in pages),
            'invalid canonical GitHub release listing')
    versions = {entry['tag_name'] for page in pages for entry in page if published_release(entry)}
    require(versions, 'canonical publisher has no published stable releases')
    latest = max(versions, key=version_key)
    version = version or latest
    require(version in versions, 'canonical publisher has no published stable release for ' + version)
    commit = tag_commit(endpoint, version)
    require(expected is None or expected == commit, 'canonical release differs from --expect-commit')
    verify_publisher_workflow(repository, endpoint, version, commit)
    return version, commit, latest
