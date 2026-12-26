import unittest
from collections import Counter

import numpy as np

from headset_deck import SIDES, sample, select, skinning, tube


class DeckTest(unittest.TestCase):
    def test_arc_resampling(self):
        curve = np.array([[0, 0, 1], [0, 0, 1], [0, 0, 3], [0, 0, 4]])
        np.testing.assert_allclose(sample(curve, [0, .5, 1])[:, 2], [1, 2.5, 4])
        with self.assertRaises(ValueError):
            sample(curve[:2], [0, 1])

    def test_bangs_and_forward_locks_excluded(self):
        def lock(x, y, z):
            return dict(seq=[[0, .45, -.05, .01, .02, 0, 1, 0], [x, y, z, .001, .001, 0, 1, 0]],
                        colors=np.zeros((16, 3)).tolist())
        cards = [lock(x, -.18, -.18) for x in np.linspace(-.2, .2, 12)]
        cards.extend([lock(0, .3, -.1), lock(.03, -.1, .1)])
        chains = [dict(joints=[[0, .44, -.06], [x, -.15, -.18]]) for x in [-.2, .2]]
        layers = select(cards, chains, np.linspace(0, 1, 15))
        self.assertEqual([i for group in layers for i, *_ in group], list(range(12)))
        self.assertEqual(layers[0][0][1], 0)
        self.assertEqual(layers[-1][-1][1], 1)
        with self.assertRaises(ValueError):
            select(cards, [], [0, 1])
        cards[0]['seq'][1][4] = float('nan')
        with self.assertRaises(ValueError):
            select(cards, chains, [0, 1])

    def test_tube_is_closed_and_outward(self):
        t = np.linspace(0, 1, 20)
        x, faces, uv = tube(np.c_[t * .04, -t, .1 * t**2], t*.01+.014, t*.003+.006, t)
        directed = Counter((a, b) for f in faces for a, b in zip(f, np.roll(f, 1)))
        for (a, b), count in directed.items():
            self.assertEqual(count, 1)
            self.assertEqual(directed[b, a], 1)
        a, b, c = x[faces.T]
        self.assertGreater((a * np.cross(b, c)).sum(), 0)
        self.assertTrue(((uv >= 0) & (uv <= 1)).all())
        np.testing.assert_allclose(uv[::SIDES, 1], t)

    def test_terminal_bone_is_never_skinned(self):
        slots, weights = skinning(np.array([0, .1, .2, .4, .65]), [0, .2, .4, .6], [14, 15, 16])
        self.assertEqual(set(slots.ravel()), {0, 14, 15, 16})
        np.testing.assert_allclose(weights.sum(axis=1), 1)
        self.assertEqual(weights[0, 0], 1)
        np.testing.assert_allclose(weights[SIDES], [0, .5, .5, 0])
        self.assertEqual(slots[-1, 1], 16)
        self.assertEqual(weights[-1, 1], 1)
