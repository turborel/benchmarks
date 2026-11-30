"""The one CSV form of every runner's rows (lib/csvnull.py): NULL, the
empty string and any text, a text \\N among them, all read apart."""
import os, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
import csvnull  # noqa: E402


class Form(unittest.TestCase):
    def test_no_two_values_collide(self):
        null = csvnull.sentinel()
        got = csvnull.normalize('%s,,"",\\N,\\\\N,x\n"a,b","q""q",7\n' % null, null)
        self.assertEqual(got, '\\N,"","",\\\\N,\\\\\\N,x\n"a,b","q""q",7\n')

    def test_the_sentinel_is_drawn_each_time(self):
        self.assertNotEqual(csvnull.sentinel(), csvnull.sentinel())

    def test_the_command_rewrites_psql_csv(self):
        # psql --csv writes the empty string unquoted, and NULL as given.
        r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'lib', 'csvnull.py'), 'NULL-x'], input='NULL-x,,\\N\n',
                           capture_output=True, text=True)
        self.assertEqual(r.stdout, '\\N,"",\\\\N\n')


if __name__ == '__main__':
    unittest.main()
