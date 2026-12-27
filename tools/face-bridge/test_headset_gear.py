import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from headset_gear import PITCH, TRAVEL, mechanism, rotation_streams, weights


class WrenchTests(unittest.TestCase):
    def test_rotation(self):
        axis, pivot = mechanism(dict(rotation=np.eye(3), center=np.zeros(3)))
        points = np.array([[.003, .026, -.001], [-.001, .03, .002], pivot, pivot+.02*axis])
        streams = rotation_streams(points-pivot, axis)
        for mm in np.linspace(0, TRAVEL, 129):
            values = weights(mm)
            self.assertTrue(np.all((0 <= values) & (values <= 1)))
            actual = points + np.tensordot(values[1:], streams, axes=1)
            expected = Rotation.from_rotvec(axis*(-2*np.pi*mm/PITCH)).apply(points-pivot) + pivot
            np.testing.assert_allclose(actual, expected, atol=1e-12)

    def test_endpoints(self):
        np.testing.assert_allclose(weights(0), 0)
        np.testing.assert_allclose(weights(PITCH/4)[1:], [.5, 0, 1])
        np.testing.assert_allclose(weights(PITCH)[1:], 0, atol=1e-12)
        self.assertEqual(weights(TRAVEL)[0], 1)

    def test_invalid_travel(self):
        for value in [-.0001, TRAVEL+.0001, np.nan, np.inf]:
            with self.assertRaises(ValueError):
                weights(value)

    def test_invalid_frame(self):
        for rotation in [np.diag([1, 1, -1]), np.diag([1, 1, .99]), np.eye(2)]:
            with self.assertRaises(ValueError):
                mechanism(dict(rotation=rotation, center=np.zeros(3)))
        with self.assertRaises(ValueError):
            mechanism(dict(rotation=np.eye(3), center=np.full(3, np.nan)))
