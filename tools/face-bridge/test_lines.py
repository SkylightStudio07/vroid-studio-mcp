"""Guards for the final line and color pass."""

import unittest
from types import SimpleNamespace

import numpy as np
from lines import RENDER, check_layer, load, settings, verify


class LineTests(unittest.TestCase):
    def test_reviewed_controls(self):
        for key in ("Rose", "Headset"):
            profile = load(RENDER / (key.lower() + "-lines.json"))
            self.assertEqual(settings(profile, key)["jaw"], profile["jaw"])
            for field in ("tip", "hairWidth", "lip", "neckShade"):
                with self.assertRaises(ValueError):
                    settings({**profile, field: -0.1}, key)
            with self.assertRaises(ValueError):
                settings(profile, "other")

    def test_lid_and_aperture(self):
        for layer, size in (("portrait", 1024), ("contour", 256)):
            old = np.ones((size, size, 4), np.uint8)
            new = old.copy()
            new[int(0.83 * size), size // 2, 1] = 100
            self.assertEqual(check_layer(layer, old, new), 1)
            new[size // 2, size // 3, 1] = 0
            with self.assertRaises(ValueError):
                check_layer(layer, old, new)

    def test_opacity_and_neck(self):
        old = np.full((512, 16, 4), 255, np.uint8)
        new = old.copy()
        new[0, 0, 3] = 0
        with self.assertRaisesRegex(ValueError, "Coverage"):
            check_layer("strands", old, new)
        new = old.copy()
        new[411, 0, 0] = 0
        with self.assertRaisesRegex(ValueError, "neck"):
            check_layer("neck", old, new)

    def test_no_geometry_changes(self):
        doc = {
            "textures": [],
            "images": [],
            "bufferViews": [],
            "buffers": [],
            "meshes": [],
        }
        m = SimpleNamespace(json=doc, bin=b"initial")
        with self.assertRaisesRegex(ValueError, "buffer"):
            verify(m, SimpleNamespace(json=doc, bin=b"edited"), [])
        with self.assertRaisesRegex(ValueError, "Unrelated"):
            verify(m, SimpleNamespace(json={**doc, "meshes": [{}]}, bin=m.bin), [])
