"""The value rules of plot/compare.py, on one-row files."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, 'plot', 'compare.py')


def put(d, rel, text):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)


def same(a, b, sql=None, files=None):
    """Whether compare.py passes q01 of systems a and b, with files, a map of
    paths under each system's run (next/rows/q01.p1 and the like) to the
    contents (a, b)."""
    with tempfile.TemporaryDirectory() as d:
        for i, (s, v) in enumerate((('a', a), ('b', b))):
            put(d, os.path.join(s, 'rows', 'q01.p1'), v + '\n')
            if sql:
                put(d, os.path.join(s, 'queries', 'q01.sql'), sql)
            for rel, vs in (files or {}).items():
                if vs[i] is not None:
                    put(d, os.path.join(s, rel), vs[i])
        r = subprocess.run([sys.executable, '-I', C, os.path.join(d, 'a'), os.path.join(d, 'b'), '--names', 'a', 'b'], capture_output=True, text=True)
        return r.returncode == 0


class Values(unittest.TestCase):
    def test_midnight_timestamp_is_its_date(self):
        self.assertTrue(same('1995-03-05', '1995-03-05 00:00:00'))
        self.assertFalse(same('1995-03-05', '1995-03-05 00:00:01'))

    def test_truncation_and_rounding(self):
        self.assertTrue(same('0.04998', '0.049985'))
        self.assertTrue(same('0.04999', '0.049985'))
        self.assertFalse(same('0.04997', '0.049985'))

    def test_null_and_empty_differ(self):
        self.assertFalse(same('\\N', '""'))
        self.assertTrue(same('\\N', '\\N'))
        self.assertTrue(same('""', '""'))

    def test_a_failed_untimed_pass_after_a_set_fails(self):
        # A HammerDB set keeps its own client.log; the untimed pass after it
        # logs to rows.log, and a query that failed there fails.
        log = 'Q q01 pass 0 ERROR 0\n'
        self.assertFalse(same('1', '1', files={'rows.log': (log, None)}))
        self.assertTrue(same('1', '1', files={'rows.log': ('Q q01 pass 0 0.01 1\n', None), 'client.log': ('Vuser 1:query 1\n', None)}))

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

    def test_four_digits_in_any_notation(self):
        self.assertFalse(same('0.1', '0.149'))
        self.assertFalse(same('0.1', '0.1'.ljust(6, '0') + '1'))
        self.assertFalse(same('1.5e10', '15999999999'))
        self.assertFalse(same('1.5e10', '15000000000.5'))
        self.assertTrue(same('1.500e10', '15000001234.5'))
        self.assertFalse(same('1.5e-10', '1.53e-10'))
        self.assertTrue(same('1.530e-10', '1.530004e-10'))

    def test_one_scale_compares_as_printed(self):
        self.assertTrue(same('0.1', '0.1'))
        self.assertFalse(same('0.1', '0.2'))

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

    def test_a_duplicate_entry_fails(self):
        e = 'a b q01 * multiset first\nb a q01 * multiset again\n'
        rc, out = compare('1', '1', expected=e)
        self.assertEqual(rc, 1, out)
        self.assertIn('again, after line 1', out)

    def test_never_a_failed_status(self):
        e = 'a b q01 * multiset the order is not checked\n'
        rc, out = compare('1', '1', expected=e, status={'a': 'ERROR'})
        self.assertEqual(rc, 1, out)
        rc, out = compare(None, None, expected=e)
        self.assertEqual(rc, 1, out)


class Checks(unittest.TestCase):
    """The check scope, the owner b's untimed check texts in
    CASE/run1/checks giving the answer."""

    def checks(self, files, status=None):
        def add(d):
            for name, text in files.items():
                put(d, os.path.join('b', 'rows1000000', 'run1', 'checks', 'rows', name + '.p1'), text)
            if status:
                put(d, os.path.join('b', 'rows1000000', 'run1', 'checks', 'client.log'), status)
        return add

    MEAN = 'a b q01 * check mean b q01 1,1 the sum wraps on b\n'

    def test_mean_from_the_exact_sum(self):
        # 7 / 3 = 2.333..., which a gives to its scale; b's cell wrapped.
        rc, out = compare('2.333,5', '-9.5,5', expected=self.MEAN, raw=self.checks({'q01': '7,3\n'}))
        self.assertEqual(rc, 0, out)
        self.assertIn('exact mean', out)

    def test_mean_other_than_the_quotient_fails(self):
        self.assertEqual(compare('2.334,5', '-9.5,5', expected=self.MEAN, raw=self.checks({'q01': '7,3\n'}))[0], 1)

    def test_mean_checks_the_other_cells(self):
        self.assertEqual(compare('2.333,5', '-9.5,6', expected=self.MEAN, raw=self.checks({'q01': '7,3\n'}))[0], 1)

    def test_mean_without_its_check_fails(self):
        self.assertEqual(compare('2.333,5', '-9.5,5', expected=self.MEAN)[0], 1)
        rc, out = compare('2.333,5', '-9.5,5', expected=self.MEAN, raw=self.checks({'q01': '7,3\n'}, 'Q q01 pass 1 ERROR 0\n'))
        self.assertEqual(rc, 1, out)

    REGEX = 'a b q01 * check regex b q01c q01k 1 the class differs\n'
    SQL = 'SELECT k, c FROM t ORDER BY c DESC LIMIT 25'

    def test_regex_owner_differs_only_in_named_keys(self):
        f = {'q01c': 'x,9\ny,5\n', 'q01k': 'z\n'}
        rc, out = compare('x,9\ny,5', 'x,9\nz,7\ny,5', self.SQL, expected=self.REGEX, raw=self.checks(f))
        self.assertEqual(rc, 0, out)

    def test_regex_other_must_match_the_check(self):
        f = {'q01c': 'x,9\ny,5\n', 'q01k': 'z\n'}
        self.assertEqual(compare('x,9\ny,4', 'x,9\nz,7\ny,5', self.SQL, expected=self.REGEX, raw=self.checks(f))[0], 1)

    def test_regex_owner_beyond_the_keys_fails(self):
        f = {'q01c': 'x,9\ny,5\n', 'q01k': 'z\n'}
        self.assertEqual(compare('x,9\ny,5', 'x,9\nz,7\ny,6', self.SQL, expected=self.REGEX, raw=self.checks(f))[0], 1)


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
    EXACT = 'exact/rows/q01.p1'
    NEXT = 'next/rows/q01.p1'

    def test_limit_without_order_by_needs_the_exact_pass(self):
        sql = 'SELECT u, COUNT(*) FROM t GROUP BY u FETCH FIRST 2 ROWS ONLY'
        self.assertFalse(same('1,5\n2,6', '3,1\n4,2', sql))
        ex = {self.EXACT: ('1,5\n2,6\n', '1,5\n2,6\n'), 'exact/queries/q01.sql': (sql, sql)}
        self.assertTrue(same('1,5\n2,6', '3,1\n4,2', sql, ex))
        self.assertFalse(same('1,5\n2,6', '3,1', sql, ex))
        # The timed rows are checked by count and by their number of columns.
        self.assertFalse(same('1,5\n2,6', '3,1\n4', sql, ex))

    def test_the_exact_pass_must_match(self):
        sql = 'SELECT u, COUNT(*) FROM t GROUP BY u FETCH FIRST 2 ROWS ONLY'
        ex = {self.EXACT: ('1,5\n2,6\n', '1,5\n2,7\n'), 'exact/queries/q01.sql': (sql, sql)}
        self.assertFalse(same('1,5\n2,6', '1,5\n2,6', sql, ex))

    def test_limit_that_cut_nothing_takes_no_other_rows(self):
        sql = 'SELECT u, COUNT(*) FROM t GROUP BY u FETCH FIRST 5 ROWS ONLY'
        ex = {self.EXACT: ('1,5\n2,6\n', '1,5\n2,6\n')}
        self.assertFalse(same('1,5\n2,6', '3,1\n4,2', sql, ex))
        self.assertTrue(same('1,5\n2,6', '2,6\n1,5', sql, ex))

    def test_ties_at_the_cut_only_when_one_crosses_it(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 2'
        tied = {self.NEXT: ('1,9\n2,8\n3,8\n', '1,9\n3,8\n2,8\n')}
        self.assertTrue(same('1,9\n2,8', '1,9\n3,8', sql, tied))
        self.assertFalse(same('1,9\n2,8', '1,9\n3,8', sql))
        untied = {self.NEXT: ('1,9\n2,8\n3,7\n', '1,9\n3,8\n2,7\n')}
        self.assertFalse(same('1,9\n2,8', '1,9\n3,8', sql, untied))
        one = {self.NEXT: ('1,9\n2,8\n3,8\n', '1,9\n3,8\n2,7\n')}
        self.assertFalse(same('1,9\n2,8', '1,9\n3,8', sql, one))
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 3'
        self.assertFalse(same('1,9\n2,8', '1,9\n3,8', sql, tied))

    def test_ties_in_the_middle_must_match(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 3'
        self.assertFalse(same('1,9\n2,9\n4,7', '1,9\n3,9\n4,7', sql))
        self.assertTrue(same('1,9\n2,9\n4,7', '2,9\n1,9\n4,7', sql))

    def test_offset_zero_allows_no_ties_at_the_start(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC LIMIT 2 OFFSET 0'
        self.assertFalse(same('1,9\n2,8\n3,7', '7,9\n2,8\n3,7', sql))

    def test_ties_at_the_start_of_an_offset_window(self):
        sql = 'SELECT u, c FROM t ORDER BY c DESC OFFSET 5 ROWS FETCH FIRST 2 ROWS ONLY'
        tied = {self.NEXT: ('7,9\n1,9\n2,8\n3,1\n', '1,9\n7,9\n2,8\n3,1\n')}
        self.assertTrue(same('1,9\n2,8', '7,9\n2,8', sql, tied))
        self.assertFalse(same('1,9\n2,8', '7,9\n2,8', sql))
        untied = {self.NEXT: ('4,10\n1,9\n2,8\n3,1\n', '4,10\n7,9\n2,8\n3,1\n')}
        self.assertFalse(same('1,9\n2,8', '7,9\n2,8', sql, untied))
        self.assertFalse(same('1,9\n2,8', '1,9\n2,7', sql, tied))



class Scale(unittest.TestCase):
    E = 'a b q01 * scale 2 3 a=4 the scale of an AVG is implementation-defined\n'

    def test_the_named_side_may_print_fewer_digits_at_its_scale(self):
        rc, out = compare('x,0.0499', 'x,0.049985', expected=self.E)
        self.assertEqual(rc, 0, out)
        self.assertEqual(compare('x,0.0500', 'x,0.049985', expected=self.E)[0], 0)

    def test_not_another_value_scale_or_side(self):
        self.assertEqual(compare('x,0.0498', 'x,0.049985', expected=self.E)[0], 1)
        self.assertEqual(compare('x,0.050', 'x,0.049985', expected=self.E)[0], 1)
        self.assertEqual(compare('x,0.049985', 'x,0.0499', expected=self.E)[0], 1)
        self.assertEqual(compare('y,0.0499', 'x,0.049985', expected=self.E)[0], 1)

    def test_without_the_entry_it_differs(self):
        self.assertEqual(compare('x,0.0499', 'x,0.049985')[0], 1)


if __name__ == '__main__':
    unittest.main()
