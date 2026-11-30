"""A plan keys each system by a label, so one plan may measure two versions
of one system. The short forms keep the system's own name as its label,
and every name a unit, a result or a check gives comes from the label."""
import importlib.machinery, os, sys, tempfile, textwrap, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
from test_lib import bash  # noqa: E402


def bench():
    sys.argv = ['bench']
    return importlib.machinery.SourceFileLoader('bench_runner', os.path.join(ROOT, 'bench')).load_module()


HEAD = 'id = "x"\nbenchmark = "sysbench"\n'
PARAMS = '[params]\nrows = 10\ntables = 1\nthreads = [1]\nruns = 1\nworkloads = ["oltp_point_select"]\n'


def plan_file(text):
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'p.toml')
    with open(p, 'w') as f:
        f.write(textwrap.dedent(text))
    return p


class Plans(unittest.TestCase):
    def setUp(self):
        self.b = bench()

    def load(self, systems, top=''):
        return self.b.load_plan(plan_file(HEAD + top + '[host]\n[systems]\n' + systems + PARAMS))

    def refused(self, systems, top=''):
        with self.assertRaises(SystemExit) as e:
            self.load(systems, top)
        return str(e.exception)

    def test_the_short_forms_key_by_the_system(self):
        p = self.load('turborel = "0.1.0"\npostgresql = {version = "19.0", commit = "%s"}\n' % ('a' * 40))
        self.assertEqual(p['systems']['turborel'], dict(system='turborel', version='0.1.0'))
        self.assertEqual(p['systems']['postgresql'], dict(system='postgresql', version='19.0', commit='a' * 40))
        self.assertEqual(p['base'], 'postgresql')
        self.assertEqual([u['system'] for u in self.b.unit_list(p)], ['turborel', 'postgresql', 'turborel', 'postgresql'])

    def test_two_versions_of_one_system(self):
        p = self.load('"turborel-0.1.0" = {system = "turborel", version = "0.1.0"}\n'
                      '"turborel-0.2.0" = {system = "turborel", version = "0.2.0", commit = "%s"}\n' % ('b' * 40),
                      top='base = "turborel-0.1.0"\n')
        self.assertEqual(p['base'], 'turborel-0.1.0')
        self.assertEqual(p['systems']['turborel-0.2.0'], dict(system='turborel', version='0.2.0', commit='b' * 40))
        us = self.b.unit_list(p)
        self.assertEqual([u['name'] for u in us][:2], ['load turborel-0.1.0 sb1x10', 'load turborel-0.2.0 sb1x10'])
        env = self.b.unit_env(p, us[1], '/r')
        self.assertEqual((env['SYSTEM'], env['SYSTEM_LABEL'], env['SYSTEM_VERSION']), ('turborel', 'turborel-0.2.0', '0.2.0'))
        self.assertEqual(env['BENCH_SYSTEMS'], 'turborel-0.1.0:turborel=0.1.0 turborel-0.2.0:turborel=0.2.0')

    def test_a_label_takes_its_own_programs(self):
        p = self.load('a = {system = "turborel", version = "0.1.0"}\n"b.2" = {system = "turborel", version = "0.2.0"}\n')
        with mock.patch.dict(os.environ, {'TURBOREL_BIN_B_2': '/opt/b/bin', 'TURBOREL_BIN': '/opt/main/bin'}):
            self.assertEqual(self.b.label_env(p, 'b.2')['TURBOREL_BIN'], '/opt/b/bin')
            self.assertNotIn('TURBOREL_BIN', self.b.label_env(p, 'a'))
            self.assertIn('TURBOREL_BIN_B_2', self.b.path_vars())
            self.assertEqual(self.b.public('/opt/b/bin/turboreld'), 'TURBOREL_BIN_B_2/turboreld')

    def test_labels_that_share_programs_are_refused(self):
        p = self.load('a = {system = "turborel", version = "0.1.0"}\nb = {system = "turborel", version = "0.2.0"}\n'
                      'c = {system = "turborel", version = "0.2.0"}\n')
        with mock.patch.object(self.b, 'resolved_paths', lambda plan, lb: 'TURBOREL_BIN=/x'):
            probs = self.b.shared_install_problems(p)
        # b and c are one version alike, an A/A pair, and may share them.
        self.assertEqual(len(probs), 2, probs)
        self.assertIn('a and b run other versions or commits of turborel from the same TURBOREL_BIN, TURBOREL_SRC; '
                      'give b its own, as TURBOREL_BIN_B, TURBOREL_SRC_B', probs[0])
        paths = {'a': 'TURBOREL_BIN=/x', 'b': 'TURBOREL_BIN=/y', 'c': 'TURBOREL_BIN=/y'}
        with mock.patch.object(self.b, 'resolved_paths', lambda plan, lb: paths[lb]):
            self.assertEqual(self.b.shared_install_problems(p), [])

    def test_the_adapter_resolves_a_label_path(self):
        p = self.load('"t-2" = {system = "turborel", version = "0.2.0"}\n')
        with mock.patch.dict(os.environ, {'TURBOREL_BIN_T_2': '/opt/t2', 'TURBOREL_SRC_T_2': '/src/t2'}):
            self.assertEqual(self.b.resolved_paths(p, 't-2'), 'TURBOREL_BIN=/opt/t2\nTURBOREL_SRC=/src/t2')

    def test_bad_entries_are_refused(self):
        self.assertIn('takes no colour', self.refused('a = {system = "turborel", version = "1", colour = "red"}\n'))
        self.assertIn('is not letters', self.refused('"a b" = {system = "turborel", version = "1"}\n'))
        self.assertIn('no system nope', self.refused('nope = "1"\n'))
        self.assertIn('differ only in case', self.refused('"a-1" = {system = "turborel", version = "1"}\n'
                                                          '"a.1" = {system = "turborel", version = "2"}\n'))
        self.assertIn('base turborel is not among', self.refused('"t-1" = {system = "turborel", version = "1"}\n', 'base = "turborel"\n'))
        with self.assertRaises(SystemExit) as e:
            self.b.load_plan(plan_file(HEAD + '[host]\n[systems]\n"t-1" = {system = "turborel", version = "1"}\n' + PARAMS +
                                       '[reuse]\nturborel = "r"\n'))
        self.assertIn('reuse names turborel', str(e.exception))

    def test_settings_have_a_table_for_each_label(self):
        p = self.b.load_plan(os.path.join(ROOT, 'runs', 'compare', 'sysbench-turborel-versions.toml'))
        with tempfile.TemporaryDirectory() as d:
            self.b.write_settings(p, d, 'a test host')
            s = open(os.path.join(d, 'SETTINGS.md')).read()
        self.assertIn('## Turborel 0.1.0 (turborel-0.1.0; systems/turborel/conf/', s)
        self.assertIn('## Turborel 0.2.0 (turborel-0.2.0; systems/turborel/conf/', s)


class Units(unittest.TestCase):
    def test_a_label_names_the_data(self):
        rc, out, err = bash('ddir "$LABEL" "$SYSTEM_VERSION" ds', env=dict(SYSTEM='turborel', SYSTEM_LABEL='t-2', SYSTEM_VERSION='0.2.0'))
        self.assertEqual(rc, 0, err)
        self.assertTrue(out.strip().endswith('/data/t-2-0.2.0-ds'), out)
        rc, out, err = bash('ddir "$LABEL" "$SYSTEM_VERSION" ds', env=dict(SYSTEM='turborel', SYSTEM_VERSION='0.2.0'))
        self.assertTrue(out.strip().endswith('/data/turborel-0.2.0-ds'), out)

    def test_the_prewarm_choice_counts_each_label(self):
        work = tempfile.mkdtemp()
        os.makedirs(os.path.join(work, 'snap'))
        for name, n in (('a-1.0-ds', 2 << 20), ('b-2.0-ds', 3 << 20)):
            with open(os.path.join(work, 'snap', name + '.relbytes'), 'w') as f:
                f.write('%d\n' % n)
        env = dict(BENCH_SYSTEMS='a:turborel=1.0 b:turborel=2.0', RUN_DIR=os.path.join(work, 'r'))
        rc, out, err = bash('f=$(prewarm_choose ds); cat "$f"', env=env, work=work)
        self.assertEqual(rc, 0, err)
        self.assertIn('bytes a %d' % (2 << 20), out)
        self.assertIn('bytes b %d' % (3 << 20), out)
        self.assertIn('(b, 3 MiB)', out)


if __name__ == '__main__':
    unittest.main()
