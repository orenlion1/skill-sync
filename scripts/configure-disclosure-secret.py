#!/usr/bin/env python3
"""Transfer the approved disclosure secret from investigation-skills to skill-sync.

Option 3, without a new token or a local plaintext copy:
    python3 scripts/configure-disclosure-secret.py --prepare-transfer /path/to/investigation-skills
    # Review and merge the prepared source workflow through its protected PR.
    python3 scripts/configure-disclosure-secret.py --transfer

With no flags, --transfer is the default. The source workflow seals the fingerprint to
skill-sync's reviewed GitHub environment public key. This client receives only ciphertext and submits
it using the existing local gh login. No token is uploaded to Actions. The source main
workflow and destination key must match exactly before dispatch or destination writes.

For a local approved value instead, use --local or --file /absolute/private/fingerprints.json.
Local input is never printed or saved; --validate-only makes no GitHub request.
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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--transfer', action='store_true')
    modes.add_argument('--prepare-transfer', type=Path, metavar='SOURCE_CHECKOUT')
    modes.add_argument('--local', action='store_true')
    parser.add_argument('--resume-request')
    parser.add_argument('--source-commit')
    parser.add_argument('--file', type=Path)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    try:
        from disclosure_transfer import ENVIRONMENT, prepare, transfer, verify_destination
        local = args.local or args.file is not None or args.validate_only
        if (args.transfer or args.prepare_transfer) and local:
            raise ValueError('Transfer modes cannot be combined with local fingerprint inputs.')
        if args.prepare_transfer:
            prepare(args.prepare_transfer)
            return 0
        if not local:
            transfer(args.resume_request, args.source_commit)
            return 0
        if args.resume_request or args.source_commit:
            raise ValueError('Resume arguments are only for GitHub-side transfer.')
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
        verify_destination()
        result = subprocess.run(['gh', 'secret', 'set', SECRET, '--repo', REPOSITORY, '--env', ENVIRONMENT],
                                input=payload, text=True, capture_output=True)
        if result.returncode:
            raise ValueError('GitHub rejected the update; check gh authentication and repository secret permissions.')
        result = subprocess.run(['gh', 'secret', 'list', '--repo', REPOSITORY, '--env', ENVIRONMENT, '--json', 'name,updatedAt'],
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
