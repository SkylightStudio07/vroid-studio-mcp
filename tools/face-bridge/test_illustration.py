"""Offline unit checks for the illustration pass."""

import unittest
from types import SimpleNamespace

import numpy as np
from illustration import checked_palette, peak_band, scene, subdivide, validate
from style import RENDER, load


class IllustrationTests(unittest.TestCase):
    def test_palette(self):
        uv = np.array([[0.1, 0.25], [0.2, 0.25], [0.8, 0.25]])
        rows = np.full((32, 256, 4), 255, np.uint8)
        tri = np.array([[0, 1, 2]])
        checked_palette(uv, tri, rows)
        uv[2, 1] = 0.75
        with self.assertRaises(ValueError):
            checked_palette(uv, tri, rows)
        uv[2, 1] = 0.25
        rows[1, 22, 0] = 55
        with self.assertRaises(ValueError):
            checked_palette(uv, tri, rows)

    def test_barycentric_coverage(self):
        pts = np.array([[[0, 0], [2, 0], [0, 1]], [[1, 1], [2, 3], [0, 1]]], float)
        samples, keys = subdivide(pts, 4)
        self.assertEqual(keys.size, 2 * 16 * 3)
        triangles = samples[keys].reshape(2, 16, 3, 2)
        area = np.linalg.det(triangles[:, :, 1:] - triangles[:, :, :1]) / 2
        self.assertTrue((area > 0).all())
        np.testing.assert_allclose(area.sum(1), [1, 1])

    def test_local_ridge(self):
        data = np.full((500, 500, 3), 120, np.uint8)
        self.assertEqual(peak_band(data, 0.25), 0.25)
        data[200] = 255
        data[128, :, 0] = 180
        self.assertAlmostEqual(peak_band(data, 0.25), 128.5 / 500)

    def test_profiles_and_limits(self):
        for name in ("rose", "headset"):
            cfg = load(RENDER / (name + "-illustration.json"))
            validate(cfg)
            for change in (
                {"contact": np.nan},
                {"rays": 32.5},
                {"width": -1},
                {"ink": 1.01},
            ):
                with self.assertRaises(ValueError):
                    validate({**cfg, **change})

    def test_protected_surface(self):
        cfg = load(RENDER / "rose-illustration.json")
        name = "N00_000_00_FaceEyeline_00_FACE (Instance)"
        cfg["outlines"][0]["names"].append(name)
        with self.assertRaisesRegex(ValueError, "protected"):
            scene(SimpleNamespace(json={"materials": [{"name": name}]}), cfg)
