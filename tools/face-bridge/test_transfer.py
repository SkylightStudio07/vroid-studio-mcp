"""Offline tests for surface transfer and camera fitting."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import reference_camera as camera
from surface_style import VERSION, classify, controls, inventory


class SurfaceTests(unittest.TestCase):
    def test_protection_precedes_override(self):
        for name in [
            "FaceBridge_08_EyeIris",
            "Body_CLOTH",
            "FaceEyeline",
            "Hair_Brows",
        ]:
            self.assertEqual(classify(name, {name: "metal"})[0], "locked")
        self.assertEqual(classify("FaceBridge_40_Field_Belt", {})[0], "leather")
        self.assertEqual(classify("Kit", {})[0], "skip")
        self.assertEqual(classify("Kit", {"Kit": "armor"})[0], "armor")

    def test_map_compatibility(self):
        transform = {"offset": [0, 0], "scale": [1, 1]}
        base = {"index": 7, "extensions": {"KHR_texture_transform": transform}}
        shade = {"index": 7}
        mat = {
            "name": "Hair",
            "pbrMetallicRoughness": {"baseColorTexture": base},
            "extensions": {"VRMC_materials_mtoon": {"shadeMultiplyTexture": shade}},
        }
        model = SimpleNamespace(json={"materials": [mat]})

        def kind():
            return inventory(model, {})[0]["class"]

        self.assertEqual(kind(), "hair")
        transform["rotation"] = 0.1
        self.assertEqual(kind(), "skip")
        transform.clear()
        shade["index"] = 6
        self.assertEqual(kind(), "skip")
        with self.assertRaises(ValueError):
            inventory(model, {"missing": "fabric"})

    def test_target_keeps_its_colors(self):
        def profile(v):
            entry = {"tones": [[v * 50, 23, 41]] * 5, "contrast": v, "linePx": 2}
            return {
                "version": VERSION,
                "size": [1024, 1536],
                "classes": {"fabric": entry},
            }

        donor, target = profile(2), profile(1)
        result = controls(donor, target, "denim")
        self.assertEqual(result["tones"], target["classes"]["fabric"]["tones"])
        self.assertAlmostEqual(result["contrast"], 1.35)
        self.assertIsNone(controls(donor, target, "metal"))
        with self.assertRaises(ValueError):
            controls({}, target, "fabric")


class CameraTests(unittest.TestCase):
    def setUp(self):
        names = ["hips", "head", "leftHand", "rightHand", "leftFoot", "rightFoot"]
        offsets = [
            (0, 0),
            (0, 0.7),
            (0.4, 0.32),
            (-0.4, 0.32),
            (0.2, -0.8),
            (-0.2, -0.8),
        ]
        positions = {
            k: np.array([x, y, 0.0]) for k, (x, y) in zip(names, offsets, strict=True)
        }
        parents = {k: None if k == "hips" else "hips" for k in names}
        skeleton = patch.object(camera, "skeleton", return_value=(positions, parents))
        skeleton.start()
        self.addCleanup(skeleton.stop)
        self.cfg = {
            "size": [640, 900],
            "adjust": False,
            "marks": {
                k: [310 + 480 * x, 401 - 480 * y]
                for k, (x, y) in zip(names, offsets, strict=True)
            },
        }

    def test_camera_only(self):
        fit = camera.fit(None, self.cfg)
        self.assertLess(fit["meanPx"], 0.01)
        self.assertEqual(fit["views"]["match"][9], {})

    def test_invalid_marks(self):
        for extra in [
            {"margin": 0.5},
            {"marks": {}},
            {"lock": ["unknown"]},
            {"anchors": {"head": ["hips", [0, 0, 0]]}},
            {"pose": {"head": [0, 0, 0, float("nan")]}},
        ]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                camera.fit(None, {**self.cfg, **extra})
