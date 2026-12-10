import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/check_refresh_tests.py'


class RefreshReplayTests(unittest.TestCase):
    def test_replay_compares_failing_methods_and_subtests_on_the_same_code(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'tests').mkdir()
            (root / 'tests/test_example.py').write_text("""
import os
from pathlib import Path
import unittest

class Example(unittest.TestCase):
    def test_persistent(self):
        self.assertNotEqual(os.environ.get('POKELATOR_TEST_META'), 'shifted')

    def test_changed(self):
        with self.subTest(format='Singles'):
            self.assertEqual(Path('snapshot').read_text(), 'published')

    def test_skipped_on_baseline(self):
        if Path('snapshot').read_text()=='published':
            self.skipTest('usage unavailable')
        self.fail('candidate failed')

    def test_unrelated(self):
        pass
""")
            env = {**os.environ, 'RUNNER_TEMP': temp, 'GITHUB_STEP_SUMMARY': str(root / 'summary')}
            for mode, snapshot in [('candidate', 'new'), ('published', 'published')]:
                (root / 'snapshot').write_text(snapshot)
                result = subprocess.run([sys.executable, str(SCRIPT), mode], cwd=root,
                                        env={**env, 'POKELATOR_TEST_META': 'shifted' if mode == 'candidate' else 'current'},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stderr)
            record = json.loads((root / 'candidate-failures.json').read_text())
            self.assertEqual(record['meta'], 'shifted')
            self.assertEqual(len(record['tests']), 3)
            summary = (root / 'summary').read_text()
            self.assertIn('test_changed` — failure observed only on the candidate', summary)
            self.assertIn('test_persistent` — also failed on published data', summary)
            self.assertIn('test_skipped_on_baseline` — baseline comparison inconclusive', summary)
            self.assertNotIn('test_unrelated', result.stderr)
