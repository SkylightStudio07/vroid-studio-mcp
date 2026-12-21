"""Numerical guards for reference-driven jaw editing."""

import unittest

import numpy as np
from jaw import boundary, envelope, fit, normals, validate


class JawTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array(
            [[-1.0, 1, 0], [1, 1, 0], [1, 2, 0], [-1, 2, 0], [0, 1.5, 0], [0, 20, 0]]
        )
        self.faces = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        self.ids = {"Face_": np.arange(5), "EyeWhite_": np.array([5])}

    def test_boundary(self):
        np.testing.assert_array_equal(boundary(self.faces), np.arange(4))
        new = self.points.copy()
        new[1, 1] += 0.2
        with self.assertRaisesRegex(ValueError, "boundary"):
            validate(None, {}, self.ids, self.points, new, self.faces)

    def test_flip(self):
        new = self.points.copy()
        new[4, 1] = 0.7
        with self.assertRaisesRegex(ValueError, "fold risk"):
            validate(None, {"targets": []}, self.ids, self.points, new, self.faces)

    def test_protection(self):
        new = self.points.copy()
        new[5, 1] += 0.5
        with self.assertRaisesRegex(ValueError, "Protected"):
            validate(None, {}, self.ids, self.points, new, self.faces)

    def test_edge_interpolation(self):
        grid = np.array([0.0, 0.25, 0.5, 0.75])
        p = self.points.copy()
        p[:, 1] += 0.4 * p[:, 0]
        np.testing.assert_allclose(envelope(p, self.faces, grid), grid * 0.4)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            envelope(p, self.faces, np.array([0.0, 2.0]))

    def test_normals(self):
        new = self.points.copy()
        new[4, 2] = 0.2
        n = np.tile([0.0, 0.0, 1.0], (len(new), 1))
        after = normals(self.points, self.faces, new, n)
        np.testing.assert_array_equal(after[:4], n[:4])
        np.testing.assert_allclose(np.linalg.norm(after, axis=1), 1)

    def test_limits(self):
        cfg = {"narrow": 0.3, "liftMm": 1, "radiusMm": 3, "strength": 1}
        with self.assertRaisesRegex(ValueError, "limits"):
            fit(self.points, self.faces, 0.65, cfg)
