import unittest

import numpy as np

from headset_jaw_preview import fair, turning


class JawPreviewTest(unittest.TestCase):
    def test_smooths_local_bump_and_pins_other_streams(self):
        x, y = np.meshgrid(np.arange(38., 81., 3.), np.arange(1430., 1491., 3.))
        p = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 40.)])
        center = np.flatnonzero((p[:, 0] == 59) & (p[:, 1] == 1460))[0]
        skin = np.arange(len(p))
        np.testing.assert_allclose(fair(p, skin), p, atol=1e-8)
        p[center, 2] += 1
        p = np.vstack([p, [59., 1460., 41.]])
        q = fair(p, skin)
        self.assertLess(q[center, 2], 40.25)
        np.testing.assert_array_equal(q[-1], p[-1])
        np.testing.assert_array_equal(q[p[:, 1] >= 1486], p[p[:, 1] >= 1486])

    def test_turn_measurement(self):
        p = np.array([[10., 1400., 20.], [15., 1450., 20.], [20., 1500., 20.]])
        edges = np.array([[0, 1], [1, 2]])
        self.assertEqual(turning(p, edges, 0, 1), 0)
        p[1, 0] += 5
        self.assertGreater(turning(p, edges, 0, 1), 0)
        with self.assertRaises(ValueError):
            turning(p, edges[:1], 0, 1)
