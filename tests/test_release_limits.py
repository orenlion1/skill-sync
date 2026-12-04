"""Real subprocess regressions for bounded release reads and child cleanup."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/skill-sync/scripts'
with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    spec = importlib.util.spec_from_file_location('release_limits', SCRIPTS / 'releases.py')
    releases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(releases)


class ReleaseLimitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.producer = self.base / 'git'
        self.pid = self.base / 'pid'
        self.finished = self.base / 'finished'
        environment = patch.dict(os.environ, {
            'PATH': str(self.base) + os.pathsep + os.environ['PATH'],
            'AUDIT_CHILD_PID': str(self.pid), 'AUDIT_CHILD_FINISHED': str(self.finished)})
        environment.start()
        self.addCleanup(environment.stop)

    def producer_script(self, body):
        self.producer.write_text('#!' + sys.executable + '\n'
                                 'import os, time\n'
                                 'from pathlib import Path\n'
                                 'Path(os.environ["AUDIT_CHILD_PID"]).write_text(str(os.getpid()))\n'
                                 + body)
        self.producer.chmod(0o755)

    def assert_child_reaped(self):
        with self.assertRaises(ProcessLookupError):
            os.kill(int(self.pid.read_text()), 0)

    def test_oversize_output_is_stopped_before_producer_finishes(self):
        self.producer_script('for _ in range(1024):\n    os.write(1, b"x" * 65536)\n'
                             'Path(os.environ["AUDIT_CHILD_FINISHED"]).touch()\n')
        with patch.object(releases, 'MAX_TOTAL', 4096):
            with self.assertRaisesRegex(ValueError, 'size limit'):
                releases.git('archive', binary=True)
        self.assertFalse(self.finished.exists())
        self.assert_child_reaped()

    def test_exact_output_limit_is_accepted(self):
        self.producer_script('os.write(1, b"x" * 4096)\n')
        with patch.object(releases, 'MAX_TOTAL', 4096):
            self.assertEqual(releases.git('archive', binary=True), b'x' * 4096)
        self.assert_child_reaped()

    def test_stalled_output_times_out_and_reaps_child(self):
        self.producer_script('os.write(1, b"partial")\ntime.sleep(30)\n')
        with patch.object(releases, 'TIMEOUT', 0.5, create=True):
            with self.assertRaises(TimeoutError):
                releases.git('archive', binary=True)
        self.assert_child_reaped()

    def test_nonzero_exit_does_not_disclose_upstream_diagnostics(self):
        self.producer_script('os.write(2, b"synthetic-private-diagnostic")\nraise SystemExit(1)\n')
        with self.assertRaises(ValueError) as error:
            releases.git('archive', binary=True)
        self.assertNotIn('synthetic-private-diagnostic', str(error.exception))
        self.assert_child_reaped()

    def test_closed_stdout_does_not_bypass_process_timeout(self):
        self.producer_script('os.close(1)\ntime.sleep(30)\n')
        with patch.object(releases, 'TIMEOUT', 0.5):
            with self.assertRaises(TimeoutError):
                releases.git('archive', binary=True)
        self.assert_child_reaped()


if __name__ == '__main__':
    unittest.main()
