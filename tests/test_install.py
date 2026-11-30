"""The plan check step of the install proof (tests/install/inside.sh): a
plan is ready when bench check prints no problem but Turborel's, whatever
its exit status, and fails on any other system's problem."""
import os, re, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ready(problems):
    """ready's status and output, against a bench that prints problems and
    exits 1, as bench check does for any problem."""
    src = open(os.path.join(ROOT, 'tests', 'install', 'inside.sh')).read()
    fn = re.search(r'^ready\(\) \{\n.*?^\}\n', src, re.M | re.S).group(0)
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, 'bench'), 'w') as f:
            f.write('#!/bin/bash\n' + ''.join('echo %s\n' % repr('problem: ' + p) for p in problems) + 'echo "plan: problems"\nexit 1\n')
        os.chmod(os.path.join(d, 'bench'), 0o755)
        r = subprocess.run(['bash', '-c', 'set -uo pipefail\n' + fn + 'ready x'], cwd=d, capture_output=True, text=True)
    return r.returncode, r.stdout


class Ready(unittest.TestCase):
    def test_turborel_problems_alone_pass(self):
        self.assertEqual(ready(['turborel: missing /usr/local/bin/turboreld']), (0, ''))

    def test_another_system_problem_fails(self):
        rc, out = ready(['turborel: missing x', "postgresql: installed version is '18.1', the plan wants 19.0"])
        self.assertEqual(rc, 1)
        self.assertIn('postgresql: installed version', out)


if __name__ == '__main__':
    unittest.main()
