import unittest

import numpy as np
from contour_fit import GROUPS, settings
from review_contour import occlusion
from style import RENDER, load


class ContourTests(unittest.TestCase):
    def test_sources(self):
        cfg = load(RENDER / "headset-contour.json")
        for sha in cfg["source"].values():
            self.assertIn("tip", settings(cfg, sha))
        with self.assertRaises(ValueError):
            settings(cfg, "unknown")

    def test_controls(self):
        cfg = load(RENDER / "headset-contour.json")
        for k, v in (("jaw", 0), ("center", 1), ("tip", float("nan"))):
            with self.assertRaises(ValueError):
                settings({**cfg, k: v}, cfg["source"]["Unity"])

    def test_materials(self):
        ids = [i for _, indices, _, _ in GROUPS for i in indices]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(set(ids).isdisjoint([0, 1, 3, 4, 5, 6]))
        self.assertEqual(len(ids), 19)

    def test_hair_changes(self):
        a = np.array([[2, 11, 2, 3]])
        self.assertEqual(occlusion(a, np.array([[11, 2, 2, 3]]), [2], [11]), 2)
        with self.assertRaises(ValueError):
            occlusion(a, np.array([[3, 11, 2, 3]]), [2], [11])
        with self.assertRaises(ValueError):
            occlusion(a, np.array([[11, 11, 2, 3]]), [2], [])
