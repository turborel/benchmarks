"""The value rules of plot/compare.py, on one-row files."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, 'plot', 'compare.py')


def same(a, b, sql=None):
    with tempfile.TemporaryDirectory() as d:
        for s, v in (('a', a), ('b', b)):
            os.makedirs(os.path.join(d, s, 'rows'))
            with open(os.path.join(d, s, 'rows', 'q01.p1'), 'w') as f:
                f.write(v + '\n')
            if sql:
                os.makedirs(os.path.join(d, s, 'queries'))
                with open(os.path.join(d, s, 'queries', 'q01.sql'), 'w') as f:
                    f.write(sql)
        r = subprocess.run([sys.executable, '-I', C, os.path.join(d, 'a'), os.path.join(d, 'b'), '--names', 'a', 'b'], capture_output=True, text=True)
        return r.returncode == 0


class Values(unittest.TestCase):
    def test_midnight_timestamp_is_its_date(self):
        self.assertTrue(same('1995-03-05', '1995-03-05 00:00:00'))
        self.assertFalse(same('1995-03-05', '1995-03-05 00:00:01'))

    def test_truncation_and_rounding(self):
        self.assertTrue(same('0.0499', '0.049985'))
        self.assertTrue(same('0.0500', '0.049985'))
        self.assertFalse(same('0.0498', '0.049985'))

    def test_char_padding(self):
        self.assertTrue(same('"MAIL      "', 'MAIL'))
        self.assertFalse(same('" MAIL"', 'MAIL'))


def compare(a_rows, b_rows, sql=None, expected=None, case='rows1000000', status=None, query='q01', raw=None):
    """Run compare.py on one query of two systems, a and b, laid out as
    SYSTEM/CASE/run1/rows. Returns (exit code, output)."""
    with tempfile.TemporaryDirectory() as d:
        for s, v in (('a', a_rows), ('b', b_rows)):
            r = os.path.join(d, s, case, 'run1')
            os.makedirs(os.path.join(r, 'rows'))
            if v is not None:
                with open(os.path.join(r, 'rows', query + '.p1'), 'w') as f:
                    f.write(v + '\n')
            if sql:
                os.makedirs(os.path.join(r, 'queries'))
                with open(os.path.join(r, 'queries', query + '.sql'), 'w') as f:
                    f.write(sql)
            if status and s in status:
                with open(os.path.join(r, 'client.log'), 'w') as f:
                    f.write('Q %s pass 1 %s 0\n' % (query, status[s]))
        if raw:
            raw(d)
        cmd = [sys.executable, '-I', C, os.path.join(d, 'a'), os.path.join(d, 'b'), '--names', 'a', 'b']
        if expected is not None:
            with open(os.path.join(d, 'expected.txt'), 'w') as f:
                f.write(expected)
            cmd += ['--expected', os.path.join(d, 'expected.txt')]
        r = subprocess.run(cmd, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


class Numbers(unittest.TestCase):
    def test_integer_against_a_fraction_differs(self):
        self.assertFalse(same('3', '3.7'))
        self.assertFalse(same('3', '3.4'))
        self.assertTrue(same('3', '3.0'))
        self.assertTrue(same('3', '3'))

    def test_e_notation_needs_six_digits(self):
        self.assertFalse(same('1.5e10', '15999999999'))
        self.assertFalse(same('1.5e10', '15000000000.5'))
        self.assertTrue(same('1.50000e10', '15000001234.5'))
        self.assertFalse(same('1.5e-10', '1.53e-10'))
        self.assertTrue(same('1.53000e-10', '1.530004e-10'))

    def test_a_decimal_scale_still_rounds(self):
        self.assertTrue(same('25.51', '25.5075'))
        self.assertFalse(same('25.52', '25.5075'))


class Expected(unittest.TestCase):
    PIN = 'a b q01 rows1000000 value 1,1 a=10.5 b=-3 the sum wraps on b\n'

    def test_value_pinned_per_system(self):
        rc, out = compare('10.5,7', '-3,7', expected=self.PIN)
        self.assertEqual(rc, 0, out)
        self.assertIn('differs, as expected', out)

    def test_value_other_than_the_pin_fails(self):
        rc, out = compare('10.5,7', '-4,7', expected=self.PIN)
        self.assertEqual(rc, 1, out)
        rc, out = compare('10.5,7', '-3,8', expected=self.PIN)
        self.assertEqual(rc, 1, out)

    def test_value_for_another_case_fails(self):
        rc, out = compare('10.5,7', '-3,7', expected=self.PIN, case='full')
        self.assertEqual(rc, 1, out)
        self.assertIn('not for case full', out)

    def test_multiset_allows_order_only(self):
        e = 'a b q01 * multiset the order is not checked\n'
        self.assertEqual(compare('1,x\n2,y', '2,y\n1,x', expected=e)[0], 0)
        self.assertEqual(compare('1,x\n2,y', '2,y\n1,z', expected=e)[0], 1)
        self.assertEqual(compare('1,x\n2,y', '2,y', expected=e)[0], 1)

    def test_rows_only_the_named_rows(self):
        e = 'a b q01 rows1000000 rows 1 k1 the regex differs\n'
        sql = 'SELECT k, l FROM t ORDER BY l DESC FETCH FIRST 25 ROWS ONLY'
        self.assertEqual(compare('k1,9\nk2,5', 'k1,8\nk2,5', sql, expected=e)[0], 0)
        self.assertEqual(compare('k1,9\nk2,5', 'k1,8\nk2,4', sql, expected=e)[0], 1)
        self.assertEqual(compare('k1,9\nk2,5', 'k3,8\nk2,5', sql, expected=e)[0], 1)

    def test_never_a_failed_status(self):
        e = 'a b q01 * multiset the order is not checked\n'
        rc, out = compare('1', '1', expected=e, status={'a': 'ERROR'})
        self.assertEqual(rc, 1, out)
        rc, out = compare(None, None, expected=e)
        self.assertEqual(rc, 1, out)


class Missing(unittest.TestCase):
    def test_no_rows_file_on_either_side(self):
        rc, out = compare(None, None, sql='SELECT 1')
        self.assertEqual(rc, 1, out)
        self.assertIn('no rows file on a or b', out)

    def test_no_rows_directory(self):
        def drop(d):
            import shutil
            shutil.rmtree(os.path.join(d, 'a', 'rows1000000', 'run1', 'rows'))
        rc, out = compare('1', '1', raw=drop)
        self.assertEqual(rc, 1, out)

    def test_rows_directory_only_on_the_other_side(self):
        def extra(d):
            os.makedirs(os.path.join(d, 'b', 'rows1000000', 'run2', 'rows'))
        rc, out = compare('1', '1', raw=extra)
        self.assertEqual(rc, 1, out)
        self.assertIn('a has no', out)


class Cuts(unittest.TestCase):
    def test_limit_without_order_by_takes_any_rows(self):
        sql = 'SELECT u, COUNT(*) FROM t GROUP BY u FETCH FIRST 2 ROWS ONLY'
        self.assertTrue(same('1,5\n2,6', '3,1\n4,2', sql))
        self.assertFalse(same('1,5\n2,6', '3,1', sql))

    def test_limit_that_cut_nothing_takes_no_other_rows(self):
        sql = 'SELECT u, COUNT(*) FROM t GROUP BY u FETCH FIRST 5 ROWS ONLY'
        self.assertFalse(same('1,5\n2,6', '3,1\n4,2', sql))
        self.assertTrue(same('1,5\n2,6', '2,6\n1,5', sql))

    def test_ties_at_the_cut_only_when_the_limit_is_reached(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 2'
        self.assertTrue(same('1,9\n2,8', '1,9\n3,8', sql))
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 3'
        self.assertFalse(same('1,9\n2,8', '1,9\n3,8', sql))

    def test_ties_in_the_middle_must_match(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 3'
        self.assertFalse(same('1,9\n2,9\n4,7', '1,9\n3,9\n4,7', sql))
        self.assertTrue(same('1,9\n2,9\n4,7', '2,9\n1,9\n4,7', sql))

    def test_offset_zero_allows_no_ties_at_the_start(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 2 OFFSET 0'
        self.assertFalse(same('1,9\n2,8\n3,7', '7,9\n2,8\n3,7', sql))

    def test_ties_at_the_start_of_an_offset_window(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC OFFSET 5 ROWS FETCH FIRST 2 ROWS ONLY'
        self.assertTrue(same('1,9\n2,8', '7,9\n2,8', sql))
        self.assertFalse(same('1,9\n2,8', '1,9\n2,7', sql))


if __name__ == '__main__':
    unittest.main()
