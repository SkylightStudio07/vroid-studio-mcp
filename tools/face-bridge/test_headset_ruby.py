import unittest

import numpy as np

from headset_lashes import BAND, ribbon
from headset_ruby import strokes


class RubyTests(unittest.TestCase):
    def test_fixed_aperture_and_taper(self):
        offset, _ = strokes()
        band = offset[:3*len(BAND)].reshape(-1, 3, 3)
        np.testing.assert_array_equal(band[:, 0], 0)
        np.testing.assert_array_equal(band[[0, -1]], 0)
        self.assertTrue(np.all(band[1:-1, 2, 1] > band[1:-1, 1, 1]))
        self.assertTrue(np.all(band[1:-1, 1, 1] > 0))

    def test_separate_ink_strip(self):
        offset, uv = strokes()
        self.assertEqual(offset.shape, ribbon(1, False)[1].shape)
        x, y = (uv*[2048, 512]).T
        self.assertTrue(np.all((x >= 1160) & (x <= 1750)))
        self.assertTrue(np.all((y >= 350) & (y <= 470)))
        self.assertTrue(np.all(np.diff(y[:42].reshape(-1, 3), axis=1) < 0))
