"""Every pull request, including Dependabot's, needs a CodeQL result before it can merge."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CodeQLWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.workflow = (ROOT / '.github/workflows/codeql.yml').read_text(encoding='utf-8')

    def test_every_pull_request_to_main_is_analyzed(self):
        self.assertIn('  pull_request:\n    branches: [main]\n', self.workflow)
        self.assertNotIn('pull_request_target', self.workflow)
        # A filter or condition would leave some pull requests without the required result.
        self.assertIsNone(re.search(r'^\s*(-\s+)?(if|paths|paths-ignore|types):', self.workflow, re.M))

    def test_both_languages_keep_their_alert_categories(self):
        self.assertIn('language: [actions, python]', self.workflow)
        self.assertIn('category: /language:${{ matrix.language }}', self.workflow)


if __name__ == '__main__':
    unittest.main()
