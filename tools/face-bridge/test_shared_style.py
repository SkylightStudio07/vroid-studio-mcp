"""Reference extraction and transfer boundaries."""

import unittest

import numpy as np
from apply_shared import LIMITS, controls
from shared_style import SCHEMA, consensus, patch


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.target = {"version": 1, "art": "held-out", "models": {"Base": "input"}}
        self.rows = [{"art": k, "features": LIMITS.copy()} for k in ("a", "b")]

    def profile(self):
        return {"schema": SCHEMA, "donors": self.rows, "shared": consensus(self.rows)}

    def test_strength(self):
        self.rows[1]["features"]["hairInk"] = 0
        self.rows[0]["features"]["armorInk"] = 99
        self.rows[1]["features"]["armorInk"] = 99
        gains = controls(self.profile(), self.target, "input")
        self.assertAlmostEqual(gains["hairInk"], 0.1)
        self.assertEqual(gains["armorInk"], 1.0)
        self.assertEqual(gains["glintSpan"], 1.0)

    def test_held_out(self):
        with self.assertRaisesRegex(ValueError, "Unapproved"):
            controls(self.profile(), self.target, "alreadyBaked")
        self.rows[1]["art"] = "held-out"
        with self.assertRaisesRegex(ValueError, "target"):
            controls(self.profile(), self.target, "input")

    def test_donors(self):
        for rows in ([], self.rows[:1], self.rows[:1] * 2):
            with self.assertRaises(ValueError):
                consensus(rows)
        profile = self.profile()
        profile["shared"]["hairInk"]["value"] = 1
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            controls(profile, self.target, "input")
        self.rows[1]["features"]["cheekRed"] = np.nan
        with self.assertRaisesRegex(ValueError, "Non-finite"):
            consensus(self.rows)

    def test_patch(self):
        image = np.zeros((8, 8, 4))
        with self.assertRaisesRegex(ValueError, "silhouette"):
            patch(image, [1, 2, 7, 6])
        image[:, :, 3] = 255
        self.assertEqual(patch(image, [1, 2, 7, 6]).shape, (4, 6, 4))
        with self.assertRaisesRegex(ValueError, "rectangle"):
            patch(image, [-1, 2, 7, 6])
