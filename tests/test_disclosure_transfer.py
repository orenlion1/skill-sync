"""Secret transfer uses a reviewed destination key and only retrieves sealed ciphertext."""
import base64
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('disclosure_transfer', ROOT / 'scripts/disclosure_transfer.py')
transfer = importlib.util.module_from_spec(SPEC)


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SPEC.loader.exec_module(transfer)

    def key(self):
        return {'key_id': '123456789', 'key': base64.b64encode(bytes(range(32))).decode()}

    def test_generated_workflow_binds_destination_and_has_no_checkout_or_write_token(self):
        workflow = transfer.workflow(self.key())
        self.assertIn("orenlion1/skill-sync", workflow)
        self.assertIn(json.dumps(list(base64.b64decode(self.key()['key']))), workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn('retention-days: 1', workflow)
        self.assertNotIn('actions/checkout', workflow)
        self.assertNotIn('gh auth token', workflow)
        self.assertNotIn('secrets.GITHUB_TOKEN', workflow)
        self.assertNotIn('contents: write', workflow)

    def test_generated_workflow_installs_exact_hash_pinned_requirements(self):
        workflow = transfer.workflow(self.key())
        _, rendered = workflow.split("-r /dev/stdin <<'TRANSFER_REQUIREMENTS'\n", 1)
        embedded, _ = rendered.split('          TRANSFER_REQUIREMENTS\n', 1)
        requirements = (ROOT / 'scripts/requirements-transfer.txt').read_text()
        lines = embedded.splitlines(keepends=True)
        self.assertEqual(''.join(line.removeprefix('          ') for line in lines),
                         requirements)
        self.assertTrue(all(line.rstrip('\n') == line.rstrip() for line in lines))
        self.assertIn('--index-url https://pypi.org/simple', requirements.splitlines())
        self.assertIn('--only-binary :all:', requirements.splitlines())
        self.assertIn('--require-hashes', requirements.splitlines())
        self.assertIn('--ignore-installed', workflow)

    def test_invalid_keys_fail_without_workflow(self):
        for key in ({'key_id':'1','key':'bad'}, {'key_id':'bad\nkey','key':self.key()['key']}):
            with self.assertRaises(ValueError):
                transfer.workflow(key)

    def test_destination_must_be_the_approved_private_repository(self):
        endpoint = 'repos/' + transfer.DESTINATION
        for metadata in ({'full_name': transfer.DESTINATION, 'private': False},
                         {'full_name': transfer.DESTINATION},
                         {'full_name': 'example/other', 'private': True}):
            with self.subTest(metadata=metadata), patch.object(transfer, 'api', return_value=metadata) as api:
                with self.assertRaisesRegex(ValueError, 'approved private destination'):
                    transfer.destination_key()
                api.assert_called_once_with(endpoint)

    def test_ciphertext_receipt_is_bound_to_run_request_and_destination(self):
        receipt = {'schema':'disclosure-transfer/v1','source':transfer.SOURCE,
                   'destination':transfer.DESTINATION,'secret':transfer.SECRET,
                   'key_id':self.key()['key_id'],'request_id':'a'*32,'run_id':'100',
                   'encrypted_value':base64.b64encode(b'x'*96).decode()}
        self.assertEqual(transfer.validate_receipt(receipt, self.key(), 'a'*32, 100),
                         {'key_id':self.key()['key_id'],'encrypted_value':receipt['encrypted_value']})
        for key, value in [('destination','example/wrong'),('run_id','101'),('request_id','b'*32),('encrypted_value','bad')]:
            changed = dict(receipt, **{key:value})
            with self.assertRaises(ValueError):
                transfer.validate_receipt(changed, self.key(), 'a'*32, 100)

    def test_archive_cannot_extract_paths_or_include_extra_files(self):
        for filename in ('../transfer.json','unexpected.json'):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream,'w') as archive:
                archive.writestr(filename,'{}')
            with self.assertRaises(ValueError):
                transfer.receipt_from_zip(stream.getvalue())

    def test_sealing_roundtrip_keeps_plaintext_out_of_receipt(self):
        from nacl.public import PrivateKey, SealedBox
        spec = importlib.util.spec_from_file_location('seal_disclosure', ROOT / 'scripts/seal_disclosure.py')
        seal = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(seal)
        private = PrivateKey.generate()
        key = {'key_id':'123456789','key':base64.b64encode(bytes(private.public_key)).decode()}
        secret = json.dumps([{'length':12,'sha256':'a'*64}])
        receipt = seal.seal(secret, key, 'a'*32, '100')
        self.assertNotIn(secret, json.dumps(receipt))
        plaintext = SealedBox(private).decrypt(base64.b64decode(receipt['encrypted_value'])).decode()
        self.assertEqual(json.loads(plaintext), json.loads(secret))

    def test_branch_workflow_cannot_be_dispatched(self):
        key = self.key()
        with patch.object(transfer,'api',side_effect=[{'default_branch':'main'},
                {'object':{'sha':'a'*40}}, {'content':base64.b64encode(b'unreviewed workflow').decode()}]):
            with self.assertRaises(ValueError):
                transfer.dispatch(key)


if __name__ == '__main__':
    unittest.main()
