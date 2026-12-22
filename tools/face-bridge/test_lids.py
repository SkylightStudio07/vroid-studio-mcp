import unittest

import numpy as np
from lid_fit import controls, smooth
from review_lids import measure


class LidTests(unittest.TestCase):
    def test_source_and_limits(self):
        cfg = {
            "version": 1,
            "source": {"Open": "accepted"},
            "depthMm": 1.4,
            "wetLine": 0.9,
            "warmth": 0.55,
            "down": 0.18,
            "up": 0.8,
        }
        self.assertEqual(controls(cfg, "accepted"), {"wetLine": 0.9, "warmth": 0.55})
        with self.assertRaises(ValueError):
            controls(cfg, "other")
        for key, bad in [
            ("depthMm", 2.1),
            ("wetLine", -1),
            ("down", 0.35),
            ("up", float("nan")),
        ]:
            with self.assertRaises(ValueError):
                controls({**cfg, key: bad}, "accepted")

    def test_taper(self):
        np.testing.assert_allclose(
            smooth(np.array([-2.0, 0.0, 0.5, 1.0, 2.0])), [0, 0, 0.5, 1, 1]
        )

    def test_one_pixel_leak(self):
        a = np.zeros((680, 1100), dtype="uint8")
        labels = (2, 4, 6)
        with self.assertRaises(ValueError):
            measure(a, labels, True)
        a[110, 45] = 6
        self.assertEqual(measure(a, labels, True)["linerY"], 110.0)
        for i in labels[:2]:
            a[55, 55] = i
            with self.assertRaises(ValueError):
                measure(a, labels, True)
            self.assertEqual(measure(a, labels, False)["white"], int(i == 4))
