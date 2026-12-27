import unittest

import numpy as np

from headset_flow import RIG, RINGS, SIDES, GENERATED, cavity, envelope, sculpt, spring_fit


class FlowTest(unittest.TestCase):
    def test_asymmetric_envelope(self):
        x = np.array([[0, 1.68, -.18], [0, 1.36, -.17], [0, 1.20, -.16], [0, .99, -.18]])
        left, _, right = [envelope(x, b) for b in range(3)]
        self.assertGreater(right[0, 1], .014)
        self.assertGreater(right[2, 0], right[1, 0] + .04)
        self.assertLess(left[-1, 0], -.04)
        self.assertLess(right[2, 2], -.03)

    def test_tie_is_fixed(self):
        t = np.linspace(0, 1, RINGS)
        line = np.c_[t * .02, 1.64 - t, -.14 - t * .03]
        for part, count in enumerate(GENERATED):
            x = np.tile(line.repeat(SIDES, axis=0), (count, 1))
            y = sculpt(x, part)
            np.testing.assert_allclose(y[::RINGS * SIDES], x[::RINGS * SIDES])
            self.assertGreater(np.max(np.abs(x-y)), .04)

    def test_cavity_excludes_self_and_back_side(self):
        x = np.zeros((12, 3))
        x[6:, 2] = .012
        normals = np.tile([0., 0., 1.], (len(x), 1))
        np.testing.assert_array_equal(cavity(x, normals, np.zeros(12)), 0)
        shadow = cavity(x, normals, np.arange(12) // 6)
        self.assertTrue(np.all(shadow[:6] > .95))
        np.testing.assert_array_equal(shadow[6:], 0)
        x[6:, 2] = .2
        np.testing.assert_array_equal(cavity(x, normals, np.arange(12) // 6), 0)

    def test_only_three_springs_are_retimed(self):
        springs = [dict(name=s, joints=[dict(node=i, gravityPower=.04) for i in range(10)])
                   for s in [*RIG, 'equipment']]
        spring_fit(springs)
        for s in springs[:3]:
            j = s['joints']
            self.assertGreater(j[0]['stiffness'], j[-2]['stiffness'])
            self.assertGreater(j[0]['dragForce'], j[-2]['dragForce'])
            self.assertGreater(j[4]['hitRadius'], j[0]['hitRadius'])
            self.assertEqual(j[-1], dict(node=9, gravityPower=.04))
            self.assertTrue(all(a['gravityPower'] == .04 for a in j))
        self.assertEqual(springs[-1]['joints'][0], dict(node=0, gravityPower=.04))
