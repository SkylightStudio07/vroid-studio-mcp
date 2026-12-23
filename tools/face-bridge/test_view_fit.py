import unittest

import numpy as np
from view_fit import KEYS, validate


class ViewFitTests(unittest.TestCase):
    def setUp(self):
        self.xyz = np.eye(3) * 0.001
        self.tri = np.array([[0, 1, 2]])

    def test_range(self):
        self.assertAlmostEqual(
            validate(np.ones((3, 3)) * 0.001, self.xyz, self.tri), np.sqrt(3)
        )
        for val in (0.002, 0, np.nan):
            with self.assertRaises(ValueError):
                validate(np.full((3, 3), val), self.xyz, self.tri)

    def test_flip(self):
        with self.assertRaisesRegex(ValueError, "Inverted"):
            validate(self.xyz[[1, 0, 2]] - self.xyz, self.xyz, self.tri)

    def test_key_names(self):
        self.assertEqual(len(set(KEYS)), 7)
        for side in ("Plus", "Minus"):
            self.assertIn("Orbit" + side, KEYS)
            self.assertIn("Turn" + side, KEYS)
