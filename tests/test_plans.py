"""Every plan dry-runs, every plan's SETTINGS.md is written whole, and the
shared code names no system."""
import glob
import importlib.machinery
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANS = sorted(glob.glob(os.path.join(ROOT, 'runs', '**', '*.toml'), recursive=True))


def bench():
    sys.argv = ['bench']
    return importlib.machinery.SourceFileLoader('bench_runner', os.path.join(ROOT, 'bench')).load_module()


class Plans(unittest.TestCase):
    def test_dry_run(self):
        for p in PLANS:
            r = subprocess.run([os.path.join(ROOT, 'bench'), 'run', p, '--dry-run'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, p + r.stderr)
            self.assertRegex(r.stdout, r'# \d+ units')

    def test_settings(self):
        b = bench()
        with tempfile.TemporaryDirectory() as d:
            for p in PLANS:
                plan = b.load_plan(p)
                b.write_settings(plan, d, 'a test host')
                s = open(os.path.join(d, 'SETTINGS.md')).read()
                self.assertNotRegex(s, r'\{\w+\}', p)
                self.assertNotRegex(s, r'PORT, \|', p)
                self.assertNotRegex(s, r'(?i)\b(article|post)\b', p)
                self.assertIn('## Sources', s)

    def test_shared_code_names_no_system(self):
        systems = [os.path.basename(d) for d in glob.glob(os.path.join(ROOT, 'systems', '*')) if os.path.isdir(d)]
        names = re.compile(r'(?i)\b(%s|pg|postgres|psql)\b' % '|'.join(map(re.escape, systems + ['ClickHouse', 'PostgreSQL'])))
        files = [os.path.join(ROOT, 'bench')] + glob.glob(os.path.join(ROOT, 'lib', '*')) + \
            glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*.sh')) + glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*.py')) + \
            glob.glob(os.path.join(ROOT, 'plot', '*'))
        for f in files:
            if os.path.isdir(f):
                continue
            with open(f, errors='replace') as fh:
                lines = fh.readlines()
            for n, line in enumerate(lines, 1):
                if 'system-name-ok' in line:
                    continue
                code = line.split('#')[0]
                if f.endswith('.py'):
                    code = re.sub(r'"""|\'\'\'', '', code)
                self.assertIsNone(names.search(code.strip()) if code.strip() and not code.lstrip().startswith(('"', "'")) else None,
                                  '%s:%d names a system: %s' % (os.path.relpath(f, ROOT), n, line.strip()))


if __name__ == '__main__':
    unittest.main()
