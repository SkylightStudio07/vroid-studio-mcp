import unittest

import numpy as np

from headset_gold import validate


class GoldAtlasTests(unittest.TestCase):
    def setUp(self):
        self.original = np.zeros((1024, 2048, 4), dtype=np.uint8)
        for center in (518, 1530):
            self.original[250:790, center-160:center+160, 3] = 255
        self.bake = self.original.copy()
        for center in (518, 1530):
            self.bake[550:700, center-140:center+140, :3] = [240, 215, 140]

    def test_valid(self):
        validate(self.original, self.bake)

    def test_changed_coverage(self):
        self.bake[321, 555, 3] -= 1
        with self.assertRaisesRegex(ValueError, 'coverage'):
            validate(self.original, self.bake)

    def test_each_eye(self):
        for x in (518, 1530):
            for message, rows, cols, value in [
                ('rim', (500, 600), (-160, -145), 235),
                ('pupil', (465, 525), (-35, 35), 230),
                ('gold', (610, 660), (-70, 70), 100),
            ]:
                with self.subTest(x=x, defect=message):
                    damaged = self.bake.copy()
                    damaged[slice(*rows), x+cols[0]:x+cols[1], :3] = value
                    with self.assertRaisesRegex(ValueError, message):
                        validate(self.original, damaged)


if __name__ == '__main__':
    unittest.main()
