"""Synthetic checks for the portable face alignment helper."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

path = Path(__file__).resolve().parents[2] / "skills/vroid-character/scripts/orch/face_overlay.py"
spec = importlib.util.spec_from_file_location("face_overlay", path)
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)


class FaceOverlayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        Image.new("RGB", (160, 160)).save(self.root / "test.png")
        self.anchors = np.array([[40, 40], [90, 40], [63, 67], [65, 90]], dtype=float)

    def item(self, dx=0):
        return dict(image="test.png", anchors=dict(zip(
            overlay.LANDMARKS, (self.anchors + [dx, 0]).tolist())),
            arcs={"cheek": [[[20+dx, 50], [20+dx, 80]], [[25+dx, 90], [30+dx, 110]]]})

    def view(self):
        return dict(authority="primary", camera={"yaw": 0}, notes="Visible cheek only.",
                    reference=self.item(), baseline=self.item(3), candidate=self.item(9),
                    samples={"cheek": {"edge": "left", "rows": [60, 85, 95]}})

    def test_similarity(self):
        target = self.anchors @ [[1.3, .17], [-.17, 1.3]] + [7, 9]
        matrix = overlay.align(self.anchors, target)
        np.testing.assert_allclose(overlay.transform(self.anchors, matrix), target)
        self.assertGreater(np.linalg.det(matrix[:2]), 0)

    def test_locked_fit_and_gap(self):
        report, _, _ = overlay.analyze(self.view(), self.root)
        first, gap, last = report["measurements"]["cheek"]
        self.assertAlmostEqual(first["normalPx"]["baseline"], 0)
        self.assertAlmostEqual(first["normalPx"]["candidate"], -6)
        self.assertAlmostEqual(first["eyeSpanPercent"]["candidate"], -12)
        self.assertIsNone(gap["normalPx"]["candidate"])
        self.assertAlmostEqual(last["normalPx"]["candidate"], -6 / np.hypot(1, .25))
        self.assertAlmostEqual(report["inputs"]["candidate"]["rmsPx"], 6)

    def test_hidden_or_invalid_inputs(self):
        for change in ({"arcs": {"cheek": []}}, {"arcs": {"cheek": [[[2, 5], [4, 3]]]}},
                       {"sha256": "stale"}, {"anchors": dict.fromkeys(overlay.LANDMARKS, [4, 4])}):
            v = self.view()
            v["candidate"].update(change)
            with self.assertRaises(ValueError):
                overlay.analyze(v, self.root)
        with self.assertRaises(ValueError):
            overlay.align(self.anchors, self.anchors[[1, 0, 2, 3]])

    def test_candidate_requires_matching_baseline(self):
        manifest = self.root / "input.json"
        v = self.view()
        candidate = v.pop("candidate")
        manifest.write_text(json.dumps({"views": {"front": v}}), encoding="utf8")
        before = self.root / "before"
        overlay.run(manifest, before)
        v["candidate"] = candidate
        manifest.write_text(json.dumps({"views": {"front": v}}), encoding="utf8")
        with self.assertRaises(ValueError):
            overlay.run(manifest, self.root / "missing")
        overlay.run(manifest, self.root / "ok", before)
        v["baseline"]["anchors"]["nose"][0] += 1
        manifest.write_text(json.dumps({"views": {"front": v}}), encoding="utf8")
        with self.assertRaises(ValueError):
            overlay.run(manifest, self.root / "drift", before)

    def test_archive_replays_and_protects_existing_evidence(self):
        manifest = self.root / "input.json"
        v = self.view()
        del v["candidate"]
        manifest.write_text(json.dumps({"views": {"front": v}}), encoding="utf8")
        output = self.root / "before"
        overlay.run(manifest, output)
        with self.assertRaises(FileExistsError):
            overlay.run(manifest, output)
        overlay.run(output / "annotations.json", self.root / "repeat")
        self.assertEqual((output / "measurements.json").read_bytes(),
                         (self.root / "repeat/measurements.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
