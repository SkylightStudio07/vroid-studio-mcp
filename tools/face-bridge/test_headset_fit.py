import unittest
from pathlib import Path

import numpy as np
from headset_fit import LIMITS, controls, orientation, validate_smile
from headset_surface import field, low_jaw, neon_face, rear_cheek, round_cheek, sculpt_edge, transform, upper_cheek
from review_headset import lip_marks, reference_offsets
from style import load


class HeadsetFitTests(unittest.TestCase):
    def test_upper_cheek(self):
        cfg = load(Path(__file__).with_name("render") / "headset-upper-25f.json")
        strength = controls(cfg)["upperStrength"]
        for value in (0, 1.01, np.nan, True, "1"):
            with self.assertRaises(ValueError):
                controls({**cfg, "upperStrength": value})
        with self.assertRaises(ValueError):
            controls({**cfg, "neonStrength": 1})
        fixed = np.array([
            [0., 1409, 56], [52, 1440, 15], [16, 1442, 66],
            [62, 1483, 37], [62, 1509, 10], [58, 1464, -40],
        ])
        np.testing.assert_array_equal(upper_cheek(fixed, strength), fixed)
        p = np.array([[60., 1452, 12], [68, 1468, 8], [50, 1475, 56]])
        q = upper_cheek(p.copy(), strength)
        self.assertGreater(np.linalg.norm(q - p, axis=1).max(), 0.1)
        mirror = [-1, 1, 1]
        np.testing.assert_allclose(upper_cheek(p * mirror, strength), q * mirror)
        np.testing.assert_allclose(upper_cheek(p, 0.75), 0.75 * q + 0.25 * p)

    def test_neon(self):
        cfg = load(Path(__file__).with_name("render") / "headset-neon-25e.json")
        strength = controls(cfg)["neonStrength"]
        for value in (0, 1.01, np.nan, True, "1"):
            with self.assertRaises(ValueError):
                controls({**cfg, "neonStrength": value})
        with self.assertRaises(ValueError):
            controls({**cfg, "edgeStrength": 1})
        fixed = np.array([[15., 1440, 68], [63, 1483, 37], [39, 1358, 55]])
        np.testing.assert_array_equal(neon_face(fixed, strength), fixed)
        p = np.array([[0., 1407, 56], [30, 1423, 28], [60, 1460, 8]])
        q = neon_face(p.copy(), strength)
        self.assertGreater(np.linalg.norm(q - p, axis=1).max(), 1)
        mirror = [-1, 1, 1]
        np.testing.assert_allclose(neon_face(p * mirror, strength), q * mirror)
        np.testing.assert_allclose(neon_face(p, 0.75), 0.75 * q + 0.25 * p)

    def test_edge(self):
        cfg = load(Path(__file__).with_name("render") / "headset-edge-25d.json")
        strength = controls(cfg)["edgeStrength"]
        for value in (0, 1.01, np.nan, True, "1"):
            with self.assertRaises(ValueError):
                controls({**cfg, "edgeStrength": value})
        with self.assertRaises(ValueError):
            controls({**cfg, "roundness": 1})
        pinned = np.array([[15., 1440, 68], [63, 1483, 37], [39, 1412, -40]])
        np.testing.assert_array_equal(sculpt_edge(pinned, strength), pinned)
        p = np.array([[0., 1411, 56], [35, 1425, 25], [66, 1470, 17], [66, 1470, -21]])
        q = sculpt_edge(p, strength)
        self.assertAlmostEqual(p[0, 1] - q[0, 1], 3.92)
        self.assertGreater(q[1, 1], p[1, 1])
        self.assertLess(q[2, 0], p[2, 0])
        self.assertLess(q[3, 0], q[2, 0])
        mirror = [-1, 1, 1]
        np.testing.assert_allclose(sculpt_edge(p * mirror, strength), q * mirror)

    def test_round_cheek(self):
        cfg = load(Path(__file__).with_name("render") / "headset-curve-25c.json")
        strength = controls(cfg)["roundness"]
        for value in (0, 1.36, np.nan, True, "1"):
            with self.assertRaises(ValueError):
                controls({**cfg, "roundness": value})
        with self.assertRaises(ValueError):
            controls({**cfg, "rearPull": 1})
        fixed = np.array([[32., 1445, 62], [47, 1480, 37], [39, 1412, -40]])
        np.testing.assert_array_equal(round_cheek(fixed, strength), fixed)
        p = np.array([[0., 1408, 56], [30, 1424, 29], [43, 1434, 16]])
        q = round_cheek(p, strength)
        self.assertAlmostEqual(q[0, 1] - p[0, 1], 2.4)
        self.assertTrue((q[1:, 1] < p[1:, 1]).all())
        self.assertTrue((q[1:, 0] > p[1:, 0]).all())
        mirror = [-1, 1, 1]
        np.testing.assert_allclose(round_cheek(p * mirror, strength), q * mirror)

    def test_rear_cheek(self):
        cfg = load(Path(__file__).with_name("render") / "headset-cheek-25b.json")
        pull = controls(cfg)["rearPull"]
        for value in (0, 1.1, np.nan):
            with self.assertRaises(ValueError):
                controls({**cfg, "rearPull": value})
        with self.assertRaises(ValueError):
            controls({**cfg, "jawTaper": 2.9})
        fixed = np.array([
            [0., 1408, 54], [35, 1408, -15], [34, 1488, 55], [38, 1445, 48]
        ])
        np.testing.assert_array_equal(rear_cheek(fixed, pull), fixed)
        side = np.array([[68.5, 1458, -10], [63.8, 1458, 0], [60.7, 1458, 10]])
        changed = rear_cheek(side, pull)
        np.testing.assert_array_equal(changed[:, 1:], side[:, 1:])
        np.testing.assert_allclose(rear_cheek(side * [-1, 1, 1], pull), changed * [-1, 1, 1])
        self.assertTrue((np.diff(changed[:, 0]) > 0).all())

    def test_mandible_profile(self):
        cfg = load(Path(__file__).with_name("render") / "headset-jaw-25.json")
        for key in ("jawTaper", "underLift", "lowDegrees"):
            for value in (0, 12, np.nan):
                with self.assertRaises(ValueError):
                    controls({**cfg, key: value})
        with self.assertRaises(ValueError):
            controls({**cfg, "chinDrop": 1.5})
        params = controls(cfg)
        fixed = np.array(
            [[0, 1415, 19.9], [29, 1429, 3.8], [16, 1440, 65], [42, 1484, 45]]
        )
        np.testing.assert_array_equal(field(fixed, params), 0)
        np.testing.assert_array_equal(low_jaw(fixed, params["lowDegrees"]), 0)
        samples = np.array([[-49, 1443, 32], [49, 1443, 32], [0, 1408, 54]])
        left, right, tip = field(samples, params)
        np.testing.assert_allclose(left, right * [-1, 1, 1])
        self.assertLess(right[0], -2)
        self.assertGreater(tip[2], 1)
        self.assertLess(abs(tip[1]), 0.5)
        left, right, tip = low_jaw(samples, params["lowDegrees"])
        np.testing.assert_allclose(left, right * [-1, 1, 1])
        self.assertLess(tip[1], -4)
        self.assertLess(tip[2], 0)

    def test_smile_profile(self):
        cfg = load(Path(__file__).with_name("render") / "headset-smile-22.json")
        for key in ("lipShift", "cornerTilt", "centerLift"):
            for val in (0, 5, np.nan):
                with self.assertRaises(ValueError):
                    controls({**cfg, key: val})
        with self.assertRaises(ValueError):
            controls({**cfg, "jawFill": 0.7})
        pts = np.array(
            [
                [-12, 1446, 70],
                [0, 1444, 72],
                [12, 1446, 70],
                [0, 1465, 84],
                [0, 1418, 61],
                [45, 1446, 56],
                [0, 1444, 3],
            ]
        )
        d = field(pts, controls(cfg))
        np.testing.assert_array_equal(d[3:], 0)
        self.assertLess(d[0, 1], d[2, 1])
        self.assertGreater(d[1, 1], d[2, 1])
        np.testing.assert_array_equal(field(pts[[1, 1]], controls(cfg)), d[[1, 1]])

    def test_smile_protects_jaw_and_speech(self):
        base = {"xyz": np.array([[0.0, 1.412, 0.05]]), "dp": np.zeros((1, 1, 3))}
        for key in ("xyz", "dp"):
            with self.assertRaisesRegex(ValueError, "Non-local"):
                validate_smile(base, {**base, key: base[key] + 0.001}, None, [])

    def test_smile_camera_units(self):
        ref = np.full((1536, 1024, 3), 255, dtype=np.uint8)
        with self.assertRaises(ValueError):
            lip_marks(ref)
        ref[234, 496:513] = 64
        render = ref[120:280, 410:580].repeat(5, 0).repeat(5, 1)
        self.assertEqual(lip_marks(ref), lip_marks(render))
        self.assertEqual(lip_marks(ref)["middle"], 234.5)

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
