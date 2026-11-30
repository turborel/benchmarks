"""The value rules of plot/compare.py, on one-row files."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, 'plot', 'compare.py')


def same(a, b):
    with tempfile.TemporaryDirectory() as d:
        for s, v in (('a', a), ('b', b)):
            os.makedirs(os.path.join(d, s, 'rows'))
            with open(os.path.join(d, s, 'rows', 'q01.p1'), 'w') as f:
                f.write(v + '\n')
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


if __name__ == '__main__':
    unittest.main()
