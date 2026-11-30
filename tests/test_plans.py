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
    def test_clickbench_queries_are_the_pin(self):
        b = bench()
        q = b.toml(os.path.join(ROOT, 'deps.toml'))['clickbench-queries']
        self.assertEqual(b.split_sha(q), q['sha256'], '%s differ from %s at %s' % (q['files'], q['path'], q['commit']))

    def test_pins_are_full_hashes(self):
        b = bench()
        for name, d in b.toml(os.path.join(ROOT, 'deps.toml')).items():
            if 'commit' in d:
                self.assertRegex(d['commit'], r'^[0-9a-f]{40}$', name)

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
                if plan['raw']['benchmark'] in ('tpcc', 'tpch'):
                    self.assertIn('not audited', s, p)

    def test_drivers_and_host(self):
        b = bench()
        for p in PLANS:
            plan = b.load_plan(p)
            self.assertIn('host', plan['raw'], p)
            if plan['raw']['benchmark'] in ('tpcc', 'tpch'):
                self.assertIn(plan['raw'].get('driver'), plan['w'].DRIVERS, p)
        with tempfile.TemporaryDirectory() as d:
            for text, why in (('driver = "nope"\n', 'no driver'), ('[host]\nname = "x"\n', 'takes no')):
                f = os.path.join(d, 'p.toml')
                open(f, 'w').write('id = "x"\nbenchmark = "tpch"\n' + (text if text.startswith('driver') else '') +
                                   '[systems]\nturborel = "0.1.0"\n' + (text if text.startswith('[host]') else ''))
                r = subprocess.run([os.path.join(ROOT, 'bench'), 'run', f, '--dry-run'], capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(why, r.stderr)
            f = os.path.join(d, 'p.toml')
            open(f, 'w').write('id = "x"\nbenchmark = "tpch"\ndriver = "hammerdb"\n[systems]\nclickhouse = "26.10.12.13"\n')
            r = subprocess.run([os.path.join(ROOT, 'bench'), 'run', f, '--dry-run'], capture_output=True, text=True)
            self.assertIn('does not serve tpch with driver hammerdb', r.stderr)

    def test_shared_code_names_no_system(self):
        systems = [os.path.basename(d) for d in glob.glob(os.path.join(ROOT, 'systems', '*')) if os.path.isdir(d)]
        names = re.compile(r'(?i)\b(%s|pg|postgres|psql)\b' % '|'.join(map(re.escape, systems + ['ClickHouse', 'PostgreSQL'])))
        files = [os.path.join(ROOT, 'bench')] + glob.glob(os.path.join(ROOT, 'lib', '*')) + \
            glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*.sh')) + glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*.py')) + \
            glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*', '*.sh')) + glob.glob(os.path.join(ROOT, 'benchmarks', '*', '*', '*.py')) + \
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
