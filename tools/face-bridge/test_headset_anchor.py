import unittest
from types import SimpleNamespace

import numpy as np

from headset_anchor import apply, audit, CORNERS, TIPS


class AnchorTest(unittest.TestCase):
    def setUp(self):
        self.original = np.zeros((4047, 3), dtype=np.float32)
        self.old = self.original.copy()
        self.old[1948, 1] = .0016
        self.old[1931, 1] = -.00214

    def test_height_is_relative_to_inner_corner(self):
        sample = audit(self.old, self.original)['canthi']
        self.assertAlmostEqual(sample['before']['screenRight']['slopeChangeMm'], -3.74, places=5)
        self.assertEqual(sample['after']['screenRight']['slopeChangeMm'], 0)

    def test_both_sides_and_lashes(self):
        for pair in [*CORNERS.values(), *TIPS.values()]:
            new = self.original.copy()
            new[list(pair), 1] = [-.00004, .00004]
            with self.assertRaisesRegex(ValueError, 'vertical drift'):
                audit(self.old, new)

    def test_excludes_width_depth_and_invalid_numbers(self):
        for axis, value in [(0, .0001), (1, np.nan), (2, .0001)]:
            new = self.original.copy()
            new[0, axis] = value
            with self.assertRaises(ValueError):
                audit(self.old, new)

    def test_preserve_other_targets(self):
        names = ['VertexViewOrbitPlus', 'VertexViewOrbitMinus', 'Fcl_EYE_Close']
        parts = [dict(targets=[dict(POSITION=x, NORMAL=x+1) for x in [976,978,721]])
                 for _ in range(6)]
        face = dict(extras=dict(targetNames=names), primitives=parts)
        model = SimpleNamespace(json=dict(meshes=[face]),
                                view=lambda i: self.old if i >= 976 else self.original)
        apply(model)
        for p in parts:
            self.assertEqual(p['targets'], [dict(POSITION=x, NORMAL=x+1) for x in [859,861,721]])
