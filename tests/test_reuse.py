"""A system is reused from an earlier run only when that run matches in
every respect a result depends on, the data checksums, the tools'
commits, the CPU sets and the suite commit among them."""
import importlib.machinery, json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bench():
    sys.argv = ['bench']
    return importlib.machinery.SourceFileLoader('bench_runner', os.path.join(ROOT, 'bench')).load_module()


class Reuse(unittest.TestCase):
    def setUp(self):
        self.b = bench()
        self.b.RESULTS = tempfile.mkdtemp()
        self.plan = self.b.load_plan(os.path.join(ROOT, 'runs', 'tpch-hammerdb.toml'))
        self.sys = 'postgresql'
        self.tools = {'hammerdb': {'commit': 'a' * 40}, 'dbgen': {'commit': 'b' * 40}}
        self.cpus = dict(server='0-7', client='8-15')
        self.suite = dict(commit='c' * 40, dirty=False)
        self.data = {'sf10': 'sha256 1 sf 10'}

    def old(self, **change):
        m = dict(status='done', benchmark='tpch', params_hash=self.b.params_hash(self.plan), host_label='h', cpu_sets=dict(self.cpus),
                 suite=dict(self.suite), tools=json.loads(json.dumps(self.tools)),
                 systems={self.sys: dict(version=self.plan['systems'][self.sys]['version'], config_hash=self.b.config_hash(self.plan, self.sys))})
        m['tools']['dbgen']['data_sha256'] = dict(self.data)
        m.update(change)
        d = os.path.join(self.b.RESULTS, 'old')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'manifest.json'), 'w') as f:
            json.dump(m, f)

    def problem(self):
        with mock.patch.object(self.b, 'tool_versions', lambda plan: self.tools), \
                mock.patch.object(self.b, 'cpu_sets', lambda plan: self.cpus), \
                mock.patch.object(self.b, 'suite_state', lambda: self.suite), \
                mock.patch.object(self.b, 'data_checksums', lambda: self.data):
            return self.b.reuse_problem(self.plan, self.sys, 'old', 'h')

    def test_a_matching_run_is_reused(self):
        self.old()
        self.assertIsNone(self.problem())

    def test_other_cpu_sets(self):
        self.old(cpu_sets=dict(server='0-3', client='4-7'))
        self.assertIn('CPU sets', self.problem())

    def test_another_suite_commit(self):
        self.old(suite=dict(commit='d' * 40, dirty=False))
        self.assertIn('suite commit', self.problem())

    def test_another_tool_commit(self):
        self.old(tools={'hammerdb': {'commit': 'e' * 40}, 'dbgen': {'commit': 'b' * 40}})
        self.assertIn('hammerdb', self.problem())

    def test_other_data(self):
        self.old()
        self.data = {'sf10': 'sha256 2 sf 10'}
        self.assertIn('other sf10 data', self.problem())


if __name__ == '__main__':
    unittest.main()
