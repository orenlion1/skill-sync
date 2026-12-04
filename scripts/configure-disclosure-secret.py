#!/usr/bin/env python3
"""Configure skill-sync's required GitHub Actions disclosure secret safely.

Run in the IDE terminal:
    python3 scripts/configure-disclosure-secret.py
Or select an existing approved owner-only JSON file outside the checkout:
    python3 scripts/configure-disclosure-secret.py --file /absolute/private/fingerprints.json

Input is a nonempty JSON array of {"length": integer, "sha256": lowercase digest}.
Use the existing approved fingerprints. GitHub cannot return another repo's secret value.
Never paste the value into this script, a source file, a command argument or chat.
The default checks ~/.config/disclosure/private-fingerprints.json, then the existing
DISCLOSURE_PRIVATE_FINGERPRINTS environment variable, then prompts without echo.
No input value is logged or written to disk. --validate-only makes no GitHub request.
"""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

REPOSITORY = 'orenlion1/skill-sync'
SECRET = 'DISCLOSURE_PRIVATE_FINGERPRINTS'
ROOT = Path(__file__).resolve().parents[1]


def validate(raw):
    try:
        value = json.loads(raw)
        if not isinstance(value, list) or not value:
            raise ValueError()
        for row in value:
            if (not isinstance(row, dict) or set(row) != {'length', 'sha256'}
                    or type(row['length']) is not int or not 3 <= row['length'] <= 128
                    or not isinstance(row['sha256'], str)
                    or not re.fullmatch('[a-f0-9]{64}', row['sha256'])):
                raise ValueError()
        return json.dumps(value, separators=(',', ':'))
    except (ValueError, TypeError):
        raise ValueError('Invalid fingerprint JSON; input was not printed or uploaded.') from None


def read_private(path):
    path = Path(path).expanduser()
    if (path.is_symlink() or not path.is_file() or path.resolve().is_relative_to(ROOT)
            or path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO)
            or path.stat().st_size > 48 * 1024):
        raise ValueError('Input must be an owner-only regular file outside this checkout, under 48 KiB.')
    return path.read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--file', type=Path)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    try:
        default = Path.home() / '.config/disclosure/private-fingerprints.json'
        if args.file:
            raw = read_private(args.file)
        elif default.is_file():
            raw = read_private(default)
        elif os.environ.get(SECRET):
            raw = os.environ[SECRET]
        else:
            if not sys.stdin.isatty():
                raise ValueError('Run in an interactive terminal for hidden input, or use --file.')
            raw = getpass.getpass('Approved fingerprint JSON (hidden): ')
        payload = validate(raw)
        if args.validate_only:
            print('Fingerprint format is valid. No GitHub request was made.')
            return 0
        subprocess.run(['gh', 'auth', 'status'], check=True, capture_output=True)
        result = subprocess.run(['gh', 'secret', 'set', SECRET, '--repo', REPOSITORY],
                                input=payload, text=True, capture_output=True)
        if result.returncode:
            raise ValueError('GitHub rejected the update; check gh authentication and repository secret permissions.')
        result = subprocess.run(['gh', 'secret', 'list', '--repo', REPOSITORY, '--json', 'name,updatedAt'],
                                check=True, capture_output=True, text=True)
        rows = json.loads(result.stdout)
        if not any(row.get('name') == SECRET for row in rows):
            raise ValueError('Secret update could not be verified by metadata read-back.')
        print('Configured ' + SECRET + ' for ' + REPOSITORY + '; metadata read-back succeeded.')
        print('The value was not logged or saved locally. Rerun any previously failed security workflow.')
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        message = str(error) if isinstance(error, ValueError) else 'Setup failed; verify GitHub CLI availability and permissions.'
        print(message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
