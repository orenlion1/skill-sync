"""Known public bot metadata does not exempt unrelated addresses from disclosure scans."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_disclosure', ROOT / 'scripts/scan-institutional-data.py')
scanner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scanner)


class ReleaseDisclosureTests(unittest.TestCase):
    def test_verified_public_bot_signoff_is_allowed(self):
        policy = scanner.load_policy(ROOT / 'security/disclosure-policy.json')
        signoff = 'Signed-off-by: dependabot[bot] <' + 'support' + '@' + 'github.com>'
        self.assertNotIn('email', scanner.content_rules(signoff, policy))

    def test_other_addresses_at_same_domain_remain_blocked(self):
        policy = scanner.load_policy(ROOT / 'security/disclosure-policy.json')
        unapproved = 'not-approved-for-disclosure' + '@' + 'github.com'
        self.assertIn('email', scanner.content_rules(unapproved, policy))


if __name__ == '__main__':
    unittest.main()
