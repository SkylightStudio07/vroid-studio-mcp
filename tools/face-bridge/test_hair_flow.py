"""Reference stroke and strand topology checks."""

import unittest
from types import SimpleNamespace

import numpy as np
from hair_flow import project, rings, trace, tune
from review_hair import streak_error


class FlowTests(unittest.TestCase):
    def test_follow_connected_ink(self):
        image = np.full((40, 72, 4), 255, np.uint8)
        image[:, 16:20, :3] = 64
        image[:, 41:51, :3] = 0
        cfg = {
            "traceStart": [18, 4],
            "traceEnd": 28,
            "pixelScale": 2,
            "anchor": [18, 4],
            "renderAnchor": [300, 130],
        }
        streak = trace(image, cfg)
        np.testing.assert_allclose(streak[0], [300, 130, 8])
        np.testing.assert_allclose(streak[-1], [300, 178, 8])
        image[12:18, :, 3] = 0
        with self.assertRaisesRegex(ValueError, "Lost"):
            trace(image, cfg)

    def test_projection(self):
        np.testing.assert_allclose(project(np.array([[0, 1484, 35]])), [[420, 590]])
        mask = np.zeros((920, 840), bool)
        mask[:, 310:326] = True
        reference = np.array([[318, 230, 16], [318, 231, 16]])
        self.assertEqual(streak_error(mask, reference)["centerErrorPx"], 0)
        with self.assertRaises(ValueError):
            streak_error(~np.ones_like(mask), reference)

    def test_cap_distances(self):
        faces = []
        for j in range(4):
            for v in range(3):
                a, b = 3 * j + v, 3 * j + (v + 1) % 3
                faces.extend([[a, b, a + 3], [b, a + 3, b + 3]])
        for i in range(3):
            faces.extend([[15, i, (i + 1) % 3], [16, 12 + i, 12 + (i + 1) % 3]])
        np.testing.assert_array_equal(
            rings(np.arange(17), np.array(faces)), np.arange(15).reshape(5, 3)
        )
        with self.assertRaises(ValueError):
            rings(np.arange(17), np.array(faces + [[15, 16, 1]]))

    def test_spring_scope(self):
        active = {
            "name": "A",
            "colliderGroups": [1],
            "joints": [{"node": i} for i in range(11)],
        }
        model = SimpleNamespace(
            json={
                "extensions": {"VRMC_springBone": {"springs": [{"name": "B"}, active]}}
            }
        )
        tune(model, {"chains": ["A"]})
        self.assertEqual(active["joints"][-1], {"node": 10})
        self.assertLess(
            active["joints"][-2]["dragForce"], active["joints"][0]["dragForce"]
        )
        with self.assertRaises(ValueError):
            tune(model, {"chains": ["C"]})
