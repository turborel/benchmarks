"""No private path, host name or address reaches a result. The kernel
command line loses the parameters that name the machine, the run's
manifest keeps no private path, and mon.sh's manifest.txt, written on this
machine for a made-up system, holds neither."""
import importlib.machinery, json, os, shutil, socket, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from hosts import collect  # noqa: E402


def bench():
    sys.argv = ['bench']
    return importlib.machinery.SourceFileLoader('bench_runner', os.path.join(ROOT, 'bench')).load_module()


class Cmdline(unittest.TestCase):
    def test_machine_parameters_are_dropped(self):
        line = ('BOOT_IMAGE=/vmlinuz root=/dev/md2 rd.luks.uuid=0123 rd.luks.name=abc=root ip=10.1.2.3::10.1.2.1:255.255.255.0:box:eth0:none '
                'hostname=box7 nfsroot=10.1.2.4:/srv resume=/dev/sda2 quiet isolcpus=0-7 nohz_full=0-7 Root=/dev/x')
        self.assertEqual(collect.cmdline(line), 'quiet isolcpus=0-7 nohz_full=0-7')

    def test_only_tuning_parameters_are_kept(self):
        line = ('systemd.hostname=box7 rd.lvm.vg=vg-box7 BOOTIF=01-aa-bb-cc-dd-ee-ff netroot=iscsi:10.1.2.5::::iqn.2026-01.box:disk '
                'rd.iscsi.initiator=iqn.2026-01.box:init nameserver=10.1.2.1 mitigations=off transparent_hugepage=never '
                'intel_pstate=disable hugepages=1024 rcu_nocbs=0-7 console=ttyS0 somevendor.flag=1')
        self.assertEqual(collect.cmdline(line), 'mitigations=off transparent_hugepage=never intel_pstate=disable hugepages=1024 rcu_nocbs=0-7')

    def test_any_uuid_is_dropped(self):
        self.assertEqual(collect.cmdline('rd.lvm.uuid=x foo=UUID=1 quiet'), 'quiet')
        self.assertEqual(collect.cmdline('isolcpus=0123abcd-0123-0123-0123-0123456789ab quiet'), 'quiet')


class Mounts(unittest.TestCase):
    def test_options_that_name_a_server_are_dropped(self):
        opts = 'rw,relatime,vers=4.2,addr=10.1.2.3,clientaddr=10.1.2.9,server=nas7,uuid=0123,proto=tcp,x=10.0.0.1'
        self.assertEqual(collect.mount_options(opts), 'rw,relatime,vers=4.2,proto=tcp')


class UnitLog(unittest.TestCase):
    def test_the_kept_log_shows_no_machine_paths(self):
        import importlib.machinery
        sys.argv = ['bench']
        b = importlib.machinery.SourceFileLoader('bench_leaks', os.path.join(ROOT, 'bench')).load_module()
        d = tempfile.mkdtemp()
        b.WORK, run_dir = os.path.join(d, 'w'), os.path.join(d, 'res', 'r1')
        p = os.path.join(d, 'u.log')
        with open(p, 'w') as f:
            f.write('see %s/raw/x/client.log, data %s/data/y, %s/lib/x.sh\n' % (run_dir, b.WORK, b.ROOT))
        b.public_log(p, run_dir)
        self.assertEqual(open(p).read(), 'see results/r1/raw/x/client.log, data work/data/y, ./lib/x.sh\n')
        # A failure names the tool and source directories by their variables.
        env = dict(HOME=os.path.join(d, 'home'), TURBOREL_BIN=os.path.join(d, 'home', 'bin', 'tr'), TURBOREL_SRC=os.path.join(d, 'src', 'turborel'),
                   HAMMERDB=os.path.join(d, 'home', 'HammerDB'), HAMMERDB_SRC=os.path.join(d, 'home', 'HammerDB-src'))
        with open(p, 'w') as f:
            f.write('%(TURBOREL_BIN)s/turboreld is older than abc, the HEAD of TURBOREL_SRC %(TURBOREL_SRC)s\n'
                    'no driver %(HAMMERDB_SRC)s/src/x.tcl, nor %(HAMMERDB)s/hammerdbcli, in %(HOME)s/.cache\n' % env)
        with mock.patch.dict(os.environ, env):
            b.public_log(p, run_dir)
        self.assertEqual(open(p).read(), '$TURBOREL_BIN/turboreld is older than abc, the HEAD of TURBOREL_SRC $TURBOREL_SRC\n'
                                         'no driver $HAMMERDB_SRC/src/x.tcl, nor $HAMMERDB/hammerdbcli, in $HOME/.cache\n')
        shutil.rmtree(d, ignore_errors=True)

    def test_log_lines_show_public_paths(self):
        work = tempfile.mkdtemp()
        r = subprocess.run(['bash', '-c', 'source "$BENCH_ROOT/lib/common.sh"; log "restored $WORK/data/x, config $BENCH_ROOT/systems/x/c.toml"'],
                           env=dict(os.environ, BENCH_ROOT=ROOT, BENCH_WORK=work), capture_output=True, text=True)
        self.assertRegex(r.stdout, r'^\d\d:\d\d:\d\d restored work/data/x, config systems/x/c.toml$')
        shutil.rmtree(work, ignore_errors=True)


class ManifestPaths(unittest.TestCase):
    def test_private_paths_become_public(self):
        b = bench()
        env = dict(TURBOREL_BIN='/data/x/bin/turborel-current', HAMMERDB_SRC='/data/x/tools/HammerDB-src', HOME='/home/someone')
        m = {'a': os.path.join(b.ROOT, 'systems', 'turborel', 'conf', 'tpcc.toml'), 'b': ['/data/x/bin/turborel-current/turboreld'],
             'c': {'d': '/data/x/tools/HammerDB-src'}, 'e': os.path.join(b.WORK, 'data', 'pg-19-ds'), 'f': '/home/someone/turborel'}
        out = json.dumps(b.public(m, env))
        for p in ('/data/x', '/home/someone', b.ROOT, b.WORK):
            self.assertNotIn(p, out)
        self.assertIn('systems/turborel/conf/tpcc.toml', out)
        self.assertIn('TURBOREL_BIN/turboreld', out)
        self.assertIn('work/data/pg-19-ds', out)


@unittest.skipUnless(all(shutil.which(t) for t in ('pidstat', 'iostat', 'vmstat', 'mpstat', 'setpriv', 'taskset', 'findmnt')),
                     'sysstat, setpriv, taskset or findmnt is missing')
class MonManifest(unittest.TestCase):
    def test_no_leak_in_manifest_txt(self):
        t = tempfile.mkdtemp()
        root = os.path.join(t, 'suite')
        for d in ('lib', 'hosts'):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(root, d))
        os.makedirs(os.path.join(root, 'systems', 'fake'))
        with open(os.path.join(root, 'systems', 'fake', 'adapter.sh'), 'w') as f:
            f.write('PROCNAMES="sleep"\nsys_settings() { echo "setting durable: yes"; }\nSYS_DURABILITY="durable=yes"\n')
        work = os.path.join(t, 'work')
        os.makedirs(os.path.join(work, 'run'))
        conf = os.path.join(root, 'systems', 'fake', 'adapter.sh')
        srv = subprocess.Popen(['sleep', '60'])
        try:
            with open(os.path.join(work, 'run', 'fake.state'), 'w') as f:
                f.write('SYSTEM=fake\nVERSION="1.0"\nPID=%d\nPROCNAME=sleep\nCONFFILE=%s\nDATADIR=%s\nCOMMIT=\n'
                        % (srv.pid, conf, os.path.join(work, 'data', 'fake-1.0-ds')))
            out = os.path.join(t, 'out')
            env = dict(os.environ, BENCH_ROOT=root, BENCH_WORK=work, SYSTEM='fake', BENCHMARK='test', MON_CAP='30')
            r = subprocess.run(['bash', os.path.join(root, 'lib', 'mon.sh'), out, '--', '/bin/echo', os.path.join(root, 'lib', 'clean.sh'), os.path.join(work, 'x')],
                               env=env, capture_output=True, text=True)
        finally:
            srv.kill()
            srv.wait()
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(os.path.join(out, 'manifest.txt')).read()
        h = socket.gethostname()
        for v in (t, os.path.expanduser('~'), h, h.split('.')[0]):
            if len(v) > 2:
                self.assertNotIn(v, text)
        self.assertIsNone(collect.IPV4.search(text))
        self.assertIn('conf_file:   systems/fake/adapter.sh', text)
        self.assertIn('data_dir:    work/data/fake-1.0-ds', text)
        fs = next(l for l in text.splitlines() if l.startswith('fs:'))
        self.assertEqual(fs.split(None, 1)[1], collect.scrub('%(path_fs)s %(mount_options)s' % collect.mount(work)))
        self.assertIn('command:     echo lib/clean.sh work/x', text)
        shutil.rmtree(t, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
