import unittest

from lab import ColorMath, apply_strategy, ILLUMINANTS


class TestColorMath(unittest.TestCase):

    def test_rgb_to_cmyk_white(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(255, 255, 255)
        self.assertAlmostEqual(c, 0.0, places=1)
        self.assertAlmostEqual(m, 0.0, places=1)
        self.assertAlmostEqual(y, 0.0, places=1)
        self.assertAlmostEqual(k, 0.0, places=1)

    def test_rgb_to_cmyk_black(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(0, 0, 0)
        self.assertAlmostEqual(c, 0.0, places=1)
        self.assertAlmostEqual(m, 0.0, places=1)
        self.assertAlmostEqual(y, 0.0, places=1)
        self.assertAlmostEqual(k, 100.0, places=1)

    def test_rgb_to_cmyk_red(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(255, 0, 0)
        self.assertAlmostEqual(c, 0.0, places=1)
        self.assertAlmostEqual(m, 100.0, places=1)
        self.assertAlmostEqual(y, 100.0, places=1)
        self.assertAlmostEqual(k, 0.0, places=1)

    def test_rgb_to_cmyk_green(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(0, 255, 0)
        self.assertAlmostEqual(c, 100.0, places=1)
        self.assertAlmostEqual(m, 0.0, places=1)
        self.assertAlmostEqual(y, 100.0, places=1)
        self.assertAlmostEqual(k, 0.0, places=1)

    def test_rgb_to_cmyk_blue(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(0, 0, 255)
        self.assertAlmostEqual(c, 100.0, places=1)
        self.assertAlmostEqual(m, 100.0, places=1)
        self.assertAlmostEqual(y, 0.0, places=1)
        self.assertAlmostEqual(k, 0.0, places=1)

    def test_rgb_to_cmyk_mid_gray(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(128, 128, 128)
        self.assertAlmostEqual(c, 0.0, places=1)
        self.assertAlmostEqual(m, 0.0, places=1)
        self.assertAlmostEqual(y, 0.0, places=1)
        self.assertAlmostEqual(k, 49.8, delta=0.5)

    def test_gcr_returns_more_k_than_ucr(self):
        c_u, m_u, y_u, k_u = ColorMath.rgb_to_cmyk(180, 120, 60, "UCR")
        c_g, m_g, y_g, k_g = ColorMath.rgb_to_cmyk(180, 120, 60, "GCR")
        self.assertGreater(k_g, k_u)
        self.assertLessEqual(c_g, c_u)
        self.assertLess(m_g, m_u)
        self.assertLess(y_g, y_u)

    def test_gcr_white_black_unchanged(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(255, 255, 255, "GCR")
        self.assertEqual((c, m, y, k), (0.0, 0.0, 0.0, 0.0))
        c, m, y, k = ColorMath.rgb_to_cmyk(0, 0, 0, "GCR")
        self.assertAlmostEqual(k, 100.0, places=1)

    def test_gcr_red_pure(self):
        c, m, y, k = ColorMath.rgb_to_cmyk(255, 0, 0, "GCR")
        self.assertAlmostEqual(c, 0.0, places=1)
        self.assertAlmostEqual(m, 100.0, places=1)
        self.assertAlmostEqual(y, 100.0, places=1)
        self.assertAlmostEqual(k, 0.0, places=1)

    def test_cmyk_to_rgb_red(self):
        r, g, b = ColorMath.cmyk_to_rgb(0, 100, 100, 0)
        self.assertAlmostEqual(r, 255, delta=1)
        self.assertAlmostEqual(g, 0, delta=1)
        self.assertAlmostEqual(b, 0, delta=1)

    def test_cmyk_to_rgb_black(self):
        r, g, b = ColorMath.cmyk_to_rgb(0, 0, 0, 100)
        self.assertAlmostEqual(r, 0, delta=1)
        self.assertAlmostEqual(g, 0, delta=1)
        self.assertAlmostEqual(b, 0, delta=1)

    def test_cmyk_rgb_roundtrip(self):
        for rgb in [(255, 0, 0), (0, 255, 0), (0, 0, 255),
                    (120, 200, 50), (33, 77, 199), (200, 200, 200)]:
            c, m, y, k = ColorMath.rgb_to_cmyk(*rgb)
            r, g, b = ColorMath.cmyk_to_rgb(c, m, y, k)
            self.assertAlmostEqual(int(round(r)), rgb[0], delta=2)
            self.assertAlmostEqual(int(round(g)), rgb[1], delta=2)
            self.assertAlmostEqual(int(round(b)), rgb[2], delta=2)

    def test_rgb_to_hls_red(self):
        h, l, s = ColorMath.rgb_to_hls(255, 0, 0)
        self.assertAlmostEqual(h, 0.0, places=1)
        self.assertAlmostEqual(l, 50.0, places=1)
        self.assertAlmostEqual(s, 100.0, places=1)

    def test_rgb_to_hls_green(self):
        h, l, s = ColorMath.rgb_to_hls(0, 255, 0)
        self.assertAlmostEqual(h, 120.0, places=1)
        self.assertAlmostEqual(l, 50.0, places=1)
        self.assertAlmostEqual(s, 100.0, places=1)

    def test_rgb_to_hls_blue(self):
        h, l, s = ColorMath.rgb_to_hls(0, 0, 255)
        self.assertAlmostEqual(h, 240.0, places=1)
        self.assertAlmostEqual(l, 50.0, places=1)
        self.assertAlmostEqual(s, 100.0, places=1)

    def test_rgb_to_hls_white(self):
        h, l, s = ColorMath.rgb_to_hls(255, 255, 255)
        self.assertAlmostEqual(l, 100.0, places=1)
        self.assertAlmostEqual(s, 0.0, places=1)

    def test_rgb_to_hls_black(self):
        h, l, s = ColorMath.rgb_to_hls(0, 0, 0)
        self.assertAlmostEqual(l, 0.0, places=1)
        self.assertAlmostEqual(s, 0.0, places=1)

    def test_hls_rgb_roundtrip(self):
        for rgb in [(120, 200, 50), (33, 77, 199), (200, 100, 30), (10, 10, 10)]:
            h, l, s = ColorMath.rgb_to_hls(*rgb)
            r, g, b = ColorMath.hls_to_rgb(h, l, s)
            self.assertAlmostEqual(int(round(r)), rgb[0], delta=2)
            self.assertAlmostEqual(int(round(g)), rgb[1], delta=2)
            self.assertAlmostEqual(int(round(b)), rgb[2], delta=2)

    def test_rgb_to_xyz_white_d65(self):
        x, y, z = ColorMath.rgb_to_xyz(255, 255, 255, "D65")
        self.assertAlmostEqual(x, 95.047, delta=0.5)
        self.assertAlmostEqual(y, 100.0, delta=0.5)
        self.assertAlmostEqual(z, 108.883, delta=0.5)

    def test_rgb_to_xyz_white_d50(self):
        x, y, z = ColorMath.rgb_to_xyz(255, 255, 255, "D50")
        self.assertAlmostEqual(x, 96.422, delta=1.0)
        self.assertAlmostEqual(y, 100.0, delta=0.5)
        self.assertAlmostEqual(z, 82.521, delta=1.0)

    def test_rgb_to_xyz_white_e(self):
        x, y, z = ColorMath.rgb_to_xyz(255, 255, 255, "E")
        self.assertAlmostEqual(x, 100.0, delta=1.0)
        self.assertAlmostEqual(y, 100.0, delta=1.0)
        self.assertAlmostEqual(z, 100.0, delta=1.0)

    def test_rgb_to_xyz_black(self):
        x, y, z = ColorMath.rgb_to_xyz(0, 0, 0)
        self.assertAlmostEqual(x, 0.0, delta=0.01)
        self.assertAlmostEqual(y, 0.0, delta=0.01)
        self.assertAlmostEqual(z, 0.0, delta=0.01)

    def test_xyz_rgb_roundtrip(self):
        for rgb in [(180, 90, 40), (33, 77, 199), (10, 200, 100)]:
            x, y, z = ColorMath.rgb_to_xyz(*rgb, illuminant="D65")
            r, g, b = ColorMath.xyz_to_rgb(x, y, z, "D65")
            self.assertAlmostEqual(int(round(r)), rgb[0], delta=2)
            self.assertAlmostEqual(int(round(g)), rgb[1], delta=2)
            self.assertAlmostEqual(int(round(b)), rgb[2], delta=2)

    def test_xyz_to_lab_white_d65(self):
        x, y, z = ColorMath.rgb_to_xyz(255, 255, 255, "D65")
        l, a, b = ColorMath.xyz_to_lab(x, y, z, "D65")
        self.assertAlmostEqual(l, 100.0, delta=0.5)
        self.assertAlmostEqual(a, 0.0, delta=0.5)
        self.assertAlmostEqual(b, 0.0, delta=0.5)

    def test_xyz_to_lab_black(self):
        l, a, b = ColorMath.xyz_to_lab(0, 0, 0, "D65")
        self.assertAlmostEqual(l, 0.0, delta=0.5)
        self.assertAlmostEqual(a, 0.0, delta=0.5)
        self.assertAlmostEqual(b, 0.0, delta=0.5)

    def test_lab_roundtrip(self):
        for rgb in [(120, 200, 50), (33, 77, 199), (200, 100, 30)]:
            for illum in ["D65", "D50", "E"]:
                x, y, z = ColorMath.rgb_to_xyz(*rgb, illuminant=illum)
                l, a, b = ColorMath.xyz_to_lab(x, y, z, illum)
                x2, y2, z2 = ColorMath.lab_to_xyz(l, a, b, illum)
                self.assertAlmostEqual(x, x2, delta=0.01)
                self.assertAlmostEqual(y, y2, delta=0.01)
                self.assertAlmostEqual(z, z2, delta=0.01)

    def test_apply_strategy_clipping(self):
        vals, changed = apply_strategy([270, -10, 100], 0, 255, "Clipping")
        self.assertTrue(changed)
        self.assertEqual(vals, [255, 0, 100])

    def test_apply_strategy_clipping_upper(self):
        vals, changed = apply_strategy([300, 300, 300], 0, 255, "Clipping")
        self.assertTrue(changed)
        self.assertEqual(vals, [255, 255, 255])

    def test_apply_strategy_scaling_preserves_order(self):
        vals, changed = apply_strategy([300, 100, -50], 0, 255, "Scaling")
        self.assertTrue(changed)
        self.assertGreaterEqual(min(vals), 0)
        self.assertLessEqual(max(vals), 255)
        self.assertGreater(vals[0], vals[1])
        self.assertGreater(vals[1], vals[2])

    def test_apply_strategy_scaling_no_change(self):
        vals, changed = apply_strategy([100, 150, 200], 0, 255, "Scaling")
        self.assertFalse(changed)
        self.assertEqual(vals, [100, 150, 200])

    def test_apply_strategy_no_change(self):
        vals, changed = apply_strategy([100, 150, 200], 0, 255, "Clipping")
        self.assertFalse(changed)

    def test_illuminant_matrices_are_inverses(self):
        for name, data in ILLUMINANTS.items():
            m = data["M"]
            mi = data["M_inv"]
            product = [[sum(m[i][k] * mi[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
            for i in range(3):
                for j in range(3):
                    expected = 1.0 if i == j else 0.0
                    self.assertAlmostEqual(product[i][j], expected, delta=0.001,
                                           msg=f"{name}: матрицы не взаимно обратны")


if __name__ == "__main__":
    unittest.main()