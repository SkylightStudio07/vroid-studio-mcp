"""Check isolation of the Ivory eye layers and render comparisons."""

import unittest

import numpy as np
from eye_finish import RENDER, controls, load
from review_eyes import centers, coverage


class EyeFinishTests(unittest.TestCase):
    def test_profile(self):
        cfg = load(RENDER / "ivory-eyes.json")
        for source in cfg["source"].values():
            gains = controls(cfg, source)
            for key in gains:
                with self.assertRaisesRegex(ValueError, "control"):
                    controls({**cfg, key: float("nan")}, source)
        with self.assertRaisesRegex(ValueError, "Ivory"):
            controls(cfg, "unknown")

    def test_material_isolation(self):
        a = np.zeros((680, 1100), dtype=np.uint8)
        a[100, 201] = 2
        b = a.copy()
        b[11, 1] = 19
        self.assertEqual(coverage(a, b, (2, 4, 6)), 1)
        b[100, 201] = 4
        with self.assertRaisesRegex(ValueError, "boundaries"):
            coverage(a, b, (2, 4, 6))

    def test_gaze(self):
        eye = np.zeros((680, 1100), dtype=bool)
        eye[210:280, 210:260] = True
        with self.assertRaisesRegex(ValueError, "both"):
            centers(eye)
        eye[210:280, 780:830] = True
        self.assertEqual(centers(eye), [234.5, 804.5])
