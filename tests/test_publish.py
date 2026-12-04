"""A run's results are committed, so lib/publish.py finds anything in them
that names the machine, gzipped or not, and packs the large files in a
form the suite reads back. The files here are made up."""
import gzip, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lib import publish  # noqa: E402


def put(path, text, packed=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with (gzip.open(path, 'wt') if packed else open(path, 'w')) as f:
        f.write(text)


class Check(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.run = os.path.join(self.d, 'results', 'r1')
        put(os.path.join(self.run, 'manifest.json'), json.dumps(
            {'systems': {'c': {'version': '26.10.12.13'}}, 'tools': {'hammerdb': {'pgtcl': '3.1.0.2'}},
             'host': {'kernel': '10.20.30.40'}}))

    def tearDown(self):
        shutil.rmtree(self.d)

    def found(self, rel, text, names=('box7',), packed=False):
        p = os.path.join(self.run, rel)
        put(p, text, packed)
        return [(line, what) for _, line, what in publish.check([p], list(names))]

    def test_each_kind_is_found_by_its_line(self):
        text = ('ok\nlisten 10.1.2.3\nvia 2001:db8::7\nlink fe80::1%eth0\nmac aa:bb:cc:dd:ee:ff\n'
                'id 0123abcd-0123-0123-0123-0123456789ab\nfrom /home/alice/x\nin /root/HammerDB\nran on box7.\n')
        self.assertEqual(sorted(self.found('SETTINGS.md', text)),
                         [(2, 'an IPv4 address'), (3, 'an IPv6 address'), (4, 'an IPv6 address'), (5, 'a MAC address'),
                          (6, 'a UUID'), (7, 'a home directory path'), (8, 'a home directory path'), (9, 'the host name')])

    def test_a_packed_file_is_read_through(self):
        self.assertEqual(self.found('raw/s/run1/pidstat.log.gz', 'a\nb 192.168.7.9\n', packed=True), [(2, 'an IPv4 address')])

    def test_what_names_no_machine_stands(self):
        text = ('listen_addresses = 127.0.0.1\nhost ::1 and :: and 0.0.0.0\nClickHouse 26.10.12.13\npgtcl 3.1.0.2\n'
                'at 12:30:45 on box70 and abox7 and box7x\nstd::vector ::tcl::x\nwork/data/root and site.ru/home/x\n'
                'PostgreSQL 17.6 and 1.2.3\n')
        self.assertEqual(self.found('raw/s/run1/server.conf', text), [])

    def test_a_version_of_the_host_record_stands_for_nothing(self):
        # Only a version the manifest records outside the host record
        # makes a dotted quad a version.
        self.assertEqual(self.found('versions/c.txt', 'kernel 10.20.30.40\n'), [(1, 'an IPv4 address')])

    def test_the_rows_of_a_dataset_are_looked_at_for_names_alone(self):
        rows = '"http://10.0.0.1/a","aa:bb:cc:dd:ee:ff"\n"/home/bob/f"\n"box7"\n'
        self.assertEqual(self.found('raw/s/sf1/run1/rows/q1.p1', rows), [(2, 'a home directory path'), (3, 'the host name')])

    def test_a_binary_file_is_looked_at_for_names_alone(self):
        # A PNG's bytes fall into address shapes by chance.
        png = '\x89PNG\r\n\x1a\n\0\0\0\rIHDR 12ab::cd:3 aa:bb:cc:dd:ee:ff\n/home/bob/x\n'
        self.assertEqual(self.found('plots/a.png', png), [(4, 'a home directory path')])

    def test_host_names_come_from_the_machine_and_the_environment(self):
        with mock.patch('socket.gethostname', return_value='box7.example.net'), \
                mock.patch.dict(os.environ, {'BENCH_HOST_NAMES': 'srv1 srv2'}):
            self.assertEqual(publish.host_names(), ['box7', 'box7.example.net', 'srv1', 'srv2'])
        with mock.patch('socket.gethostname', return_value='localhost'), mock.patch.dict(os.environ, {'BENCH_HOST_NAMES': ''}):
            self.assertEqual(publish.host_names(), [])

    def test_logs_are_left_out_and_the_command_fails_on_a_finding(self):
        put(os.path.join(self.run, 'logs', '001-x.log'), 'from 10.1.2.3\n')
        put(os.path.join(self.run, 'units.log'), 'from 10.1.2.3\n')
        self.assertEqual(publish.files_under([self.run]), [os.path.join(self.run, 'manifest.json')])
        put(os.path.join(self.run, 'plots', 'a.svg'), '<text>10.1.2.3</text>\n')
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'lib', 'publish.py'), 'check', self.run],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn('plots/a.svg:1: an IPv4 address', r.stdout)
        self.assertNotIn('10.1.2.3', r.stdout)


class Pack(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.run = os.path.join(self.d, 'r1')
        self.big = 'x,' * 200 + '\n'
        put(os.path.join(self.run, 'manifest.json'), '{"a": "%s"}' % ('y' * 500))
        put(os.path.join(self.run, 'raw', 's', 'run1', 'rows', 'q1.p1'), self.big)
        put(os.path.join(self.run, 'raw', 's', 'run1', 'client.log'), 'small\n')
        put(os.path.join(self.run, 'logs', '001-x.log'), self.big)

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_large_files_are_packed_and_read_back(self):
        with mock.patch.object(publish, 'PACK_OVER', 100):
            packed, big = publish.pack(self.run)
            self.assertEqual((packed, big), (['raw/s/run1/rows/q1.p1'], []))
            q = os.path.join(self.run, 'raw', 's', 'run1', 'rows', 'q1.p1')
            first = open(q + '.gz', 'rb').read()
            # The manifest and the logs stay as they are.
            self.assertTrue(os.path.exists(os.path.join(self.run, 'manifest.json')))
            self.assertTrue(os.path.exists(os.path.join(self.run, 'logs', '001-x.log')))
            # Packing the same bytes again gives the same file, so git sees no change.
            os.remove(q + '.gz')
            put(q, self.big)
            publish.pack(self.run)
            self.assertEqual(open(q + '.gz', 'rb').read(), first)
        out = os.path.join(self.d, 'copy')
        publish.unpack_tree(os.path.join(self.run, 'raw', 's'), out)
        self.assertEqual(open(os.path.join(out, 'run1', 'rows', 'q1.p1')).read(), self.big)
        self.assertFalse(os.path.exists(os.path.join(out, 'run1', 'rows', 'q1.p1.gz')))
        self.assertEqual(open(os.path.join(out, 'run1', 'client.log')).read(), 'small\n')

    def test_a_file_over_githubs_limit_is_named(self):
        with mock.patch.object(publish, 'PACK_OVER', 100), mock.patch.object(publish, 'GITHUB_LIMIT', 10):
            self.assertEqual(publish.pack(self.run), (['raw/s/run1/rows/q1.p1'], ['raw/s/run1/rows/q1.p1.gz']))


if __name__ == '__main__':
    unittest.main()
