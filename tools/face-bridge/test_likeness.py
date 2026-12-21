"""Small deterministic masks for the optional regional comparison tools."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

if find_spec("skimage"):
    import likeness as lk


@unittest.skipUnless(find_spec("skimage"), "Install scikit-image to run likeness tests")
class LikenessTest(unittest.TestCase):
    def setUp(self):
        self.full = np.ones((28, 32), bool)
        self.art = np.full((28, 32, 3), 128, np.uint8)

    def test_loss_survives_better_color(self):
        new = self.full.copy()
        new[:, 16:] = False
        masks = [self.full, self.full, new]
        old = self.art + 40
        candidate = self.art.copy()
        candidate[~new] = 255
        info = lk.photometry([self.art, old, candidate], masks)
        self.assertEqual(info["common"], 448)
        self.assertGreater(info["color"][1]["medianDE"], 0)
        self.assertEqual(info["color"][2]["medianDE"], 0)
        geo = lk.coverage(masks, required=True)
        self.assertIn("lost", geo["flags"])
        self.assertEqual(geo["views"][1]["recall"], 0.5)
        self.assertGreater(geo["views"][1]["edgePx"], 0)

    def test_missing_prop(self):
        masks = [self.full, self.full, ~self.full]
        self.assertIn("missing", lk.coverage(masks, required=True)["flags"])
        self.assertNotIn("missing", lk.coverage(masks)["flags"])
        self.assertIsNone(lk.photometry([self.art] * 3, masks)["color"])

    def test_displaced_and_thin(self):
        left = self.full.copy()
        left[:, 16:] = False
        self.assertIn(
            "displaced", lk.coverage([left, left, ~left], required=True)["flags"]
        )
        small = left.copy()
        small[3:] = False
        self.assertIsNone(lk.photometry([self.art] * 3, [left, left, small])["color"])

    def test_background_and_no_op(self):
        mask = self.full.copy()
        mask[:, :8] = False
        new = self.art.copy()
        new[~mask] = 0
        self.assertEqual(
            lk.photometry([self.art, self.art, new], [mask] * 3)["renderChange"], 0
        )
        self.assertEqual(lk.coverage([mask] * 3)["views"][1]["iou"], 1)
        self.assertEqual(lk.contour(mask, mask), 0)

    def test_overlay_with_holes(self):
        mask = self.full.copy()
        mask[1:4, 2:5] = False
        result = ~self.full
        for x, y, n in np.array(lk.encode(mask)).reshape(-1, 3):
            result[y, x : x + n] = True
        np.testing.assert_array_equal(mask, result)

    def test_highlights_and_jaw(self):
        lane = (0, 0, 32, 28)
        self.art[4:7] = 255
        self.assertEqual(lk.glints([self.art], [self.full], lane)[0]["widthPx"], 3)
        short = self.full.copy()
        short[-4:] = False
        self.assertEqual(
            lk.scan_edges([self.full, self.full, short], lane)["maePx"], [0, 4]
        )

    def test_redirected_images_and_geometry(self):
        a = SimpleNamespace(
            bin=b"123", json={"materials": [], "images": [{"bufferView": 1}]}
        )
        b = SimpleNamespace(
            bin=b"1234",
            json={"materials": [], "images": [{"bufferView": 2}], "accessors": []},
        )
        self.assertTrue({"images", "accessors"}.issubset(lk.integrity(a, b)))

    def test_changed_capture(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "source.vrm").write_bytes(b"changed")
            (d / "capture.json").write_text(
                '{"schema":1,"files":{"source.vrm":"bad"}}', encoding="utf8"
            )
            with self.assertRaisesRegex(ValueError, "Capture changed"):
                lk.View(d)
