"""Offline checks for the cel profiles and eye protection."""

import copy
import unittest

import numpy as np
from cel import eye_guard, tune, validate
from style import RENDER, load


class CelTests(unittest.TestCase):
    def test_profiles(self):
        for variant in ("rose", "headset"):
            cfg = load(RENDER / (variant + "-cel.json"))
            validate(cfg)
            for delta in (
                {"shadow": float("nan")},
                {"blush": -1},
                {"cel": 1.1},
                {"light": [0, 0, -1]},
                {"skinShade": [1, 2, 0]},
            ):
                with self.assertRaises(ValueError):
                    validate({**cfg, **delta})

    def test_eye_bounds(self):
        before = np.zeros((1024, 1024, 4), dtype=np.uint8)
        after = before.copy()
        after[655, 560, 0] = 1
        eye_guard(before, after)
        for x in (142, 454, 569, 881):
            after[470, x, 1] = 1
            with self.assertRaises(ValueError):
                eye_guard(before, after)
            after[470, x, 1] = 0

    def test_ramp_preserves_stronger_ramp_and_outline(self):
        settings = {
            "shadingShiftFactor": -0.1,
            "shadingToonyFactor": 0.97,
            "shadeColorFactor": [0.7, 0.7, 0.7],
            "outlineWidthFactor": 0.001,
        }
        mat = {"extensions": {"VRMC_materials_mtoon": settings}}
        before = copy.deepcopy(mat)
        cfg = load(RENDER / "rose-cel.json")
        tune(mat, "hair", {**cfg, "cel": 0})
        self.assertEqual(mat, before)
        tune(mat, "hair", cfg)
        self.assertEqual(settings["outlineWidthFactor"], 0.001)
        self.assertEqual(settings["shadingToonyFactor"], 0.97)
        self.assertLess(settings["shadeColorFactor"][1], 0.7)
