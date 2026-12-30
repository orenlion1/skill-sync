"""Exercise Ruff and local checks and the base comparison with synthetic Git trees."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).with_name("check.py").resolve()


class NewFindingsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.git("init")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.folder, check=True, capture_output=True)

    def commit(self, content=None):
        if content is not None:
            name = "example.py"
            (self.folder / name).write_text(content)
            self.git("add", name)
        self.git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "--allow-empty",
            "-m",
            "fixture",
        )

    def lint(self, base="HEAD^"):
        return subprocess.run(
            [sys.executable, "-I", CHECK, base],
            cwd=self.folder,
            text=True,
            capture_output=True,
        )

    def test_git_options_are_rejected_before_invoking_git(self):
        run = self.lint("--help")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Expected a full Git commit ID", run.stderr)

    def test_type_diagnostics_are_advisory(self):
        self.commit()
        self.commit("def demo(x: str):\n    return x.missing_attr()\n")
        run = self.lint()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("missing-attribute", run.stdout)
        self.assertNotIn("missing_attr", run.stdout)

    def test_formatting_regression(self):
        self.commit("x = 1\n")
        self.commit("x=2\n")
        run = self.lint()
        self.assertEqual(run.returncode, 1)
        self.assertIn(": format", run.stdout)

    def test_new_and_existing_findings(self):
        indent = "    "
        nested = "".join(indent * i + "if x:\n" for i in range(1, 7))
        example = (
            "def process(x):\n" + nested + indent * 7 + "return x if x else None\n"
        )
        example += "def branches(x):\n" + "".join(
            f"    if x == {i}:\n        return missing_{i}\n" for i in range(16)
        )
        example = "import sys\nimport os\n" + example + "assert False\n"
        example += "values = ['example phrase'] * 2\n"
        example += "other = ['example phrase', 'example phrase']\n"
        self.commit()
        for added, content in [(True, example), (False, "\n" + example)]:
            self.commit(content)
            run = self.lint()
            self.assertEqual(run.returncode, int(added), run.stderr)
            for rule in (
                "repeated-string",
                "cognitive-complexity",
                "F821",
                "C901",
                "I001",
                "B011",
                "format",
            ):
                self.assertEqual(rule in run.stdout, added, run.stderr)
            self.assertNotIn("example phrase", run.stdout)


if __name__ == "__main__":
    unittest.main()
