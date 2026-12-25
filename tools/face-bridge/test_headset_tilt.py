import unittest
from pathlib import Path

import numpy as np
from headset_multiview import camera, view_delta
from headset_tilt import HIGH, LOW, build, correct


class TiltTests(unittest.TestCase):
    def setUp(self):
        self.tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        self.points = np.array(
            [
                [-10, 1410, 50],
                [10, 1410, 50],
                [10, 1425, 50],
                [-10, 1425, 50],
                [0, 1411, 57],
                [0, 1411, 57],
            ],
            float,
        )

    def test_fixed_boundary_and_other_mesh(self):
        for key, center in [(HIGH, [0, 1411, 57]), (LOW, [17, 1422, 19])]:
            self.points[4:] = center
            shift = correct(self.points, self.tri, key)
            self.assertEqual(np.flatnonzero(shift.any(axis=1)).tolist(), [4])
            self.assertGreater(shift[4, 1] * (1 if key == HIGH else -1), 0)
        with self.assertRaisesRegex(ValueError, "vertical"):
            correct(self.points, self.tri, 73)

    def test_low_only_fills_deficits(self):
        self.points[4] = [14, 1415, 15]
        self.assertFalse(correct(self.points, self.tri, LOW).any())
        self.points[4] = [14, 1421, 19]
        delta = correct(self.points, self.tri, LOW)[4]
        self.assertEqual(delta[0], 0)
        self.assertGreater(camera(0, -30)[1] @ delta, 0)

    def test_continuity_and_level(self):
        dp = np.zeros((79, 6, 3))
        dp[HIGH] = correct(self.points, self.tri, HIGH) / 1000
        self.points[4] = [14, 1421, 19]
        dp[LOW] = correct(self.points, self.tri, LOW) / 1000
        for pitch in (-4, 0, 4):
            for yaw in (-45, 0, 45):
                self.assertFalse(view_delta({"dp": dp}, yaw, pitch).any())
        for sign in (-1, 1):
            offsets = [
                np.linalg.norm(view_delta({"dp": dp}, 0, sign * x))
                for x in range(4, 30)
            ]
            self.assertTrue(np.all(np.diff(offsets) >= 0))
            self.assertGreater(offsets[-1], 0)
            self.assertLess(max(np.diff(offsets)), 0.2)

    def test_reject_unknown_source(self):
        with self.assertRaisesRegex(ValueError, "Headset 29"):
            build(Path(__file__), Path(__file__), Path(__file__))
