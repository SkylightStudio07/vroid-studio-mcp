import unittest

import numpy as np
from review_silk import coverage, delta
from silk_fit import HAIR, controls


class SilkFitTests(unittest.TestCase):
    def test_profile(self):
        cfg = {
            "version": 1,
            "source": {"Open": "ok"},
            "rose": 0.5,
            "lip": 0.7,
            "sheen": 0.9,
        }
        self.assertEqual(controls(cfg, "ok")["rose"], 0.5)
        with self.assertRaises(ValueError):
            controls(cfg, "other")
        for key, value in [("rose", 1.1), ("lip", -0.2), ("sheen", float("nan"))]:
            with self.assertRaises(ValueError):
                controls({**cfg, key: value}, "ok")

    def test_materials(self):
        names = {n for group in HAIR.values() for n in group}
        self.assertEqual(len(names), 14)
        self.assertNotIn("06_Graphite_Ribbon", names)
        self.assertNotIn("23_Braid_Tie", names)

    def test_delta(self):
        a = np.array([[[255, 140, 208]]], dtype=np.uint8)
        b = np.array([[[15, 164, 189]]], dtype=np.uint8)
        self.assertEqual(delta(a, b).item(), 240)
        self.assertEqual(delta(b, a).item(), 240)
        with self.assertRaises(ValueError):
            delta(a, b[:0])

    def test_iris(self):
        a = np.zeros((680, 1100), dtype=np.uint8)
        b = a.copy()
        eye = (2, 4, 6)
        self.assertEqual(coverage(a, b, eye), 0)
        for i in eye:
            b[0, 0] = i
            with self.assertRaises(ValueError):
                coverage(a, b, eye)
