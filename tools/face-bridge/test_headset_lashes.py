import unittest

import numpy as np

from headset_lashes import BAND, BLADES, orientation_margin, ribbon


class LashTests(unittest.TestCase):
    def test_mirrored_surface(self):
        for closed in (False, True):
            a, r, uv, tri = ribbon(1, closed)
            b, l, mirror, back = ribbon(-1, closed)
            np.testing.assert_array_equal(a+55, b)
            np.testing.assert_allclose(l, r*[-1, 1, 1])
            np.testing.assert_allclose(mirror, uv*[-1, 1]+[1, 0])
            np.testing.assert_array_equal(tri, back[:, ::-1])
            np.testing.assert_array_equal(np.unique(tri), np.arange(len(a)))
            self.assertTrue(np.all((uv > 0) & (uv < 1)))

    def test_closing_keeps_roots_and_uv(self):
        for side in (1, -1):
            opened = ribbon(side, False)
            closed = ribbon(side, True)
            for i in (0, 2, 3):
                np.testing.assert_array_equal(opened[i], closed[i])
            self.assertGreater(np.max(np.abs(opened[1]-closed[1])), .001)

    def test_blade_attachment(self):
        roots, _, _, tri = ribbon(1, False)
        for i, (j, *_) in enumerate(BLADES):
            tip = 3*len(BAND)+i
            self.assertEqual(roots[tip], BAND[j+1][0])
            a, b = j*3+2, j*3+5
            shared = [set(t) for t in tri if a in t and b in t]
            self.assertEqual(len(shared), 2)
            self.assertIn({a, b, tip}, shared)

    def test_mid_blend_flip_with_valid_endpoints(self):
        x = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        tri = np.array([[0, 1, 2]])
        self.assertEqual(orientation_margin(x, tri, np.ones_like(x)), 1.)
        with self.assertRaisesRegex(ValueError, 'inversion'):
            orientation_margin(x, tri, x*[-1.8, -2.1, 0])
        with self.assertRaisesRegex(ValueError, 'Collapsed'):
            orientation_margin(x*0, tri, x)


if __name__ == '__main__':
    unittest.main()
