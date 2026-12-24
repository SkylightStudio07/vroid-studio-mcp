import unittest

import numpy as np
from review_outline import sample


class OutlineReview(unittest.TestCase):
    def test_layout(self):
        with self.assertRaises(ValueError):
            sample(np.zeros((800, 850, 3)), True)
        with self.assertRaises(ValueError):
            sample(np.zeros((1536, 1024, 3)), False)

    def test_matched_scale(self):
        source = np.full((1536, 1024, 3), 225, np.uint8)
        for x in range(527, 545):
            y = round(250 - 1.17 * (x - 527))
            source[y:y + 2, x] = 64
        frame = np.repeat(np.repeat(source[120:280, 410:580], 5, axis=0), 5, axis=1)
        self.assertGreater(sample(source, True)["meanPx"], 1)
        self.assertEqual(sample(frame, False), sample(source, True))
        self.assertEqual(sample(np.zeros_like(frame), False)["meanPx"], 0)
