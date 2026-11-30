"""The shared shell helpers of lib/common.sh, run in bash with a made-up
system, so no server is needed. Each test is of one rule a unit relies on
to fail or to record the right thing."""
import os, re, subprocess, sys, tempfile, textwrap, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def text(path):
    with open(path) as f:
        return f.read()


def bash(script, env=None, work=None):
    """Run script after sourcing lib/common.sh, its status and output."""
    e = dict(os.environ, BENCH_ROOT=ROOT, BENCH_WORK=work or tempfile.mkdtemp(), SYSTEM='', BENCHMARK='')
    e.pop('SYSTEM')
    e.update(env or {})
    r = subprocess.run(['bash', '-c', 'set -euo pipefail; source "$BENCH_ROOT/lib/common.sh"\n' + textwrap.dedent(script)],
                       env=e, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class VuErrors(unittest.TestCase):
    LOG = textwrap.dedent('''\
        Vuser 1:Beginning rampup time of 1 minutes
        Vuser 2:New Order : turborel: SQLCODE -911 (SQLSTATE TB911): the transaction conflicted
        Vuser 3:Payment : turborel: SQLSTATE 40001: could not serialize
        Vuser 4:ERROR:  deadlock detected
        Vuser 5:New Order Procedure Error set RAISEERROR for Details
        Vuser 6:Query Failed : select 1
        Vuser 1:Rampup complete, Taking start Transaction Count.
        Vuser 1:TEST RESULT : System achieved 100 NOPM from 200 Turborel TPM
        ''')

    def test_both_drivers_counted(self):
        with tempfile.NamedTemporaryFile('w', suffix='.log', delete=False) as f:
            f.write(self.LOG)
        rc, out, err = bash('vu_errors %s' % f.name)
        os.unlink(f.name)
        self.assertEqual((rc, out.strip()), (0, '5'), err)

    def test_extract_uses_the_same_pattern(self):
        sh = re.search(r"^VU_ERROR_RE='([^']*)'", text(os.path.join(ROOT, 'lib', 'common.sh')), re.M).group(1)
        py = re.search(r"^VU_ERROR = re\.compile\(r'([^']*)'", text(os.path.join(ROOT, 'plot', 'extract.py')), re.M).group(1)
        self.assertEqual(sh.replace('[0-9]', r'\d'), py.replace('[0-9]', r'\d'))


class Checkpoints(unittest.TestCase):
    def run_ckpt(self, count, a, b, writes, period, minimum=0):
        work = tempfile.mkdtemp()
        man = self.man = os.path.join(work, 'manifest.txt')
        return bash('''
            SYSTEM=test; sys_ckpt_count() { echo "%s"; }
            ckpt_into %s %s %s "test window" %s
            ''' % (count, man, a, b, writes), env=dict(CKPT_PERIOD=str(period), SYS_CKPT_MIN_PERIOD=str(minimum)), work=work)

    def test_planned_window_without_one_fails(self):
        rc, _, err = self.run_ckpt('0', 100, 160, 'yes', 30)
        self.assertEqual(rc, 1)
        self.assertIn('no checkpoint', err)

    def test_planned_window_with_one_passes(self):
        self.assertEqual(self.run_ckpt('1', 100, 160, 'yes', 30)[0], 0)

    def test_a_window_that_only_reads_is_not_planned(self):
        self.assertEqual(self.run_ckpt('0', 100, 160, 'no', 30)[0], 0)
        self.assertIn('checkpoint_planned: no, the window writes nothing', text(self.man))

    def test_a_window_shorter_than_the_system_minimum_is_not_planned(self):
        self.assertEqual(self.run_ckpt('0 wal 0', 100, 110, 'yes', 5, minimum=30)[0], 0)
        self.assertIn("checkpoint_planned: no, the window's 10 s are shorter than the 30 s checkpoint period", text(self.man))


class Durability(unittest.TestCase):
    def check(self, lines):
        work = tempfile.mkdtemp()
        man = os.path.join(work, 'manifest.txt')
        with open(man, 'w') as f:
            f.write(lines)
        return bash('SYSTEM=test SYS_DURABILITY="fsync=on synchronous_commit=on"; durability_check %s' % man, work=work)

    def test_matching_settings_pass(self):
        self.assertEqual(self.check('setting fsync: on\nsetting synchronous_commit: on\n')[0], 0)

    def test_a_different_value_fails(self):
        rc, _, err = self.check('setting fsync: on\nsetting synchronous_commit: off\n')
        self.assertEqual(rc, 1)
        self.assertIn('synchronous_commit is off', err)

    def test_a_missing_setting_fails(self):
        rc, _, err = self.check('setting fsync: on\n')
        self.assertEqual(rc, 1)
        self.assertIn('not reported', err)


class SideStop(unittest.TestCase):
    def test_a_helper_that_died_fails_with_a_message(self):
        rc, _, err = bash('SYSTEM=test; (exit 3) & p=$!; sleep 0.2; side_stop "the pacer" $p')
        self.assertEqual(rc, 1)
        self.assertIn('the pacer ended before its step did (exit 3)', err)

    def test_a_live_helper_is_stopped(self):
        rc, _, err = bash('SYSTEM=test; sleep 30 & p=$!; side_stop "the pacer" $p')
        self.assertEqual(rc, 0, err)


class Prewarm(unittest.TestCase):
    def choose(self, sizes, reused=''):
        work = tempfile.mkdtemp()
        os.makedirs(os.path.join(work, 'snap'))
        for s, n in sizes.items():
            with open(os.path.join(work, 'snap', '%s-1.0-ds.relbytes' % s), 'w') as f:
                f.write('%d\n' % n)
        systems = ' '.join('%s=1.0' % s for s in sizes)
        rc, out, err = bash('f=$(prewarm_choose ds); cat "$f"', env=dict(BENCH_SYSTEMS=systems, BENCH_REUSED_BYTES=reused,
                                                                          RUN_DIR=os.path.join(work, 'r')), work=work)
        self.assertEqual(rc, 0, err)
        return out

    def test_one_choice_from_the_largest(self):
        out = self.choose({'a': 2 << 20, 'b': 1 << 60})
        self.assertIn('decision: drop', out)
        self.assertIn('(b, ', out)

    def test_small_data_is_read(self):
        self.assertIn('decision: read', self.choose({'a': 2 << 20, 'b': 3 << 20}))

    def test_a_reused_system_counts(self):
        out = self.choose({'a': 2 << 20}, reused='ds=%d other=5' % (1 << 60))
        self.assertIn('decision: drop', out)
        self.assertIn('(reused, ', out)


class SnapSize(unittest.TestCase):
    def test_a_size_is_read_beside_the_running_server(self):
        # An older snapshot has no size kept beside it, and the run's first
        # prewarm asks for it after its own server has started.
        work = tempfile.mkdtemp()
        snap = os.path.join(work, 'snap', 'turborel-1.0-ds')
        os.makedirs(snap)
        with open(os.path.join(snap, 'data'), 'wb') as f:
            f.write(b'x' * 4096)
        os.makedirs(os.path.join(work, 'run'))
        with open(os.path.join(work, 'run', 'turborel.state'), 'w') as f:
            f.write('PID=1\n')
        rc, out, err = bash('f=$(prewarm_choose ds); cat "$f"', env=dict(SYSTEM='turborel', SYSTEM_VERSION='1.0', BENCH_SYSTEMS='turborel=1.0',
                                                                          RUN_DIR=os.path.join(work, 'r')), work=work)
        self.assertEqual(rc, 0, err)
        self.assertIn('bytes turborel 4096', out)
        self.assertTrue(os.path.exists(snap + '.relbytes'))


class PublicPath(unittest.TestCase):
    def test_paths_are_made_public(self):
        work = tempfile.mkdtemp()
        rc, out, _ = bash('public_path "$BENCH_ROOT/systems/x/conf.toml"; public_path "$WORK/data/pg-1-ds"; public_path /home/someone/bin/turboreld',
                          work=work)
        self.assertEqual(out.split(), ['systems/x/conf.toml', 'work/data/pg-1-ds', 'turboreld'])


class WaitIdle(unittest.TestCase):
    def test_a_gone_server_fails(self):
        p = subprocess.Popen(['true'])
        p.wait()
        r = subprocess.run(['bash', os.path.join(ROOT, 'lib', 'wait-idle.sh'), str(p.pid)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn('server gone', r.stderr)


if __name__ == '__main__':
    unittest.main()
