"""The versions of one system read apart in every plot (plot/ramp.py,
RULES.md D6). The newest keeps the system's colour, the older ones step
evenly in lightness, every shade is readable on white and apart from its
siblings and from the other systems, and each version has its own point
and dash."""
import os, sys, tomllib, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'plot'))
import ramp  # noqa: E402


def brands():
    out = {}
    for s in sorted(os.listdir(os.path.join(ROOT, 'systems'))):
        p = os.path.join(ROOT, 'systems', s, 'meta.toml')
        if os.path.exists(p):
            with open(p, 'rb') as f:
                out[s] = tomllib.load(f)
    return out


class Ramp(unittest.TestCase):
    def setUp(self):
        self.m = brands()

    def each(self):
        for s, m in self.m.items():
            others = [x['colour'] for o, x in self.m.items() if o != s]
            for n in range(2, 6):
                yield s, m, n, ramp.shades(m['colour'], n, others), others

    def test_the_newest_is_the_system_colour(self):
        for s, m, n, sh, _ in self.each():
            self.assertEqual(sh[-1], m['colour'], (s, n))
            self.assertEqual(ramp.shades(m['colour'], 1), [m['colour']])

    def test_lightness_steps_one_way(self):
        for s, m, n, sh, _ in self.each():
            ls = [ramp.lch(c)[0] for c in sh]
            steps = [b - a for a, b in zip(ls, ls[1:])]
            # A dark colour's older versions are lighter, a light one's darker.
            want = -1 if ramp.lum(m['colour']) < ramp.TURN_LUM else 1
            self.assertTrue(all(x * want > 0.05 for x in steps), (s, n, ls))
            # The ramp stays short of white and of black.
            self.assertTrue(max(ls) <= ramp.L_MAX + 1e-3 if want < 0 else min(ls) >= ramp.L_MIN - 1e-3, (s, n, ls))
        self.assertLess(ramp.lum(self.m['turborel']['colour']), ramp.TURN_LUM)
        self.assertGreater(ramp.lum(self.m['clickhouse']['colour']), ramp.TURN_LUM)

    def test_every_shade_reads_on_white(self):
        for s, m, n, sh, _ in self.each():
            for c in sh:
                out = ramp.outlined(c, m.get('outline', ''))
                self.assertTrue(ramp.contrast(c) >= 3 or out == m.get('outline') or out == ramp.EDGE, (s, n, c))
                if out:
                    self.assertGreaterEqual(ramp.contrast(out), 3)

    def test_shades_stay_apart(self):
        for s, m, n, sh, others in self.each():
            for i, a in enumerate(sh):
                for b in sh[i + 1:]:
                    self.assertGreaterEqual(ramp.de(a, b), ramp.MIN_DE, (s, n, a, b))
                for o in others:
                    self.assertGreaterEqual(ramp.de(a, o), ramp.OTHER_DE, (s, n, a, o))

    def test_two_versions_turn_no_hue(self):
        for s, m in self.m.items():
            a, b = ramp.shades(m['colour'], 2)
            if ramp.lch(b)[1] > 0.05:
                self.assertAlmostEqual(ramp.lch(a)[2], ramp.lch(b)[2], delta=2, msg=s)

    def test_points_and_dashes(self):
        for n in range(1, 6):
            pts, dts = ramp.marks(n, 7, taken=[5, 9])
            self.assertEqual((pts[-1], dts[-1]), (7, '1'))
            self.assertEqual(len(set(pts)), n)
            self.assertEqual(len(set(dts)), n)
            # The other systems' points come last, and dashes 2 and 3 are
            # the base line's and the page cache's.
            self.assertFalse(set(pts) & {5, 9})
            self.assertFalse(set(dts) & {'2', '3'})
        with self.assertRaises(ValueError):
            ramp.marks(len(ramp.DASHES) + 1, 7)

    def test_tints_follow_the_ramp(self):
        sh = ramp.shades(self.m['turborel']['colour'], 3)
        for c in sh[:-1]:
            t = ramp.tints(c)
            self.assertEqual(t[-1], c)
            ls = [ramp.lch(x)[0] for x in t]
            self.assertEqual(ls, sorted(ls, reverse=True))
        self.assertEqual(ramp.tints(sh[-1], self.m['turborel']['tints']), self.m['turborel']['tints'])

    def test_a_ramp_that_cannot_keep_apart_fails(self):
        with self.assertRaises(ValueError) as e:
            ramp.shades('#45191D', 4, others=['#62333a'])
        self.assertIn('keeps them apart', str(e.exception))


if __name__ == '__main__':
    unittest.main()
