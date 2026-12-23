#!/usr/bin/env python3
"""Scan PR, issue, comment, review and release text. Never print matched values."""

import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys


SCANNER = runpy.run_path(str(Path(__file__).resolve().parent / 'scan-institutional-data.py'))
PRIVATE = SCANNER['PRIVATE_FINGERPRINTS']
# Scanning a stranger's text would let them test guesses against the private fingerprints.
TRUSTED = {'OWNER', 'MEMBER', 'COLLABORATOR'}
# Claude Code's standard pull request footer links; no other URL on these hosts is approved.
FOOTER = re.compile(r'https:' r'//claude\.(?:com/claude-code|ai/code/session_[A-Za-z0-9]{1,64})(?![\w/?#%.-])')


def item(kind, value):
    text = '\n'.join(value.get(key) or '' for key in ('title', 'name', 'body')).strip()
    return (kind, value.get('html_url') or '', text) if text else None


def from_event(event):
    kind = next((key for key in ('comment', 'pull_request', 'issue') if key in event), None)
    if kind is None:
        raise ValueError('unsupported event')
    value = event[kind]
    if value.get('author_association') not in TRUSTED:
        return []
    return [found for found in [item(kind, value)] if found]


def api(path):
    environment = {key: value for key, value in os.environ.items() if key != PRIVATE}
    output = subprocess.check_output(['gh', 'api', '--paginate', '--slurp', path],
                                     text=True, env=environment, stderr=subprocess.DEVNULL)
    return [value for page in json.loads(output) for value in page]


def from_repository(repository, since=None):
    base = f'repos/{repository}'
    recent = f'&since={since}' if since else ''
    issues = api(f'{base}/issues?state=all&per_page=100{recent}')
    sources = [('issue or pull request', issues),
               ('comment', api(f'{base}/issues/comments?per_page=100{recent}')),
               ('review comment', api(f'{base}/pulls/comments?per_page=100{recent}'))]
    for value in issues:
        if 'pull_request' in value:
            sources.append(('review', api(f"{base}/pulls/{int(value['number'])}/reviews?per_page=100")))
    found = [item(kind, value) for kind, values in sources for value in values
             if value.get('author_association') in TRUSTED]
    # Only people with write access can publish a release.
    found += [item('release', value) for value in api(f'{base}/releases?per_page=100')]
    return [value for value in found if value]


def has_secret(text):
    environment = {key: value for key, value in os.environ.items()
                   if key not in (PRIVATE, 'GITLEAKS_CONFIG', 'GITLEAKS_CONFIG_TOML')}
    result = subprocess.run(['gitleaks', 'stdin', '--redact=100', '--no-banner', '--ignore-gitleaks-allow',
                             '--exit-code', '3'], input=text, text=True, env=environment,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode not in (0, 3):
        raise ValueError('secret scan failed')
    return result.returncode == 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--event', type=Path, help='GitHub event payload to scan')
    source.add_argument('--repository', help='OWNER/REPO whose existing text to scan')
    parser.add_argument('--since', help='With --repository, only text updated since this ISO 8601 time')
    parser.add_argument('--show-locations', action='store_true',
                        help='Print links to blocked text. For local use only; Actions logs may be public')
    args = parser.parse_args()
    try:
        if args.show_locations and os.environ.get('GITHUB_ACTIONS'):
            raise ValueError('locations stay out of Actions logs')
        policy = SCANNER['load_policy'](SCANNER['DEFAULT_POLICY'], require_private=True)
        items = (from_event(json.loads(args.event.read_text(encoding='utf-8'))) if args.event
                 else from_repository(args.repository, args.since))
        blocked = [(kind, url) for kind, url, text in items
                   if SCANNER['content_rules'](FOOTER.sub('', text), policy) or has_secret(text)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError):
        print('GitHub text scan could not complete; details omitted.', file=sys.stderr)
        return 2
    if args.show_locations:
        for kind, url in blocked:
            print(f'{kind}: {url}')
    if blocked:
        print(f'GitHub text scan blocked {len(blocked)} of {len(items)} items.')
        return 1
    print(f'GitHub text scan passed ({len(items)} items).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
