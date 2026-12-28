import unittest

import numpy as np

from headset_aperture import deform
from headset_honey import fit, opening


class OpeningTests(unittest.TestCase):
    def test_center_split_and_lash_thickness(self):
        points = np.array([[39., y, 58.] for y in (1490, 1503, 1508)])
        shift = opening(points)
        np.testing.assert_allclose(shift[:, 1], [-.74, 1.26, 1.26])
        np.testing.assert_array_equal(shift[:, [0, 2]], 0)
        np.testing.assert_array_equal(opening(points*[-1, 1, 1]), shift)

    def test_taper_and_depth(self):
        points = np.array([[x, y, z] for x, y, z in [
            (12, 1502, 55), (65, 1490, 55), (36, 1471, 55),
            (43, 1523, 58), (35, 1490, 30)]], dtype=float)
        np.testing.assert_array_equal(opening(points), 0)

    def test_deformation_keeps_order_and_iris_exclusion(self):
        points = np.array([[.041, y, .055] for y in np.linspace(1.47, 1.525, 200)])
        n = np.tile([0., .6, .8], (len(points), 1))
        active = np.arange(1, len(points), 2)
        x, normals = deform(points, n, active, 1.2, field=opening)
        np.testing.assert_array_equal(x[::2], points[::2])
        self.assertTrue(np.all(np.diff(x[active, 1]) > 0))
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)

    def test_strength_guard(self):
        for value in (0, -.4, 1.21, np.nan):
            with self.assertRaises(ValueError):
                fit(None, value)
