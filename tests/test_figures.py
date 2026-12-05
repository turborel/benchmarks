"""The figures of a case are drawn from aggregate.py's tables alone, each
as PNG and SVG with a caption, and a figure with nothing to draw fails.
The tables here are made up, in the layout aggregate.py writes, so no run
is needed. The tests need matplotlib, as the figures do."""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGURES = os.path.join(ROOT, 'plot', 'figures.py')
HAVE_MPL = subprocess.run([sys.executable, '-I', '-c', 'import matplotlib'], capture_output=True).returncode == 0


def system(key, legend, colour, outline=''):
    return dict(key=key, legend=legend, name=legend.split()[0], colour=colour, light='#cccccc', outline=outline,
                point=7, point_size=0.6, dash='1', tints=[])


def read(path):
    with open(path) as f:
        return f.read()


def put(d, name, rows):
    with open(os.path.join(d, name), 'w') as f:
        f.write('# header\n' + ''.join('\t'.join(str(x) for x in r) + '\n' for r in rows))


def olap_tables(d, rel=True):
    """Two queries of two systems, the second relative to the first."""
    a, b = system('base', 'Base 1.0', '#31648D'), system('other', 'Other 2.0', '#F3F64D', '#333333')
    labels = dict(kind='olap', systems=[a, b] if rel else [a], rel=['other'] if rel else [], relfor='Other' if rel else '',
                  base=dict(key='base', present=True, legend='Base 1.0', name='Base'), host='a host', versions='Base 1.0',
                  queries=['q01', 'q02'], tend=[3.0, 1.5] if rel else [3.0], qmin=0.5, qmax=2.0, runs=3)
    with open(os.path.join(d, 'labels.json'), 'w') as f:
        json.dump(labels, f)
    put(d, 'queries.tsv', [[0, 'q01', 1, 0.9, 1.1, 0.5, 0.5, 0.6, 2], [1, 'q02', 2, 2, 2.1, 1, 0.9, 1, 2]])
    put(d, 'rel.tsv', [[0, 'q01', 2], [1, 'q02', 2], [2, 'geomean', 2]])
    for s, scale in (('base', 1), ('other', 0.5)):
        put(d, 'tl-%s.tsv' % s, [[0, 1 * scale, 'q01'], [1 * scale, 2 * scale, 'q02'], [3 * scale, 2 * scale, 'end']])
        # The disk reads stay at zero, so they are left out.
        put(d, 'res-%s.tsv' % s, [[1, 50, 0, 40], [2, 90, 0, 41], [3, 70, 0, 41]])


@unittest.skipUnless(HAVE_MPL, 'no matplotlib to draw the figures')
class Figures(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def draw(self, kind='olap', desc='TPC-H SF1'):
        return subprocess.run([sys.executable, '-I', FIGURES, kind, self.d, self.d, '--desc', desc],
                              capture_output=True, text=True)

    def test_each_figure_has_png_svg_and_a_caption(self):
        olap_tables(self.d)
        r = self.draw()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for f in ('relative', 'seconds', 'over-time', 'resources'):
            for ext in ('png', 'svg', 'caption.txt'):
                self.assertGreater(os.path.getsize(os.path.join(self.d, '%s.%s' % (f, ext))), 0, f + ext)
            cap = read(os.path.join(self.d, f + '.caption.txt'))
            self.assertNotIn(':', cap)
            self.assertNotIn('—', cap)
        cap = read(os.path.join(self.d, 'resources.caption.txt'))
        self.assertIn('disk read stayed under 1 MB/s throughout and is not drawn', cap)
        self.assertIn('faster', read(os.path.join(self.d, 'relative.caption.txt')))

    def test_a_system_alone_has_no_relative_figure(self):
        olap_tables(self.d, rel=False)
        r = self.draw()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('no relative figure', r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.d, 'relative.png')))
        self.assertTrue(os.path.exists(os.path.join(self.d, 'seconds.png')))

    def test_a_figure_with_nothing_drawn_fails(self):
        olap_tables(self.d)
        put(self.d, 'queries.tsv', [[0, 'q01', 'nan', 'nan', 'nan', 'nan', 'nan', 'nan', 'nan'],
                                    [1, 'q02', 'nan', 'nan', 'nan', 'nan', 'nan', 'nan', 'nan']])
        r = self.draw()
        self.assertNotEqual(r.returncode, 0)

    def test_tables_of_another_kind_fail(self):
        olap_tables(self.d)
        r = self.draw('tpcc')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('holds tables of olap', r.stderr)


@unittest.skipUnless(HAVE_MPL, 'no matplotlib to draw the figures')
class Labels(unittest.TestCase):
    def test_tick_labels_read_as_people_write_them(self):
        sys.path.insert(0, os.path.join(ROOT, 'plot'))
        import figstyle as fs
        self.assertEqual([fs.human(v) for v in (0, 500, 1500, 20000, 1200000)], ['0', '500', '1.5k', '20k', '1.2M'])
        self.assertEqual([fs.seconds_label(v) for v in (0.001, 0.05, 0.1, 2, 100)], ['0.001', '0.05', '0.1', '2', '100'])
        self.assertEqual([fs.ratio_label(v) for v in (0.5, 1, 1.25, 4)], ['0.5×', '1×', '1.25×', '4×'])

    def test_a_missing_font_fails_rather_than_falls_back(self):
        sys.path.insert(0, os.path.join(ROOT, 'plot'))
        import figstyle as fs
        kept = fs.FONT
        fs.FONT = 'No Such Face'
        try:
            with self.assertRaises(SystemExit) as e:
                fs.font()
            self.assertIn('fonts-liberation', str(e.exception))
        finally:
            fs.FONT = kept


if __name__ == '__main__':
    unittest.main()
