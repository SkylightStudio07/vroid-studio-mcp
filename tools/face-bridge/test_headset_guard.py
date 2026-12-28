import unittest

import numpy as np

from headset_guard import eye_row, verify_lock
from headset_inner import GUIDES, lock
from headset_temple import GUIDES as TEMPLES, temple
from headset_scale import DEFAULT_RATIO, field


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.v, self.normals, self.uv, self.t = lock(GUIDES[3][0], 1, 0, 3)
        self.joints = np.zeros((len(self.v), 4))
        self.weights = np.tile([1., 0., 0., 0.], (len(self.v), 1))

    def test_guides(self):
        for group, guides in GUIDES.items():
            for i, guide in enumerate(guides):
                for sign in [-1, 1]:
                    v, normals, uv, t = lock(guide, sign, i, group)
                    verify_lock(v, t, self.joints, self.weights)
                    self.assertTrue(np.all((uv >= 0) & (uv <= 1)))
                    np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1)

    def test_temple_locks(self):
        for i, guide in enumerate(TEMPLES):
            for side in (-1, 1):
                v, n, uv, t = temple(guide, side, i, 2)
                verify_lock(v, t, self.joints, self.weights)
                self.assertTrue(np.all((uv >= 0) & (uv <= 1)))
                np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1)

    def test_eye_scale(self):
        for side in (-1, 1):
            origin = np.array([side*39.71, 1499., 55.])
            points = np.array([origin, [side*16, 1485., 58.], [side*69, 1507., 44.]])
            for ratio in (DEFAULT_RATIO, 1.1):
                scaled = points + (ratio-1)*field(points)
                np.testing.assert_allclose(scaled-origin, (points-origin)*[ratio, ratio, 1])
        fixed = np.array([[0, 1499, 75], [68, 1440, 45], [54, 1510, 2]])
        np.testing.assert_array_equal(field(fixed), np.zeros_like(fixed))

    def test_missing_and_flipped_faces(self):
        for t in [self.t[:-1], self.t[:, ::-1]]:
            with self.assertRaises(ValueError):
                verify_lock(self.v, t, self.joints, self.weights)

    def test_bad_binding(self):
        self.joints[3, 0] = 4
        with self.assertRaisesRegex(ValueError, 'Detached'):
            verify_lock(self.v, self.t, self.joints, self.weights)

    def test_nonfinite(self):
        self.v[0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, 'non-finite'):
            verify_lock(self.v, self.t, self.joints, self.weights)

    def test_pupil_drift_and_clipping(self):
        row = np.full((180, 3), 230, dtype=int)
        for a, b in [(10, 15), (55, 62), (85, 105), (128, 135)]:
            row[a:b] = 0
        self.assertEqual(eye_row(row)['offsetPx'], 0)
        row[85:90] = 230
        with self.assertRaises(ValueError):
            eye_row(row)
        row[85:90] = 0
        row[128:133] = 230
        with self.assertRaises(ValueError):
            eye_row(row)
