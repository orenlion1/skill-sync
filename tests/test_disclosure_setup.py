"""Setup validates hidden input without leaking it or contacting GitHub in validation mode."""
import importlib.util
import json
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('disclosure_setup', Path(__file__).resolve().parents[1] / 'scripts/configure-disclosure-secret.py')
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class DisclosureSetupTests(unittest.TestCase):
    def test_validates_existing_approved_fingerprint_format(self):
        value = [{'length': 12, 'sha256': 'a' * 64}]
        self.assertEqual(json.loads(setup.validate(json.dumps(value))), value)

    def test_invalid_input_is_never_in_error(self):
        for raw in ('sensitive test input', '[]', '[{"length":true,"sha256":"hidden"}]'):
            with self.assertRaises(ValueError) as caught:
                setup.validate(raw)
            self.assertNotIn(raw, str(caught.exception))


if __name__ == '__main__':
    unittest.main()
