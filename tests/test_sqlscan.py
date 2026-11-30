"""The texts of the untimed rows passes, written by lib/sqlscan.py from the
benchmark's own. A LIMIT with no ORDER BY gets ORDER BY every output
column, and a LIMIT under an ORDER BY gets the row past each end of its
window."""
import os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lib import sqlscan  # noqa: E402


class Exact(unittest.TestCase):
    def test_order_by_every_output_column(self):
        q = 'SELECT UserID, SearchPhrase, COUNT(*) FROM hits GROUP BY UserID, SearchPhrase LIMIT 10;'
        self.assertEqual(sqlscan.exact_text(q), 'SELECT UserID, SearchPhrase, COUNT(*) AS sqlscan_c3 FROM hits GROUP BY UserID, SearchPhrase '
                                                'ORDER BY UserID, SearchPhrase, sqlscan_c3 LIMIT 10;')

    def test_names_are_kept(self):
        q = 'SELECT t.a, b + 1 AS x, count(*) n FROM t GROUP BY t.a, b LIMIT 10'
        self.assertEqual(sqlscan.exact_text(q), 'SELECT t.a, b + 1 AS x, count(*) n FROM t GROUP BY t.a, b ORDER BY t.a, x, n LIMIT 10')

    def test_an_ordered_text_needs_none(self):
        self.assertIsNone(sqlscan.exact_text('SELECT a FROM t ORDER BY a LIMIT 10'))
        self.assertIsNone(sqlscan.exact_text('SELECT a FROM t'))

    def test_a_select_star_cannot_be_named(self):
        with self.assertRaises(ValueError):
            sqlscan.exact_text('SELECT * FROM t LIMIT 10')


class Next(unittest.TestCase):
    def test_one_row_past_the_limit(self):
        self.assertEqual(sqlscan.next_text('SELECT a, b FROM t ORDER BY b DESC LIMIT 25'), 'SELECT a, b FROM t ORDER BY b DESC LIMIT 26')

    def test_one_row_before_an_offset(self):
        q = 'SELECT a FROM t ORDER BY a OFFSET 100 ROWS FETCH FIRST 10 ROWS ONLY'
        self.assertEqual(sqlscan.next_text(q), 'SELECT a FROM t ORDER BY a OFFSET 99 ROWS FETCH FIRST 12 ROWS ONLY')
        self.assertEqual(sqlscan.next_text('SELECT a FROM t ORDER BY a LIMIT 10 OFFSET 100'), 'SELECT a FROM t ORDER BY a LIMIT 12 OFFSET 99')

    def test_fetch_first_row_is_one(self):
        q = 'SELECT a FROM t ORDER BY a FETCH FIRST ROW ONLY'
        self.assertEqual(sqlscan.cut_of(q), (1, None))
        self.assertEqual(sqlscan.next_text(q), 'SELECT a FROM t ORDER BY a FETCH FIRST 2 ROW ONLY')

    def test_comment_marks_in_a_string_hide_nothing(self):
        q = "SELECT a FROM t WHERE b <> '--' ORDER BY a LIMIT 3"
        self.assertEqual(sqlscan.next_text(q), "SELECT a FROM t WHERE b <> '--' ORDER BY a LIMIT 4")
        q = "SELECT a FROM t WHERE b <> '/*' ORDER BY a LIMIT 3 -- '*/"
        self.assertEqual(sqlscan.next_text(q), "SELECT a FROM t WHERE b <> '/*' ORDER BY a LIMIT 4 -- '*/")
        self.assertEqual(sqlscan.order_info("SELECT a FROM t WHERE b = '--' ORDER BY a")[:2], ([0], True))

    def test_a_comment_is_not_read(self):
        self.assertIsNone(sqlscan.next_text('SELECT a FROM t -- ORDER BY a LIMIT 3\n'))


class Rewrite(unittest.TestCase):
    def test_only_the_texts_that_need_a_pass(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, 'q')
            os.makedirs(q)
            for n, t in (('q01', 'SELECT a FROM t LIMIT 3'), ('q02', 'SELECT a FROM t ORDER BY a LIMIT 3'), ('q03', 'SELECT count(*) FROM t')):
                with open(os.path.join(q, n + '.sql'), 'w') as f:
                    f.write(t + '\n')
            sqlscan.rewrite(q, d)
            self.assertEqual(sorted(os.listdir(os.path.join(d, 'exact', 'queries'))), ['q01.sql'])
            self.assertEqual(sorted(os.listdir(os.path.join(d, 'next', 'queries'))), ['q02.sql'])


if __name__ == '__main__':
    unittest.main()
