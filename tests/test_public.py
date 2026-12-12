"""Run the public suites in isolated interpreters so same-named helpers never collide."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.distribute import ROOT, SKILLS, SKILLS_DIR


def run_suite(name):
    base = ROOT if name == 'tools' else SKILLS_DIR
    suite = base / name / 'tests'
    if not list(suite.glob('test_*.py')):
        raise AssertionError(f'Missing test suite: {suite}')
    print(f'\n[{name}]', flush=True)
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    subprocess.run([sys.executable, '-X', 'utf8', '-B', '-m', 'unittest', 'discover',
                    '-s', str(suite)], cwd=ROOT, env=env, check=True)


def load_tests(loader, tests, pattern):
    for name in (*SKILLS, 'tools'):
        tests.addTest(unittest.FunctionTestCase(lambda n=name: run_suite(n), description=name))
    return tests


if __name__ == '__main__':
    unittest.main(verbosity=2)
