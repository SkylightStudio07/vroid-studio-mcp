import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from midface import build, validate


class MidfaceTest(unittest.TestCase):
    def setUp(self):
        self.old = np.full((1024, 1024, 4), 240, dtype=np.uint8)
        self.old[680, 512, 1] = 127
        self.new = self.old.copy()
        self.new[680, 512, 1] = 157
        self.new[660, [361, 663], 1] = 230

    def test_regions(self):
        self.assertEqual(
            validate(self.old, self.new),
            {"nosePixels": 1, "cheekPixels": 2, "minGreen": [127, 157]},
        )

    def test_preserve_alpha_and_unrelated_skin(self):
        for pixel in [(680, 512, 3), (800, 512, 1), (600, 361, 0)]:
            changed = self.new.copy()
            changed[pixel] = 0
            with self.assertRaises(ValueError):
                validate(self.old, changed)

    def test_reject_darker_or_erased_nose(self):
        for value in (116, 127, 240):
            self.new[680, 512, 1] = value
            with self.assertRaises(ValueError):
                validate(self.old, self.new)

    def test_only_verified_input_and_fresh_output(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "before.vrm"
            src.write_bytes(b"unrelated")
            with self.assertRaises(ValueError):
                build(src, Path(tmp) / "new")
            with self.assertRaises(FileExistsError):
                build(src, Path(tmp))
            self.assertEqual(src.read_bytes(), b"unrelated")
