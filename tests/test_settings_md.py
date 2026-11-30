"""SETTINGS.md prints the benchmark's notes, the NUMERIC(19) columns of
ClickBench among them, the checkpoint rule of the OLTP benchmarks, and a
line for each system whose results a run reuses."""
import collections, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lib import settings_md  # noqa: E402


def render(bench, kind, reused=None):
    out = os.path.join(tempfile.mkdtemp(), 'SETTINGS.md')
    systems = [('turborel', 'Turborel', '0.1.0', []), ('clickhouse', 'ClickHouse', '26.1', [])]
    settings_md.write(out, ROOT, bench, kind, systems, 'h', lambda s: collections.defaultdict(str), reused=reused)
    with open(out) as f:
        return f.read()


class SettingsMd(unittest.TestCase):
    def test_numeric_19_columns_printed(self):
        self.assertIn('are NUMERIC(19) NOT NULL on Turborel', render('clickbench', 'olap'))

    def test_reused_system_named_with_its_run(self):
        text = render('clickbench', 'olap', reused={'clickhouse': 'clickbench-20261121T000000Z'})
        self.assertIn('ClickHouse was not measured in this run. Its results are reused from run clickbench-20261121T000000Z', text)

    def test_checkpoint_rule_printed(self):
        self.assertIn('a count of 0 there fails the unit', render('tpcc', 'oltp').replace('\n', ' '))


if __name__ == '__main__':
    unittest.main()
