"""./bench compare puts finished runs side by side, in a results directory
of its own with the plots and tables a run makes, and refuses runs that
did not measure alike with the reason. The runs here are made up, in the
raw layout of the native TPC-H runner, so no server is needed."""
import importlib.machinery, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The figures are drawn by the python3 on the path, with matplotlib.
HAVE_MPL = bool(shutil.which('python3')) and subprocess.run(['python3', '-I', '-c', 'import matplotlib'],
                                                           capture_output=True).returncode == 0


def bench():
    sys.argv = ['bench']
    return importlib.machinery.SourceFileLoader('bench_runner', os.path.join(ROOT, 'bench')).load_module()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


class Compare(unittest.TestCase):
    def setUp(self):
        self.b = bench()
        self.b.RESULTS = tempfile.mkdtemp()
        self.plan = self.b.load_plan(os.path.join(ROOT, 'runs', 'smoke', 'tpch.toml'))

    def manifest(self, systems, base, **change):
        m = dict(manifest_version=1, status='done', benchmark='tpch', params=self.plan['params'], params_hash=self.b.params_hash(self.plan),
                 host_label='h', cpu_sets=dict(server='0-7', client='8-15'), suite=dict(commit='c' * 40, dirty=False),
                 tools={'dbgen': {'commit': 'b' * 40, 'data_sha256': {'sf1': 'sum 1'}}}, deps={'tpch-kit': {}}, base=base,
                 system_order=list(systems), systems=systems, plan='runs/smoke/tpch.toml')
        m.update(change)
        return m

    def made_run(self, rid, systems, base, rows='7', **change):
        """A finished run of made-up results, systems {label: (system,
        version)}, or an entry dict for one reused from another run."""
        entries = {}
        for lb, x in systems.items():
            if isinstance(x, dict):
                entries[lb] = x
                x = (x['system'], x['version'])
            else:
                entries[lb] = dict(system=x[0], version=x[1], display=self.b.meta(x[0])['display'])
            d = os.path.join(self.b.RESULTS, rid, 'raw', lb, 'sf1', 'run1')
            put(os.path.join(d, 'manifest.txt'), 'system: %s\nversion: %s\nepoch_start: 1000\nepoch_end: 1010\nexit_code: 0\n' % x)
            put(os.path.join(d, 'client.log'), 'Q q01 pass 0 0.5 1000.5\nQ q01 pass 1 0.4 1001\n'
                                               'Q q02 pass 0 0.5 1002\nQ q02 pass 1 0.3 1003\n')
            for q in ('q01', 'q02'):
                put(os.path.join(d, 'rows', q + '.p1'), rows + '\n')
                put(os.path.join(d, 'queries', q + '.sql'), 'select 1\n')
            put(os.path.join(self.b.RESULTS, rid, 'versions', lb + '.txt'), 'version: %s\n' % x[1])
        m = self.manifest(entries, base, run_id=rid, **change)
        put(os.path.join(self.b.RESULTS, rid, 'manifest.json'), json.dumps(m))
        return m

    def two_versions(self, rows_b='7'):
        self.made_run('a', {'turborel': ('turborel', '0.1.0'), 'clickhouse': ('clickhouse', '26.1')}, 'clickhouse')
        ch = dict(system='clickhouse', version='26.1', display='ClickHouse', reused_from='a', reused_label='clickhouse')
        self.made_run('b', {'turborel': ('turborel', '0.2.0'), 'clickhouse': ch}, 'clickhouse', rows=rows_b)

    @unittest.skipUnless(HAVE_MPL, 'no matplotlib to draw the figures')
    def test_two_versions_side_by_side(self):
        self.two_versions()
        self.b.compare(['a', 'b'], 'turborel-0.1.0', 'cmp')
        out = os.path.join(self.b.RESULTS, 'cmp')
        m = json.load(open(os.path.join(out, 'manifest.json')))
        # The system b reused from a shows once.
        self.assertEqual(m['system_order'], ['turborel-0.1.0', 'clickhouse', 'turborel-0.2.0'])
        self.assertEqual((m['kind'], m['status'], m['rows_check'], m['base']), ('compare', 'done', 'passed', 'turborel-0.1.0'))
        self.assertEqual([r['run_id'] for r in m['compared_runs']], ['a', 'b'])
        self.assertEqual(m['systems']['turborel-0.2.0']['compared_from'], dict(run='b', label='turborel'))
        self.assertEqual(m['systems']['turborel-0.2.0']['system'], 'turborel')
        self.assertIn('Turborel 0.1.0, ClickHouse 26.1, Turborel 0.2.0', m['version_label'])
        self.assertEqual(sorted(os.listdir(os.path.join(out, 'raw'))), ['clickhouse', 'turborel-0.1.0', 'turborel-0.2.0'])
        self.assertTrue(os.path.exists(os.path.join(out, 'versions', 'turborel-0.2.0.txt')))
        for f in ('relative.png', 'relative.svg', 'seconds.png', 'agg/rel.tsv'):
            self.assertTrue(os.path.exists(os.path.join(out, 'plots', 'sf1', f)), f)
        labels = json.load(open(os.path.join(out, 'plots', 'sf1', 'agg', 'labels.json')))
        self.assertEqual(labels['base']['legend'], 'Turborel 0.1.0')
        self.assertIn('Turborel 0.2.0', [s['legend'] for s in labels['systems']])
        self.assertTrue(os.path.exists(os.path.join(out, 'plots', 'sf1', 'relative.caption.txt')))
        with self.assertRaises(SystemExit) as e:
            self.b.compare(['a', 'b'], None, 'cmp')
        self.assertIn('results/cmp exists', str(e.exception))

    @unittest.skipUnless(HAVE_MPL, 'no matplotlib to draw the figures')
    def test_three_versions_read_apart(self):
        # Given out of order, the newest by its version keeps the colour.
        for rid, v in (('c', '0.3.0'), ('a', '0.1.0'), ('b', '0.2.0')):
            self.made_run(rid, {'turborel': ('turborel', v)}, 'turborel')
        self.b.compare(['c', 'a', 'b'], 'a', 'cmp')
        labels = json.load(open(os.path.join(self.b.RESULTS, 'cmp', 'plots', 'sf1', 'agg', 'labels.json')))
        ss = labels['systems']
        self.assertEqual([s['legend'] for s in ss], ['Turborel 0.3.0', 'Turborel 0.1.0', 'Turborel 0.2.0'])
        sc = [s['colour'] for s in ss]
        self.assertEqual(sc[0], self.b.meta('turborel')['colour'])
        self.assertEqual(len(set(sc)), 3)
        pts = [s['point'] for s in ss]
        self.assertEqual((pts[0], len(set(pts))), (7, 3))
        self.assertEqual(ss[0]['dash'], '1')
        self.assertTrue(os.path.exists(os.path.join(self.b.RESULTS, 'cmp', 'plots', 'sf1', 'relative.png')))

    @unittest.skipUnless(HAVE_MPL, 'no matplotlib to draw the figures')
    def test_packed_runs_compare_as_written(self):
        # Committed runs keep their large files gzipped, and a comparison
        # reads them back, rows and all, and packs its own large files.
        self.two_versions()
        self.b.publish.PACK_OVER = 0
        try:
            for r in ('a', 'b'):
                self.b.publish.pack(os.path.join(self.b.RESULTS, r))
            q = os.path.join(self.b.RESULTS, 'a', 'raw', 'turborel', 'sf1', 'run1', 'rows', 'q01.p1')
            self.assertTrue(os.path.exists(q + '.gz') and not os.path.exists(q))
            self.b.compare(['a', 'b'], 'turborel-0.1.0', 'cmp')
        finally:
            self.b.publish.PACK_OVER = 10 * 2**20
        out = os.path.join(self.b.RESULTS, 'cmp')
        m = json.load(open(os.path.join(out, 'manifest.json')))
        self.assertEqual((m['status'], m['rows_check']), ('done', 'passed'))
        self.assertTrue(os.path.exists(os.path.join(out, 'raw', 'turborel-0.1.0', 'sf1', 'run1', 'rows', 'q01.p1.gz')))

    def test_rows_that_differ_fail_the_comparison(self):
        self.two_versions(rows_b='8')
        with self.assertRaises(SystemExit) as e:
            self.b.compare(['a', 'b'], None, 'cmp')
        self.assertIn('comparison cmp failed its rows check', str(e.exception))
        self.assertEqual(json.load(open(os.path.join(self.b.RESULTS, 'cmp', 'manifest.json')))['status'], 'failed')

    def test_the_base(self):
        self.two_versions()
        runs = [(r, json.load(open(os.path.join(self.b.RESULTS, r, 'manifest.json')))) for r in ('a', 'b')]
        _, names = self.b.comparable.entries(runs)
        base = lambda want: self.b.comparable.base_of(runs, names, want)
        self.assertEqual(base(None), ('clickhouse', None))
        self.assertEqual(base('b'), ('clickhouse', None))
        self.assertEqual(base('turborel-0.2.0'), ('turborel-0.2.0', None))
        self.assertIn('base turborel shows as turborel-0.1.0, turborel-0.2.0', base('turborel')[1])
        self.assertIn('neither a compared run nor one of its systems', base('nope')[1])

    def test_one_version_twice_takes_the_run_ids(self):
        self.made_run('a', {'turborel': ('turborel', '0.2.0')}, 'turborel')
        self.made_run('b', {'turborel': ('turborel', '0.2.0')}, 'turborel')
        runs = [(r, json.load(open(os.path.join(self.b.RESULTS, r, 'manifest.json')))) for r in ('a', 'b')]
        self.assertEqual([x['name'] for x in self.b.comparable.entries(runs)[0]], ['turborel-a', 'turborel-b'])

    def refusal(self, **change):
        a = self.manifest({'turborel': dict(system='turborel', version='0.1.0')}, 'turborel')
        b = self.manifest({'turborel': dict(system='turborel', version='0.2.0')}, 'turborel', **change)
        return self.b.compare_problem([('a', a), ('b', b)])

    def test_runs_that_measured_otherwise_are_refused(self):
        self.assertIsNone(self.refusal())
        dbgen = lambda c, s: {'dbgen': {'commit': c, 'data_sha256': {'sf1': s}}}
        for change, why in ((dict(params_hash='x'), 'compare: run a ran other benchmark parameters than run b'),
                            (dict(benchmark='sysbench'), 'ran other benchmark parameters than run b'),
                            (dict(host_label='h2'), 'compare: run a ran on another host (h), run b on h2'),
                            (dict(cpu_sets=dict(server='0-3', client='4-7')), 'ran on CPU sets'),
                            (dict(tools=dbgen('e' * 40, 'sum 1')), 'compare: run a ran dbgen %s, run b %s' % ('b' * 40, 'e' * 40)),
                            (dict(tools=dbgen('b' * 40, 'sum 2')), 'compare: run a loaded other sf1 data (sum 1) than run b (sum 2)'),
                            (dict(suite=dict(commit='c' * 40, dirty=True)), 'run b has changes beside its suite commit'),
                            (dict(suite=dict(commit='d' * 40, dirty=False)), 'cannot be checked against run b\'s suite commit')):
            got = self.refusal(**change)
            self.assertIsNotNone(got, change)
            self.assertIn(why, got, change)

    def test_unfinished_runs_and_comparisons_are_refused(self):
        self.made_run('a', {'turborel': ('turborel', '0.1.0')}, 'turborel')
        self.made_run('b', {'turborel': ('turborel', '0.2.0')}, 'turborel', status='failed')
        self.made_run('c', {'turborel': ('turborel', '0.2.0')}, 'turborel', kind='compare')
        for ids, why in ((['a', 'b'], 'compare: run b did not finish'), (['a', 'c'], 'compare: c is a comparison of runs'),
                         (['a', 'a'], 'compare: run a is named twice'), (['a', 'z'], 'compare: no run z'), (['a'], 'usage')):
            with self.assertRaises(SystemExit) as e:
                self.b.compare(ids, None, 'cmp')
            self.assertIn(why, str(e.exception))


if __name__ == '__main__':
    unittest.main()
