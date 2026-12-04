"""Seal the source disclosure secret to a reviewed GitHub destination public key."""
import base64
import json
import os
from pathlib import Path
import re
import sys


def seal(raw, key, request_id, run_id):
    from nacl.public import PublicKey, SealedBox
    if (not re.fullmatch('[a-f0-9]{32}', request_id) or not re.fullmatch('[0-9]+', str(run_id))
            or len(raw.encode()) > 48 * 1024):
        raise ValueError('invalid transfer context')
    value = json.loads(raw)
    if not isinstance(value, list) or not value:
        raise ValueError('missing approved fingerprints')
    for row in value:
        if (not isinstance(row, dict) or set(row) != {'length', 'sha256'}
                or type(row['length']) is not int or not 3 <= row['length'] <= 128
                or not isinstance(row['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', row['sha256'])):
            raise ValueError('invalid fingerprint format')
    public = PublicKey(base64.b64decode(key['key'], validate=True))
    encrypted = SealedBox(public).encrypt(raw.encode())
    return {'schema':'disclosure-transfer/v1','source':'orenlion1/investigation-skills',
            'destination':'orenlion1/skill-sync','secret':'DISCLOSURE_PRIVATE_FINGERPRINTS',
            'key_id':key['key_id'],'request_id':request_id,'run_id':str(run_id),
            'encrypted_value':base64.b64encode(encrypted).decode()}


def main():
    try:
        receipt = seal(os.environ.pop('FINGERPRINTS'),
                       {'key':base64.b64encode(bytes(json.loads(os.environ['DESTINATION_KEY_BYTES']))).decode(),
                        'key_id':os.environ['DESTINATION_KEY_ID']},
                       os.environ['REQUEST_ID'], os.environ['GITHUB_RUN_ID'])
        directory = Path(os.environ['RUNNER_TEMP']) / 'disclosure-transfer'
        directory.mkdir(mode=0o700)
        descriptor = os.open(directory / 'transfer.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor,'w') as handle:
            json.dump(receipt,handle)
        print('Sealed destination-bound transfer prepared; no plaintext was written or logged.')
        return 0
    except Exception:
        print('Disclosure sealing failed; sensitive diagnostics suppressed.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
