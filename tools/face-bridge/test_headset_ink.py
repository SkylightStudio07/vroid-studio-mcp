import unittest
from types import SimpleNamespace

import numpy as np

from headset_ink import install, validate


class InkTest(unittest.TestCase):
    def setUp(self):
        self.alpha = np.zeros((512, 2048), dtype=np.uint8)
        self.alpha[188:222, 1240:1730] = 255
        self.alpha[247:254, 1420:1650] = 196
        self.alpha = np.maximum(self.alpha, self.alpha[:, ::-1])

    def test_mirrored_roots(self):
        self.assertEqual(validate(self.alpha), np.count_nonzero(self.alpha))
        for side in (self.alpha.copy(), self.alpha[:, ::-1].copy()):
            side[180:220, 1444] = 0
            side[220:225, 1444] = 10
            with self.assertRaisesRegex(ValueError, 'upper root'):
                validate(side)

    def test_layout(self):
        with self.assertRaisesRegex(ValueError, '2048'):
            validate(self.alpha.T)
        self.alpha[250, 1023] = 1
        with self.assertRaisesRegex(ValueError, 'outside'):
            validate(self.alpha)

    def test_lower_rim(self):
        self.alpha[247:, :1024] = 0
        with self.assertRaisesRegex(ValueError, 'lower rim'):
            validate(self.alpha)

    def test_both_channels(self):
        lit, shade = dict(index=74), dict(index=74)
        mat = dict(name='Example_FaceEyeline_00', pbrMetallicRoughness=dict(baseColorTexture=lit),
                   extensions=dict(VRMC_materials_mtoon=dict(shadeMultiplyTexture=shade)))
        m = SimpleNamespace(json=dict(materials=[mat], meshes=[dict(primitives=[dict(material=0)]*6)]),
                            texture=lambda _: 113)
        self.assertEqual(install(m, b''), 113)
        self.assertEqual((lit['index'], shade['index']), (113, 113))
        self.assertTrue(mat['name'].endswith('_HeadsetInk36'))
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            install(m, b'')
