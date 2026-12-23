import unittest
from pathlib import Path

import numpy as np
from headset_fit import LIMITS, controls, orientation
from headset_surface import field, transform
from review_headset import reference_offsets
from style import load


class HeadsetFitTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load(Path(__file__).with_name("render") / "headset-surface.json")

    def test_limits(self):
        self.assertEqual(set(controls(self.cfg)), set(LIMITS))
        for name, limit in LIMITS.items():
            for v in (-1, limit + 0.01, np.nan):
                with self.assertRaises(ValueError):
                    controls({**self.cfg, name: v})

    def test_pinned(self):
        p = np.array([[0, 1405, 20], [45, 1450, -12], [92, 1460, 38], [40, 1614, 62]])
        n = np.tile([0, 0, 1], (len(p), 1))
        moved, normals = transform(p, n, self.cfg)
        np.testing.assert_array_equal(moved, p)
        np.testing.assert_allclose(normals, n, atol=1e-4)

    def test_jaw_profile(self):
        cfg = load(Path(__file__).with_name("render") / "headset-jaw-20b.json")
        params = controls(cfg)
        for v in (0, 1.2, np.nan):
            with self.assertRaises(ValueError):
                controls({**cfg, "jawFill": v})
        with self.assertRaises(ValueError):
            controls({**cfg, "chin": 1})
        fixed = np.array(
            [[0, 1415, 19.9], [29, 1429, 3.8], [0, 1444, 69], [35, 1499, 51]]
        )
        np.testing.assert_array_equal(field(fixed, params), 0)
        left, right = field(np.array([[-32, 1429, 32], [32, 1429, 32]]), params)
        np.testing.assert_allclose(left, right * [-1, 1, 1])
        self.assertGreater(right[0], 1.8)
        self.assertLess(right[1], -2)
        self.assertEqual(right[2], 0)

    def test_contour_profile(self):
        cfg = load(Path(__file__).with_name("render") / "headset-contour-20c.json")
        params = controls(cfg)
        for key, value in (("cheekTrim", 5), ("chinDrop", np.nan), ("jawFill", 1)):
            with self.assertRaises(ValueError):
                controls({**cfg, key: value})
        fixed = np.array(
            [[0, 1415, 19.9], [29, 1429, 3.8], [0, 1444, 69], [61, 1487, 44]]
        )
        np.testing.assert_array_equal(field(fixed, params), 0)
        left, right, tip = field(
            np.array([[-71, 1472, 20], [71, 1472, 20], [0, 1410, 53]]), params
        )
        np.testing.assert_allclose(left, right * [-1, 1, 1])
        self.assertLess(right[0], -3)
        self.assertAlmostEqual(tip[1], -1.55)

    def test_reference_offsets(self):
        ids = np.zeros((800, 850), dtype=np.uint8)
        with self.assertRaises(ValueError):
            reference_offsets(ids)
        ids[510:705, 240:700] = 3
        offsets = reference_offsets(ids)
        self.assertEqual(offsets["chinAbove"], 1)
        self.assertEqual(offsets["leftCheekOutward"], 3.4)

    def test_symmetry(self):
        p = np.array([[50, 1443, 50], [34, 1500, 62], [0, 1406, 65], [0, 1466, 79]])
        mirror = [-1, 1, 1]
        d = field(p, self.cfg)
        np.testing.assert_allclose(field(p * mirror, self.cfg), d * mirror)
        self.assertLess(d[0, 0], -2)
        self.assertLess(d[1, 0], -1)
        self.assertGreater(d[2, 1], 2)
        self.assertLess(d[3, 2], -2)

    def test_pose_and_normal(self):
        p = np.array([[15, 1444, 62], [15, 1430, 62], [16, 1444, 62]], dtype=float)
        q, n = transform(p, np.tile([0, 0, 1], (len(p), 1)), self.cfg)
        self.assertFalse(np.allclose(q[1] - q[0], p[1] - p[0]))
        np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1)
        for axis in np.eye(3)[:2]:
            step = axis * 0.001
            tangent = (
                2 * step + field(p + step, self.cfg) - field(p - step, self.cfg)
            ) / 0.002
            error = (tangent * n).sum(axis=1)
            np.testing.assert_allclose(error[:2], 0, atol=1e-5)
            # At the jaw ramp boundary the second derivative is discontinuous.
            self.assertLess(abs(error[2]), 3e-5)

    def test_flip(self):
        p = np.eye(3)
        tri = np.array([[0, 1, 2]])
        with self.assertRaisesRegex(ValueError, "inversion"):
            orientation(p, p[[1, 0, 2]], tri)
