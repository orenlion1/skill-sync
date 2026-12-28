"""Keep every stated Python minimum equal to the version CI tests."""
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")


def minimum_python():
    job = VALIDATE.split("\n  minimum:\n", 1)[1].split("\n  tests:\n", 1)[0]
    return re.search(r"python-version: *'([^']+)'", job).group(1)


def owned_files():
    """Tracked files, without skills locked to another catalog that tests its own releases."""
    carried = {path for lock in (ROOT / "policy/skill-sync").glob("*.json")
               for path in json.loads(lock.read_text(encoding="utf-8"))["files"]}
    paths = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    return [Path(path) for path in paths if path not in carried and not path.startswith("tests/")]


class PythonMinimumTests(unittest.TestCase):
    def test_every_stated_minimum_is_the_version_ci_runs(self):
        stated = {}
        for path in owned_files():
            if path.suffix in {".md", ".py", ".sh"}:
                stated[str(path)] = set(re.findall(r"Python (3\.\d+)\+", (ROOT / path).read_text(encoding="utf-8")))
        self.assertTrue(stated["README.md"])
        self.assertEqual({path: found for path, found in stated.items() if found - {minimum_python()}}, {})

    def test_each_owned_skill_with_python_states_the_minimum(self):
        skills = {ROOT.joinpath(*path.parts[:2], "SKILL.md") for path in owned_files()
                  if path.suffix == ".py" and path.parts[0] == "skills"}
        self.assertTrue(skills)
        for skill in sorted(skills):
            with self.subTest(skill=skill.parent.name):
                header = skill.read_text(encoding="utf-8").split("\n---\n", 1)[0]
                self.assertIn(f'compatibility: "Requires Python {minimum_python()}+"', header.splitlines())

    def test_workflows_use_one_python_version_besides_the_minimum(self):
        versions = [version for path in (ROOT / ".github/workflows").glob("*.yml")
                    for version in re.findall(r"python-version: *'([^']+)'", path.read_text(encoding="utf-8"))]
        self.assertEqual(versions.count(minimum_python()), 1)
        self.assertEqual(len(set(versions)), 2, versions)

    def test_required_check_depends_on_every_validation_job(self):
        jobs = re.findall(r"^  ([\w-]+):$", VALIDATE.split("\njobs:\n", 1)[1], re.M)
        needs = re.search(r"^    needs: \[(.+)\]$", VALIDATE, re.M).group(1).split(", ")
        self.assertEqual(sorted(needs), sorted(set(jobs) - {"tests"}))
        self.assertIn("    name: Tests\n    if: always()\n", VALIDATE)
        self.assertIn("= '" + " ".join(["success"] * len(needs)) + "'", VALIDATE)


if __name__ == "__main__":
    unittest.main()
