"""The reader of HammerDB's TPROC-H driver texts: validation texts, the parameters read back
from a set's log, the cross-system check and the column map."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, 'benchmarks', 'tpch', 'hammerdb', 'hdbsql.py')
sys.path.insert(0, os.path.dirname(H))
import hdbsql  # noqa: E402


def driver(d):
    """A driver of 22 texts, one placeholder per value the query takes."""
    lines = ['proc set_query { myposition } {', '    global sql']
    for n, vals in hdbsql.VALIDATION.items():
        body = ' and '.join("c%d = ':%d'" % (i, i) for i in range(1, len(vals) + 1))
        if n == 15:
            body = "create view revenue$myposition as select 1 from t where %s; select * from revenue$myposition order by 1; drop view revenue$myposition" % body
        else:
            body = 'select x from t where %s order by x' % body
        lines.append('    set sql(%d) "%s"' % (n, body))
    lines.append('}')
    p = os.path.join(d, 'olap.tcl')
    open(p, 'w').write('\n'.join(lines) + '\n')
    return p


def run(*a):
    return subprocess.run([sys.executable, '-I', H] + list(a), capture_output=True, text=True)


class Hdbsql(unittest.TestCase):
    def test_check_and_params(self):
        with tempfile.TemporaryDirectory() as d:
            src = driver(d)
            self.assertEqual(run('check', src, '10', os.path.join(d, 'q')).returncode, 0)
            q16 = open(os.path.join(d, 'q', 'q16.sql')).read()
            self.assertIn("c10 = '9'", q16)
            self.assertIn("c1 = 'Brand#45'", q16)
            self.assertIn('0.0000100000', open(os.path.join(d, 'q', 'q11.sql')).read())
            self.assertIn('revenue1', open(os.path.join(d, 'q', 'q15.sql')).read())
            log = os.path.join(d, 'set1-vu1.sql')
            with open(log, 'w') as f:
                f.write('-- seed 101\n')
                for n in range(1, 23):
                    f.write('-- q%d\n%s;\n' % (n, open(os.path.join(d, 'q', 'q%02d.sql' % n)).read()))
            r = run('params', src, log, os.path.join(d, 'p.json'))
            self.assertEqual(r.returncode, 0, r.stderr)
            p = json.load(open(os.path.join(d, 'p.json')))
            self.assertEqual(p['seed'], '101')
            self.assertEqual(p['params']['q22'], hdbsql.VALIDATION[22])
            with open(log, 'a') as f:
                f.write('-- q3\nselect y from u;\n')
            self.assertNotEqual(run('params', src, log, os.path.join(d, 'p.json')).returncode, 0)

    def test_split(self):
        # A set's log splits into one text per query, as the set ran it,
        # Q15's three statements kept together, for the untimed rows pass.
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, 'set1-vu0.sql')
            with open(log, 'w') as f:
                f.write('-- seed 7\n')
                for n in range(1, 23):
                    body = 'create view revenue0 as select 1;\nselect * from revenue0;\ndrop view revenue0;' if n == 15 else 'select %d;' % n
                    f.write('-- q%d\n%s\n' % (n, body))
            r = run('split', log, d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(os.path.join(d, 'q03.sql')).read(), 'select 3;\n')
            self.assertEqual(open(os.path.join(d, 'q15.sql')).read().count(';'), 3)
            with open(log, 'a') as f:
                f.write('-- q23\nselect 23;\n')
            self.assertIn('not 22', run('split', log, d).stderr)

    def test_same(self):
        with tempfile.TemporaryDirectory() as d:
            for s, v in (('a', '1'), ('b', '1')):
                os.makedirs(os.path.join(d, s, 'sf1', 'run1', 'set1'))
                json.dump(dict(seed='1', params={'q01': [v]}), open(os.path.join(d, s, 'sf1', 'run1', 'set1', 'params.json'), 'w'))
            self.assertEqual(run('same', d, '1').returncode, 0)
            json.dump(dict(seed='2', params={'q01': ['2']}), open(os.path.join(d, 'b', 'sf1', 'run1', 'set1', 'params.json'), 'w'))
            self.assertNotEqual(run('same', d, '1').returncode, 0)

    def test_columns(self):
        for s in ('postgresql', 'turborel'):
            r = run('columns', os.path.join(ROOT, 'systems', s, 'bench', 'tpch', 'hammerdb', 'schema.sql'), 'orders')
            self.assertEqual(r.stdout.strip(), '$5,$1,$2,$6,$8,$7,$3,$4,$9', s)

    def test_lineitem_row(self):
        # A dbgen lineitem row, put in each schema's column order, lands each
        # value in its own column, so a CHAR(10) never gets a longer value.
        row = '1|155190|7706|1|17|21168.23|0.04|0.02|N|O|1996-03-13|1996-02-12|1996-03-22|DELIVER IN PERSON|TRUCK|egular courts above the'.split('|')
        named = dict(zip(hdbsql.TBL['lineitem'].split(), row))
        self.assertEqual((named['l_shipinstruct'], named['l_shipmode']), ('DELIVER IN PERSON', 'TRUCK'))
        for s in ('postgresql', 'turborel'):
            schema = os.path.join(ROOT, 'systems', s, 'bench', 'tpch', 'hammerdb', 'schema.sql')
            order = run('columns', schema, 'lineitem').stdout.strip().split(',')
            out = [row[int(c[1:]) - 1] for c in order]
            text = open(schema).read().lower()
            cols = [c.split()[0] for c in text[text.index('create table lineitem'):].split('(', 1)[1].split(',') if c.split()[0].startswith('l_')]
            self.assertEqual(dict(zip(cols, out))['l_shipmode'], 'TRUCK', s)


if __name__ == '__main__':
    unittest.main()
