"""The analytic session runners and the ClickBench converter, against made
up servers and inputs. A ClickHouse error that comes back with status 200
is an error, a Turborel query whose commit fails is an error, Turborel's
rows are decoded after the clock stops, and tsv2csv refuses what it cannot
convert whole."""
import http.server, os, shutil, struct, subprocess, sys, tempfile, threading, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeClickHouse(http.server.BaseHTTPRequestHandler):
    replies = {}
    seen = []

    def do_POST(self):
        sql = self.rfile.read(int(self.headers['Content-Length'])).decode()
        FakeClickHouse.seen.append(self.path)
        status, headers, body = FakeClickHouse.replies[sql]
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class ClickHouseSession(unittest.TestCase):
    def test_null_empty_and_a_text_backslash_n(self):
        # The fake writes NULL as the sentinel the runner asked for.
        import urllib.parse

        class Nulls(FakeClickHouse):
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                null = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)['format_csv_null_representation'][0]
                body = ('%s,"","\\N","a,b"\n' % null).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        srv = http.server.HTTPServer(('127.0.0.1', 0), Nulls)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'q'))
        with open(os.path.join(d, 'q', 'q01.sql'), 'w') as f:
            f.write('select 1\n')
        subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'systems', 'clickhouse', 'qsession.py'), str(srv.server_port), 'db', os.path.join(d, 'q'),
                        '0', os.path.join(d, 'rows'), '10'], capture_output=True, text=True, timeout=60)
        srv.shutdown()
        with open(os.path.join(d, 'rows', 'q01.p1')) as f:
            self.assertEqual(f.read(), '\\N,"",\\\\N,"a,b"\n')
        shutil.rmtree(d, ignore_errors=True)


    def test_errors_with_status_200(self):
        FakeClickHouse.replies = {
            'select 1': (200, {}, b'1\n'),
            'select 2': (200, {'X-ClickHouse-Exception-Code': '241'}, b'1\n'),
            'select 3': (200, {}, b'1\nCode: 241. DB::Exception: Memory limit exceeded\n'),
        }
        srv = http.server.HTTPServer(('127.0.0.1', 0), FakeClickHouse)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        d = tempfile.mkdtemp()
        q = os.path.join(d, 'q')
        os.makedirs(q)
        for i in (1, 2, 3):
            with open(os.path.join(q, 'q%02d.sql' % i), 'w') as f:
                f.write('select %d;\n' % i)
        r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'systems', 'clickhouse', 'qsession.py'), str(srv.server_port), 'db', q,
                            '1', os.path.join(d, 'rows'), '10'], capture_output=True, text=True, timeout=60)
        srv.shutdown()
        got = {l.split()[1]: l.split()[4] for l in r.stdout.splitlines() if l.startswith('Q ') and l.split()[3] == '1'}
        self.assertNotIn(got['q01'], ('ERROR', 'TIMEOUT'))
        self.assertEqual((got['q02'], got['q03']), ('ERROR', 'ERROR'))
        self.assertTrue(all('wait_end_of_query=1' in p for p in FakeClickHouse.seen))
        # Decimals print at their scale, trailing zeros kept.
        self.assertTrue(all('output_format_decimal_trailing_zeros=1' in p for p in FakeClickHouse.seen))
        shutil.rmtree(d, ignore_errors=True)


# A stand-in for the Tcl client of the HammerDB fork. It replays the
# frames of one query, a column description, one batch of two rows and its
# Complete, and fails a commit when COMMIT_FAILS is set.
STUB = r'''
namespace eval turborel { variable conn; variable frames {} }
proc turborel::connect {args} {
    variable conn; set conn(h,columns) {}
    set conn(h,null) [expr {[dict exists $args -nullvalue] ? [dict get $args -nullvalue] : ""}]
    return h
}
proc turborel::exec {h sql args} {
    if {$sql eq "COMMIT" && [info exists ::env(COMMIT_FAILS)]} { error "turborel: SQLSTATE 40001: could not commit" }
    return 0
}
proc turborel::commit {h} { return [exec $h COMMIT] }
proc turborel::rollback {h} { return 0 }
proc turborel::close {h} { }
proc turborel::Query {h sql commit} {
    variable frames
    if {[info exists ::env(NULL_ROWS)]} {
        set b [binary format iu 3][binary format iu 1][binary format a1 n][binary format iu 1][binary format a1 e][binary format iu 1][binary format a1 b]
    } else {
        set b [binary format iu 2][binary format iu 1][binary format a1 x][binary format iu 1][binary format a1 y]
    }
    set frames [list [list D ""] [list B $b] [list K ""]]
}
proc turborel::Frame {h} {
    variable frames
    set f [lindex $frames 0]; set frames [lrange $frames 1 end]
    return $f
}
proc turborel::Columns {bv ov} { return {} }
proc turborel::Complete {h bv ov} { return 2 }
proc turborel::Failure {h bv ov} { return {} }
proc turborel::Raise {h f} { error raised }
proc turborel::Lost {h why} { error $why }
# One value: its tag is skipped, and the next byte is the value, n a NULL,
# e the empty string and b the text \N.
proc turborel::Value {bv ov null} {
    upvar 1 $bv b $ov o
    set v [string index $b $o]; incr o
    return [string map [list n $null e "" b "\\N"] $v]
}
package provide turborel 1.0
'''


@unittest.skipUnless(shutil.which('tclsh'), 'no tclsh')
class TurborelSession(unittest.TestCase):
    def run_session(self, env, passes='1'):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'turborel-1.0.tm'), 'w') as f:
            f.write(STUB)
        q = os.path.join(d, 'q')
        os.makedirs(q)
        with open(os.path.join(q, 'q01.sql'), 'w') as f:
            f.write('select x from t;\n')
        r = subprocess.run(['tclsh', os.path.join(ROOT, 'systems', 'turborel', 'qsession.tcl'), '1', 'U', q, passes, os.path.join(d, 'rows'), '10'],
                           env=dict(os.environ, TURBOREL_TM_DIR=d, **env), capture_output=True, text=True, timeout=60)
        rows = open(os.path.join(d, 'rows', 'q01.p1')).read() if os.path.exists(os.path.join(d, 'rows', 'q01.p1')) else None
        shutil.rmtree(d, ignore_errors=True)
        return r, rows

    def test_rows_decoded_after_the_clock(self):
        r, rows = self.run_session({})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(rows, 'x\ny\n')
        self.assertRegex(r.stdout, r'Q q01 pass 1 [0-9.]+ ')

    def test_null_and_the_empty_string_are_told_apart(self):
        r, rows = self.run_session({'NULL_ROWS': '1'})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(rows, '\\N\n""\n\\\\N\n')

    def test_an_untimed_pass_keeps_its_rows(self):
        r, rows = self.run_session({}, passes='0')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(rows, 'x\ny\n')
        self.assertRegex(r.stdout, r'Q q01 pass 0 [0-9.]+ ')

    def test_a_failed_commit_fails_the_query(self):
        r, rows = self.run_session({'COMMIT_FAILS': '1'})
        self.assertIn('Q q01 pass 1 ERROR', r.stdout)
        self.assertIn('its commit failed', r.stderr)
        self.assertEqual(rows, '')


@unittest.skipUnless(shutil.which('cc'), 'no C compiler')
class Tsv2Csv(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.d, 'tsv2csv')
        subprocess.run(['cc', '-O2', '-o', cls.exe, os.path.join(ROOT, 'benchmarks', 'clickbench', 'tsv2csv.c')], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def conv(self, data):
        return subprocess.run([self.exe], input=data, capture_output=True)

    def test_a_null_fails(self):
        r = self.conv(b'1\t\\N\t3\n')
        self.assertEqual(r.returncode, 2)
        self.assertIn(b'column 2 is \\N', r.stderr)

    def test_quotes_and_empty(self):
        r = self.conv(b'a"b\t\tc,d\n')
        self.assertEqual((r.returncode, r.stdout), (0, b'"a""b","","c,d"\n'))

    def test_a_long_record_of_quotes_is_converted_whole(self):
        n = (1 << 22) - 2
        r = self.conv(b'"' * n + b'\n')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout), 2 * n + 3)


if __name__ == '__main__':
    unittest.main()
