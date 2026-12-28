import unittest

import numpy as np

from headset_axis import align


class AxisTests(unittest.TestCase):
    def test_mirrored_rigid_shift(self):
        p = np.array([[-.05, 1.5, .05], [-.03, 1.49, .06], [0, 1.49, .08],
                      [.03, 1.49, .06], [.05, 1.5, .05]], dtype=np.float32)
        original = p.copy()
        result = align(p, [0, 1, 3, 4])
        np.testing.assert_array_equal(original, p)
        np.testing.assert_array_equal(result[2], p[2])
        np.testing.assert_allclose((result-p)*1000, [[2.15, 0, .72]]*2 + [[0, 0, 0]]
                                   + [[-2.15, 0, .72]]*2, atol=1e-5)

    def test_invalid_selection(self):
        for x in [0, 1, np.nan]:
            with self.assertRaises(ValueError):
                align(np.array([[1., 0, 0], [x, 0, 0]]), [0, 1])
