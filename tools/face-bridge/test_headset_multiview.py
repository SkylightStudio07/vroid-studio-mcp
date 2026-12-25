import unittest
from pathlib import Path

import numpy as np
from headset_multiview import (
    art_marks,
    camera,
    edges,
    field,
    linearize,
    outline,
    view_delta,
)


class MultiviewTests(unittest.TestCase):
    def test_camera(self):
        for view in [(0, 0, 0), (16, 4, 19), (80, -25, 0)]:
            q = camera(*view)
            np.testing.assert_allclose(q @ q.T, np.eye(2), atol=1e-10)
        np.testing.assert_allclose(camera(0, 0), [[1, 0, 0], [0, -1, 0]])
        np.testing.assert_allclose(camera(90, 0)[0], [0, 0, -1], atol=1e-10)

    def test_extreme_intersections(self):
        xy = np.array([[-2, 0], [0, 2], [2, 0], [0, -2], [0, 0]], float)
        links = edges(np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]))
        samples = np.array([-1.5, 0, 1])
        for axis in (0, 1):
            for sign in (-1, 1):
                values, a, b, t = outline(xy, links, samples, axis, sign)
                np.testing.assert_allclose(values, sign * (2 - abs(samples)))
                pts = xy[a] + t[:, None] * (xy[b] - xy[a])
                np.testing.assert_allclose(pts[:, axis], samples)
                np.testing.assert_allclose(pts[:, 1 - axis], values)
        for bad in ([0.0, 3.0], [5.0]):
            with self.assertRaisesRegex(ValueError, "intersection"):
                outline(xy, links, np.array(bad), 0, 1)

    def test_scanline_jacobian(self):
        xy = np.array([[0.0, 0.0], [2.0, 4.0]])
        links = np.array([[0, 1]])
        basis = camera(0, 0)
        at = np.array([0.5])
        fields = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0]])[:, :, None]
        # The line y=2x crosses at y=1. The first end slides horizontally,
        # the other vertically. Compare against a small finite difference.
        jac, err = linearize(links, fields, xy, basis, 0, 1, at, np.array([1.0]), 1)
        self.assertEqual(err[0], 0.0)
        small = 1e-6
        delta = fields[:, :, 0] @ basis.T * small
        slope = (outline(xy + delta, links, at, 0, 1)[0] - 1) / small
        self.assertAlmostEqual(jac[0, 0], slope[0] / np.sqrt(5), places=5)

    def test_seam_and_unrelated_vertex(self):
        points = np.array(
            [
                [20, 1410, 36],
                [20, 1450, 36],
                [60, 1450, 36],
                [60, 1410, 36],
                [40, 1430, 36],
                [40, 1430, 37],
            ],
            float,
        )
        tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        vectors, mask = field(points, np.unique(tri), tri)
        self.assertEqual(np.flatnonzero(mask).tolist(), [4])
        self.assertEqual(np.flatnonzero(vectors.any(axis=(1, 2))).tolist(), [4])

    def test_view_keys(self):
        dp = np.arange(79, dtype=float).reshape(79, 1, 1) / 1000
        for yaw, pitch, expected in [
            (0, 0, 0),
            (-32, 0, 140),
            (32, 0, 142),
            (80, 0, 73),
            (0, 32, 74),
            (0, -30, 75),
            (180, 0, 0),
        ]:
            np.testing.assert_allclose(view_delta({"dp": dp}, yaw, pitch), expected)

    def test_rejects_different_source(self):
        with self.assertRaisesRegex(ValueError, "original Headset"):
            art_marks(Path(__file__))
