"""Two suite commits measure alike when the files that decide what a run
measures are the same (lib/fingerprint.py). A change to the documents, the
plots or the tests leaves them alike, a change to a helper, a driver, an
adapter or a pin the run uses does not, and a tree with changes refuses."""
import os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lib import fingerprint as fp  # noqa: E402

DRIVERS = ['native', 'hammerdb']
FILES = {
    'lib/common.sh': 'common\n', 'lib/settings_md.py': 'doc\n',
    'benchmarks/tpch/workload.py': 'units\n', 'benchmarks/tpch/settings.toml': 'notes\n',
    'benchmarks/tpch/native/unit.sh': 'native\n', 'benchmarks/tpch/hammerdb/unit.sh': 'hammerdb\n',
    'benchmarks/sysbench/unit.sh': 'sysbench\n',
    'systems/a/adapter.sh': 'a\n', 'systems/a/meta.toml': 'colour\n', 'systems/a/bench/tpch.sh': 'hooks\n',
    'systems/a/bench/sysbench.sh': 'other hooks\n', 'systems/b/adapter.sh': 'b\n',
    'deps.toml': '[tpch-kit]\ncommit = "1"\n[sysbench]\ncommit = "2"\n',
    'README.md': 'readme\n', 'plot/aggregate.py': 'plots\n', 'tests/test_x.py': 'tests\n', 'bench': 'runner\n',
}


def git(d, *args):
    return subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t'] + list(args),
                          capture_output=True, text=True, check=True).stdout.strip()


class Measured(unittest.TestCase):
    def test_the_measured_set(self):
        yes = ['lib/common.sh', 'lib/spread.py', 'benchmarks/tpch/workload.py', 'benchmarks/tpch/native/unit.sh',
               'benchmarks/tpch/queries/standard/q01.sql', 'systems/a/adapter.sh', 'systems/a/conf/tpcc.toml',
               'systems/a/qsession.py', 'systems/a/install.sh', 'systems/a/bench/tpch.sh', 'systems/a/bench/tpch/q01.sql',
               'systems/a/bench/tpch/native/x.sql']
        no = ['lib/settings_md.py', 'lib/fingerprint.py', 'lib/comparable.py', 'lib/publish.py', 'benchmarks/tpch/settings.toml',
              'benchmarks/tpch/sources.md', 'benchmarks/tpch/expected.txt', 'benchmarks/tpch/hammerdb/unit.sh',
              'benchmarks/tpch/native/sources.md', 'benchmarks/sysbench/unit.sh', 'systems/a/meta.toml',
              'systems/a/settings.toml', 'systems/a/sources.md', 'systems/a/bench/sysbench.sh', 'systems/a/bench/clickbench/q.sql',
              'systems/a/bench/tpch/hammerdb/x.tcl', 'systems/b/adapter.sh', 'bench', 'README.md', 'RULES.md',
              'plot/aggregate.py', 'hosts/collect.py', 'tests/test_x.py', 'runs/tpch.toml', 'deps.toml']
        for p in yes:
            self.assertTrue(fp.measured(p, 'tpch', 'native', DRIVERS, ['a']), p)
        for p in no:
            self.assertFalse(fp.measured(p, 'tpch', 'native', DRIVERS, ['a']), p)


class Commits(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        git(self.d, 'init', '-q')
        self.put(FILES)
        self.a = self.commit()

    def put(self, files):
        for p, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(self.d, p)) or self.d, exist_ok=True)
            with open(os.path.join(self.d, p), 'w') as f:
                f.write(text)

    def commit(self):
        git(self.d, 'add', '-A')
        git(self.d, 'commit', '-q', '--allow-empty', '-m', 'c')
        return git(self.d, 'rev-parse', 'HEAD')

    def tree(self, systems=('a',)):
        return fp.tree(self.d, 'tpch', 'native', DRIVERS, list(systems), ['tpch-kit'])

    def problem(self, a, b, systems=('a',), fa=None, fb=None, dirty=(False, False)):
        sa, sb = dict(commit=a, dirty=dirty[0], fingerprint=fa), dict(commit=b, dirty=dirty[1], fingerprint=fb)
        return fp.suite_problem(self.d, sa, sb, 'this run', 'tpch', 'native', DRIVERS, list(systems), ['tpch-kit'])

    def test_unmeasured_changes_keep_the_runs_alike(self):
        f0 = self.tree()
        self.put({'README.md': 'new\n', 'plot/aggregate.py': 'new\n', 'tests/test_x.py': 'new\n', 'bench': 'new\n',
                  'lib/settings_md.py': 'new\n', 'systems/a/meta.toml': 'new\n', 'benchmarks/tpch/settings.toml': 'new\n',
                  'benchmarks/tpch/hammerdb/unit.sh': 'new\n', 'systems/a/bench/sysbench.sh': 'new\n', 'systems/b/adapter.sh': 'new\n',
                  'deps.toml': '[tpch-kit]\ncommit = "1"\n[sysbench]\ncommit = "3"\n'})
        b = self.commit()
        self.assertIsNone(self.problem(self.a, b))
        self.assertEqual(self.tree(), f0)
        self.assertEqual(fp.changed(self.d, self.a, b, 'tpch', 'native', DRIVERS, ['a'], ['tpch-kit']), [])

    def test_measured_changes_are_named(self):
        f0 = self.tree()
        self.put({'lib/common.sh': 'new\n', 'systems/a/bench/tpch.sh': 'new\n', 'deps.toml': '[tpch-kit]\ncommit = "9"\n'})
        b = self.commit()
        why = self.problem(self.a, b)
        self.assertIn('whose measured files differ from those of this run\'s suite commit', why)
        for p in ('lib/common.sh', 'systems/a/bench/tpch.sh', 'deps.toml [tpch-kit]'):
            self.assertIn(p, why)
        f1 = self.tree()
        self.assertNotEqual(f0['shared'], f1['shared'])
        self.assertNotEqual(f0['systems']['a'], f1['systems']['a'])

    def test_a_system_counts_only_when_it_is_checked(self):
        self.put({'systems/b/adapter.sh': 'new\n'})
        b = self.commit()
        self.assertIsNone(self.problem(self.a, b, systems=['a']))
        self.assertIn('systems/b/adapter.sh', self.problem(self.a, b, systems=['a', 'b']))

    def test_the_fingerprints_decide_without_the_commits(self):
        f0 = self.tree(['a', 'b'])
        self.assertIsNone(self.problem('1' * 40, '2' * 40, fa=f0, fb=dict(f0)))
        # Each side's own systems are kept, and the check reads those asked.
        self.assertIsNone(self.problem('1' * 40, '2' * 40, systems=['a'], fa=f0, fb=self.tree(['a'])))
        other = dict(f0, shared='0' * 64)
        self.assertIn('differ from those of this run\'s suite commit 222222222222 by their fingerprint',
                      self.problem('1' * 40, '2' * 40, fa=f0, fb=other))
        self.assertIn('as this checkout lacks one of them and a manifest has no fingerprint',
                      self.problem('1' * 40, self.a, fa=None, fb=f0))
        self.assertIn('as this checkout lacks one of them', self.problem('1' * 40, '2' * 40, fa=dict(f0, rule=0), fb=f0))

    def test_an_old_manifest_falls_back_to_git(self):
        self.put({'README.md': 'new\n'})
        b = self.commit()
        self.assertIsNone(self.problem(self.a, b, fa=None, fb=self.tree()))

    def test_a_tree_with_changes_refuses(self):
        self.assertIn('with changes, so no commit says what it measured', self.problem(self.a, self.a, dirty=(True, False)))
        self.assertIn('this run has changes beside its suite commit', self.problem(self.a, self.a, dirty=(False, True)))

    def test_a_working_tree_change_shows_in_its_fingerprint(self):
        f0 = self.tree()
        self.put({'lib/common.sh': 'edited\n'})
        self.assertNotEqual(self.tree()['shared'], f0['shared'])
        self.assertIsNone(fp.tree(tempfile.mkdtemp(), 'tpch', 'native', DRIVERS, ['a'], []))


if __name__ == '__main__':
    unittest.main()
