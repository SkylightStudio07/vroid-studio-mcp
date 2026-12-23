import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from headset_lift import GAINS, build, deform, field, response


class HeadsetLiftTests(unittest.TestCase):
    def test_asymmetry(self):
        corners = np.array([[-1.0, 0, 0], [4.0, 5, 0]])
        a, b = response(corners, "Signature")
        self.assertTrue(0 < a < b)
        np.testing.assert_array_equal(response(corners, "Smirk"), [0, 1])
        self.assertGreater(response(corners, "Laugh")[0], a)

    def test_pinned(self):
        pts = np.array(
            [
                [0, 1475, 78],
                [72, 1487, 42],
                [46, 1501, 52],
                [35, 1446, 55],
                [42, 1486, 21],
            ]
        )
        for gains in GAINS.values():
            np.testing.assert_array_equal(field(pts, [1, 1], *gains), 0)

    def test_talk_and_smirk(self):
        pts = np.array([[46.0, 1475, 55], [46, 1487, 54], [-46, 1487, 54]])
        talk = field(pts, [1, 1], *GAINS["TalkWarm"])
        self.assertGreater(talk[0, 1], 0)
        np.testing.assert_array_equal(talk[1:], 0)
        smirk = field(pts, [0, 1], *GAINS["Smirk"])
        self.assertGreater(smirk[1, 1], 0.5)
        np.testing.assert_array_equal(smirk[2], 0)

    def test_normal_lengths(self):
        p = np.array([[46.0, 1475, 54], [30, 1486, 54], [-54, 1478, 48]])
        normal = np.tile([0.0, 0.0, 1.0], (3, 1))
        for gain in GAINS.values():
            _, dn = deform(p, normal, [0.7, 1.0], *gain)
            np.testing.assert_allclose(np.linalg.norm(normal + dn, axis=1), 1)

    def test_reject_other_models(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "unrelated.vrm"
            src.write_bytes(b"unrelated")
            with self.assertRaises(ValueError):
                build(src, root / "new", "blender")
            with self.assertRaises(FileExistsError):
                build(src, root, "blender")
            self.assertFalse((root / "new").exists())
