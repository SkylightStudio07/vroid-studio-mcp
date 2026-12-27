import unittest

import numpy as np

from headset_aperture import apply, deform, field, project


class ApertureTest(unittest.TestCase):
    def test_mask(self):
        outside = np.array([[0, 1495, 60], [35, 1450, 59], [45, 1530, 59],
                            [52, 1500, 28], [84, 1490, 48]], float)
        for yaw in (-1, 0, 1):
            np.testing.assert_array_equal(field(outside, yaw), 0)

    def test_back_and_forth(self):
        points = np.array([[16, 1500, 65], [32, 1505, 60], [48, 1489, 52], [60, 1495, 45]], float)
        mirror = np.array([-1, 1, 1])
        for yaw in (0, 1):
            np.testing.assert_allclose(field(points, yaw)*mirror, field(points*mirror, -yaw))
        neutral = field(points, 0)
        self.assertLess(neutral[0, 0], -2)
        self.assertLess(neutral[1, 1], 0)
        self.assertGreater(neutral[2, 2], 0)
        np.testing.assert_allclose(field(points, 1)+field(points, -1), 2*neutral)

    def test_excluded_surface_and_normals(self):
        points = np.tile([.032, 1.506, .060], (3, 1))
        normals = np.tile([0., 0., 1.], (3, 1))
        x, n = deform(points, normals, np.array([0, 1]), 1)
        np.testing.assert_array_equal(x[0], x[1])
        np.testing.assert_array_equal(x[2], points[2])
        np.testing.assert_array_equal(n[2], normals[2])
        np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1)

    def test_near_eye_projection(self):
        np.testing.assert_allclose(project(np.array([.0156, 1.5006, .0659])), [506.2, 186], atol=.1)

    def test_bounds(self):
        for value in (0, -1, 1.01, np.nan):
            with self.assertRaises(ValueError):
                apply(None, value)
