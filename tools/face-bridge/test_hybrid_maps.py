import json
import re
import unittest

import numpy as np

from hybrid_maps import ROOT, environment, tiles


class HybridTests(unittest.TestCase):
    def test_tiles(self):
        data = (ROOT/'VertexHybridMaps.bytes').read_bytes()
        expected = b''.join(tiles())
        self.assertEqual(len(expected), 6*128*128*4)
        self.assertTrue(data.startswith(expected))
        maps = np.frombuffer(expected, 'u1').reshape(6, -1, 4)
        self.assertTrue(np.all(maps[:, :, :3].std(axis=1) > 0))
        self.assertTrue(np.all(maps[0, :, 3] > 230))
        self.assertFalse(maps[1:, :, 3].any())

    def test_prefilter(self):
        levels = list(environment())
        self.assertEqual(len(levels), 9)
        for level, pixels in enumerate(levels):
            self.assertEqual(len(pixels), (256 >> level)*max(1, 128 >> level)*4)
        self.assertTrue((ROOT/'VertexHybridMaps.bytes').read_bytes().endswith(b''.join(levels)))

    def test_rules(self):
        profiles = json.loads((ROOT/'VertexHybridProfiles.json').read_bytes())['profiles']
        self.assertEqual([p['name'] for p in profiles], ['Steel', 'Polymer', 'Rubber', 'Leather', 'Twill', 'Silk'])

        def match(name):
            return [p['name'] for p in profiles if re.search(p['prefix'], name)]

        for name in ['_Face_00_SKIN', 'EyeIris', 'FaceEyeline', 'FaceBridge_07_Ear_Shells']:
            self.assertEqual(match(name), [])
        for i in range(1, 54):
            self.assertLessEqual(len(match(f'FaceBridge_{i:02}_part')), 1)
        self.assertEqual(match('FaceBridge_51_Wrench_Frame'), ['Steel'])
        self.assertEqual(match('FaceBridge_50_Wrench_Grip'), ['Polymer'])
        self.assertEqual(match('N00_000_00_Body_00_SKIN'), ['Leather'])
