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


class RelationFiles(unittest.TestCase):
    """A file listed and then removed by the running server, as PostgreSQL
    removes global/pg_internal.init when it starts, is passed over; a file
    that is there and cannot be read still fails the step."""

    def run_with(self, script):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'a'), 'wb') as f:
            f.write(b'x' * 1000)
        return bash('SYSTEM=test; sys_relation_files() { printf "%s\\n" "$1/a" "$1/gone"; }\n' + script.replace('DIR', d))

    def test_a_vanished_file_is_passed_over_when_sized(self):
        rc, out, err = self.run_with('relation_bytes DIR')
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip(), '1000')

    def test_a_vanished_file_is_passed_over_when_read(self):
        rc, _, err = self.run_with('read_relation_files DIR')
        self.assertEqual(rc, 0, err)

    @unittest.skipIf(os.geteuid() == 0, 'root reads any file')
    def test_an_unreadable_file_fails(self):
        rc, _, err = self.run_with('chmod 000 DIR/a; read_relation_files DIR')
        self.assertNotEqual(rc, 0)
        self.assertIn('could not read', err)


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


class NopmAnchor(unittest.TestCase):
    def test_the_anchor_is_the_first_growth_past_the_first_number(self):
        # A failed first sample does not stand for the starting sum.
        awk = re.search(r"A=\$\(awk '([^']*)'", text(os.path.join(ROOT, 'benchmarks', 'tpcc', 'hammerdb', 'unit.sh'))).group(1)
        log = '10.0 error\n11.0 500\n12.0 500\n13.0 503\n'
        r = subprocess.run(['awk', awk], input=log, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), '13.0')


class TurborelCommit(unittest.TestCase):
    """The commit Turborel's binaries are taken to be built from."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.src, self.bin = os.path.join(self.d, 'src'), os.path.join(self.d, 'bin')
        os.makedirs(self.src); os.makedirs(self.bin)
        g = ['git', '-C', self.src, '-c', 'user.name=t', '-c', 'user.email=t@t']
        subprocess.run(['git', 'init', '-q', self.src], check=True)
        with open(os.path.join(self.src, 'f'), 'w') as f:
            f.write('1\n')
        subprocess.run(g + ['add', 'f'], check=True)
        subprocess.run(g + ['commit', '-qm', 'c', '--date', '2000-01-01T00:00:00'], check=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE='2000-01-01T00:00:00'))
        self.head = subprocess.run(['git', '-C', self.src, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        open(os.path.join(self.bin, 'turboreld'), 'w').close()
        self.env = dict(SYSTEM='turborel', SYSTEM_VERSION='1.0', TURBOREL_SRC=self.src, TURBOREL_BIN=self.bin)

    def commit(self, pin=''):
        return bash('sys_commit %s' % pin, env=self.env)

    def test_a_clean_tree_gives_its_head(self):
        rc, out, err = self.commit()
        self.assertEqual((rc, out.strip()), (0, self.head), err)

    def test_a_dirty_tree_fails(self):
        with open(os.path.join(self.src, 'f'), 'w') as f:
            f.write('2\n')
        rc, _, err = self.commit()
        self.assertEqual(rc, 1)
        self.assertIn('has changes beside its HEAD', err)

    def test_a_pinned_commit_needs_the_build_file(self):
        rc, _, err = self.commit(self.head)
        self.assertEqual(rc, 1)
        self.assertIn('needs a BUILD file', err)
        with open(os.path.join(self.bin, 'BUILD'), 'w') as f:
            f.write('commit: %s\n' % self.head)
        rc, out, err = self.commit(self.head)
        self.assertEqual((rc, out.strip()), (0, self.head), err)


class ProcNames(unittest.TestCase):
    def test_clickhouse_is_matched_by_both_names(self):
        # The single binary runs as clickhouse server, or as
        # clickhouse-server through its link, and either is a stray server.
        m = re.search(r'^PROCNAMES="(.*)"$', text(os.path.join(ROOT, 'systems', 'clickhouse', 'adapter.sh')), re.M)
        self.assertEqual(set(m.group(1).split()), {'clickhouse', 'clickhouse-server'})


class SnapSize(unittest.TestCase):
    def setUp(self):
        # An older snapshot has no size kept beside it.
        self.work = tempfile.mkdtemp()
        self.snap = os.path.join(self.work, 'snap', 'turborel-1.0-ds')
        os.makedirs(self.snap)
        with open(os.path.join(self.snap, 'data'), 'wb') as f:
            f.write(b'x' * 4096)
        os.makedirs(os.path.join(self.work, 'run'))
        self.env = dict(SYSTEM='turborel', SYSTEM_VERSION='1.0', BENCH_SYSTEMS='turborel=1.0', RUN_DIR=os.path.join(self.work, 'r'))

    def test_the_choice_reads_an_older_snapshot(self):
        rc, out, err = bash('f=$(prewarm_choose ds); cat "$f"', env=self.env, work=self.work)
        self.assertEqual(rc, 0, err)
        self.assertIn('bytes turborel 4096', out)
        self.assertTrue(os.path.exists(self.snap + '.relbytes'))

    def test_a_size_is_read_beside_the_running_server(self):
        with open(os.path.join(self.work, 'run', 'turborel.state'), 'w') as f:
            f.write('PID=1\n')
        rc, out, err = bash('"$LIB/snap.sh" size ds', env=self.env, work=self.work)
        self.assertEqual((rc, out.strip()), (0, '4096'), err)

    def test_no_choice_while_a_server_runs(self):
        with open(os.path.join(self.work, 'run', 'turborel.state'), 'w') as f:
            f.write('PID=1\n')
        rc, _, err = bash('"$LIB/prewarm-choose.sh" ds', env=self.env, work=self.work)
        self.assertEqual(rc, 1)
        self.assertIn('a server runs (turborel)', err)

    def test_prewarm_needs_the_runner_choice(self):
        rc, _, err = bash('prewarm ds "$WORK/data"', env=self.env, work=self.work)
        self.assertEqual(rc, 1)
        self.assertIn('no prewarm choice for ds', err)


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
