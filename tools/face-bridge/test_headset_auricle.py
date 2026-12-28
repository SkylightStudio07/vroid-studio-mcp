import unittest

import numpy as np

from headset_auricle import ROOTS, pieces, shell
from headset_guard import verify_lock
from headset_inner import lock


class AuricleTest(unittest.TestCase):
    def test_individual_surfaces(self):
        objects = list(pieces())
        for side in (-1, 1):
            objects.extend((3, lock(g, side, i, 3)) for i, g in enumerate(ROOTS))
        for i, (part, (v, normal, uv, faces)) in enumerate(objects):
            with self.subTest(piece=i, part=part):
                verify_lock(v, faces, np.zeros((len(v), 4)), np.tile([1, 0, 0, 0], (len(v), 1)))
                np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1)
                self.assertTrue(((uv >= 0) & (uv <= 1)).all())
                if part == 6:
                    self.assertGreater(uv[:, 1].min(), .5)

    def test_asymmetric_tips_and_clearance(self):
        for side, height in [(-1, 1694), (1, 1702)]:
            x, y, z = shell(side)[0].T*1000
            self.assertTrue((side*x > 0).all())
            self.assertAlmostEqual(y.max(), height)
            self.assertGreater((z+.186*(y-1580)).min(), -17)
