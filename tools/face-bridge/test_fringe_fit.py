import unittest

import numpy as np
from fringe_fit import check_map, controls, strip, topology


class FringeFitTests(unittest.TestCase):
    def test_guard(self):
        cfg = {
            "version": 1,
            "source": {"Open": "ok"},
            "tipMm": 6.6,
            "wingMm": 6.9,
            "creaseMm": 0.44,
            "staticShade": 0.19,
        }
        controls(cfg, "ok")
        with self.assertRaises(ValueError):
            controls(cfg, "old")
        for k, v in (
            ("tipMm", 2),
            ("wingMm", 11),
            ("creaseMm", float("nan")),
            ("staticShade", 1.5),
        ):
            with self.assertRaises(ValueError):
                controls({**cfg, k: v}, "ok")

    def test_ribbon_winding_and_width(self):
        centers = np.array([[0.0, 0.0, 0.0], [0.5, 0.25, 0.0], [1.0, 0.3, 0.0]])
        widths = np.array([0.1, 0.12, 0.01])
        band = strip(centers, widths)
        np.testing.assert_allclose(
            np.linalg.norm(band[::2] - band[1::2], axis=1), widths
        )
        bands = [band] * 3 + [band * [-1, 1, 1]] * 3
        faces, uv = topology(bands, 80)
        self.assertTrue(np.all((uv > 0) & (uv < 1)))
        self.assertEqual(len(faces), 24)
        a, b, c = np.concatenate(bands)[faces - 80].transpose(1, 0, 2)
        self.assertTrue(np.all(np.cross(b - a, c - a)[:, 2] > 0))

    def test_region_guards(self):
        for group, allowed, blocked in [
            ("fringeSkin", 500, 580),
            ("fringeLine", 45, 131),
        ]:
            old = np.zeros((600, 14, 4), dtype=np.uint8)
            new = old.copy()
            new[allowed, 0, 0] = 128
            self.assertEqual(check_map(group, old, new), 1)
            new[blocked, 0, 0] = 1
            with self.assertRaises(ValueError):
                check_map(group, old, new)
