"""Run the nightly suite and replay its failures on the same code with published data."""
import json
import os
from pathlib import Path
import sys
import unittest


def case_ids(failures):
    # A failing subtest can be replayed through its parent method.
    return {getattr(test, 'test_case', test).id() for test, _ in failures}


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test


class ReplayResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = set()

    def addSuccess(self, test):
        self.passed.add(test.id())
        super().addSuccess(test)


def run(mode, directory):
    record = directory / 'candidate-failures.json'
    if mode == 'candidate':
        # Retain the failing mode even if discovery or the runner is interrupted.
        meta = os.environ.get('POKELATOR_TEST_META', 'current')
        record.write_text(json.dumps({'meta': meta, 'tests': []}))
    else:
        failure = json.loads(record.read_text())
        meta = failure['meta']
        os.environ['POKELATOR_TEST_META'] = meta
        candidate = set(failure['tests'])
    suite = unittest.defaultTestLoader.discover('tests')
    if mode == 'published':
        selected = [test for test in cases(suite) if test.id() in candidate]
        if len(selected) == len(candidate) and selected:
            suite = unittest.TestSuite(selected)
        else:
            print('Replaying the full suite to include setup or discovery failures.', flush=True)
    result = unittest.TextTestRunner(verbosity=2, resultclass=ReplayResult).run(suite)
    failed = case_ids(result.failures + result.errors)
    failed.update(test.id() for test in result.unexpectedSuccesses)
    if mode == 'candidate':
        record.write_text(json.dumps({'meta': meta, 'tests': sorted(failed)}))
    else:
        lines = [f'## Published-data replay ({meta} usage)']
        if not candidate:
            lines.append('The candidate did not record individual failures. The full baseline suite was replayed.')
        for name in sorted(candidate):
            if name in failed:
                status = 'also failed on published data'
            elif name in result.passed:
                status = 'failure observed only on the candidate'
            else:
                status = 'baseline comparison inconclusive'
            lines.append(f'- `{name}` — {status}')
        for name in sorted(failed - candidate):
            lines.append(f'- `{name}` — additional failure during replay')
        summary = '\n'.join(lines) + '\n'
        (directory / 'test-diagnosis.txt').write_text(summary)
        print(summary)
        if os.getenv('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as output:
                output.write(summary)
    return result.wasSuccessful()


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode not in ('candidate', 'published'):
        raise SystemExit('Expected candidate or published')
    raise SystemExit(0 if run(mode, Path(os.environ['RUNNER_TEMP'])) else 1)
