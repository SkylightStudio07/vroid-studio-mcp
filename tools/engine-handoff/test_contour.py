import unittest

import numpy as np

from merge_face import HEAD, MergeError, contour_offsets


class ContourTest(unittest.TestCase):
    def setUp(self):
        self.package = dict(accessories_only=True, vertex_count=2, additions=[dict(bone_name=HEAD)],
                            contour_delta_world=[[.006, 0, 0], [0, 0, 0]])
        self.binding = {'source_to_current': {HEAD: [[0, -1, 0, 4], [1, 0, 0, 1],
                                                    [0, 0, 1, 3], [0, 0, 0, 1]]}}

    def test_head_vectors_ignore_translation(self):
        head = np.diag([1., 2., 1., 1.])
        head[:3, 3] = [8, 9, 10]
        actual = contour_offsets(self.package, self.binding, head)
        np.testing.assert_allclose(actual, [[0, .012, 0], [0, 0, 0]])

    def test_invalid_inputs(self):
        for override in [dict(accessories_only=False), dict(additions=[]), dict(vertex_count=3),
                         dict(contour_delta_world=[[0, 0, 0], [.016, 0, 0]]),
                         dict(contour_delta_world=[[0, 0, 0], [0, np.nan, 0]])]:
            with self.subTest(override=override), self.assertRaises(MergeError):
                contour_offsets({**self.package, **override}, self.binding, np.eye(4))
        for binding in [None, {'source_to_current': {}}, {'source_to_current': {HEAD: np.zeros((4, 4))}}]:
            with self.assertRaises(MergeError):
                contour_offsets(self.package, binding, np.eye(4))


if __name__ == '__main__':
    unittest.main()
