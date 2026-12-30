"""Exercise Ruff and local checks and the base comparison with synthetic Git trees."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).with_name('check.py').resolve()


class NewFindingsTest(unittest.TestCase):
    def test_git_options_are_rejected_before_invoking_git(self):
        run = subprocess.run([sys.executable, '-I', CHECK, '--help'], capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('Expected a full Git commit ID', run.stderr)

    def test_new_and_existing_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            def git(*args):
                subprocess.run(['git', *args], cwd=folder, check=True, capture_output=True)

            git('init')
            source = Path(folder) / 'example.py'
            indent = '    '
            nested = ''.join(indent * i + 'if x:\n' for i in range(1, 7))
            example = 'def process(x):\n' + nested + indent * 7 + 'return x if x else None\n'
            example += 'def branches(x):\n' + ''.join(
                f'    if x == {i}:\n        return missing_{i}\n' for i in range(16))
            example += "values = ['example phrase'] * 2\n"
            for index, content in enumerate(('', example + "other = ['example phrase', 'example phrase']\n",
                                              '\n' + example + "other = ['example phrase', 'example phrase']\n")):
                source.write_text(content)
                git('add', 'example.py')
                git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    'commit', '-m', 'fixture')
                if index:
                    run = subprocess.run([sys.executable, '-I', CHECK, 'HEAD^'], cwd=folder,
                                         text=True, capture_output=True)
                    self.assertEqual(run.returncode, int(index == 1), run.stderr)
                    for rule in ('repeated-string', 'cognitive-complexity', 'F821', 'C901'):
                        self.assertEqual(rule in run.stdout, index == 1, run.stderr)
                    self.assertNotIn('example phrase', run.stdout)


if __name__ == '__main__':
    unittest.main()
