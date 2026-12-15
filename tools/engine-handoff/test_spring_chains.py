"""Offline spring tests. Run with python tools/engine-handoff/test_spring_chains.py."""
import unittest

import numpy as np

from merge_face import Glb, HEAD
from spring_chains import append_chains, blend_body, skin_coordinates


class SpringChainTests(unittest.TestCase):
    def setUp(self):
        self.bone = 'J_Bip_C_UpperChest'
        self.chain = dict(name='Plait', bones=['A', 'B', 'B_end'],
                          points=[[0, 1.5, 0], [0, 1.4, 0.02], [0, 1.3, 0.04]],
                          parts={'Hair': [0, 0.25, 1]}, stiffness=1.3, gravity=0.2, drag=0.4,
                          radius=0.02, reuse=[self.bone],
                          spheres=[dict(bone=self.bone, offset=[0.01, 0.02, 0.03], radius=0.06)])

    def build(self, legacy=False, jacket=False, **replace):
        glb = Glb.__new__(Glb)
        nodes = [{'name': self.bone, 'children': [1], 'translation': [0, 1, 0]},
                 {'name': HEAD, 'translation': [0, 0.5, 0]}]
        sphere = {'radius': 0.1}
        if legacy:
            table = {'colliderGroups': [{'node': 0, 'colliders': [sphere]}]}
            ext = {'VRM': {'secondaryAnimation': table}}
        else:
            table = {'colliders': [{'node': 0, 'shape': {'sphere': sphere}}],
                     'colliderGroups': [{'colliders': [0]}]}
            ext = {'VRMC_springBone': table}
        glb.json = {'nodes': nodes, 'extensions': ext}
        names = {self.bone: 0, HEAD: 1}
        parents = {1: 0}
        anchor = self.bone if jacket else HEAD
        bones = [anchor]
        part = dict(name='Hair', position=np.zeros((3, 3)), bone=anchor)
        mirror = np.diag([1, 1, -1, 1] if legacy else [-1, 1, 1, 1])
        if jacket:
            replace.update(parent=anchor, blend_parent=True, parts={'Hair': [0, 0.25, 2]})
            mirror[0, 3] = 0.1
        append_chains(glb, [dict(self.chain, **replace)], HEAD, {anchor: mirror}, names, parents, bones, [part])
        self.assertEqual(bones, [anchor, 'A', 'B'])
        self.assertEqual(parents, {1: 0, 2: names[anchor], 3: 2, 4: 3})
        self.assertEqual(nodes[names[anchor]]['children'][-1], 2)
        np.testing.assert_allclose(glb.node_world(4, parents)[:3, 3], [mirror[0, 3], 1.3, -0.04 if legacy else 0.04])
        idx, weight = part['skin']
        np.testing.assert_array_equal(idx[1], [0, 1, 0, 0] if jacket else [1, 2, 0, 0])
        self.assertEqual(idx[-1, 0], 2)
        np.testing.assert_array_equal(weight[1], [0.75, 0.25, 0, 0])
        np.testing.assert_array_equal(weight.sum(1), np.ones(3))
        return table

    def test_chest_anchor(self):
        for legacy in (True, False):
            self.build(legacy, jacket=True)

    def test_hips_anchor(self):
        self.bone = 'J_Bip_C_Hips'
        self.chain['reuse'] = [self.bone]
        self.chain['spheres'][0]['bone'] = self.bone
        for legacy in (True, False):
            self.build(legacy, jacket=True)

    def test_vrm0(self):
        table = self.build(True)
        group = table['boneGroups'][0]
        self.assertEqual(group['bones'], [2])
        self.assertEqual(group['stiffiness'], 1.3)
        self.assertEqual(group['colliderGroups'], [0, 1])
        self.assertEqual(table['colliderGroups'][1]['colliders'][0]['offset'], dict(x=0.01, y=0.02, z=0.03))

    def test_vrm1(self):
        table = self.build()
        spring = table['springs'][0]
        self.assertEqual([x['node'] for x in spring['joints']], [2, 3, 4])
        self.assertEqual(spring['joints'][-1], {'node': 4})
        self.assertEqual(spring['colliderGroups'], [0, 1])
        self.assertEqual(table['colliders'][1]['shape']['sphere']['offset'], [-0.01, 0.02, 0.03])

    def test_invalid_weights(self):
        for x in ([0, 1], [0, -1, 1], [0, 1, 1.1], [0, np.nan, 0]):
            with self.subTest(x=x), self.assertRaises(ValueError):
                skin_coordinates(x, 3, [1, 2])

    def test_body_blend(self):
        bones = ['root', 'spring']
        skin = skin_coordinates([0, .25, 1], 3, [0, 1])
        blend_body(skin, {'neck': [.3, .2, 0], 'shoulder': [0, .4, .6]}, bones, lambda name: None)
        np.testing.assert_array_equal(skin[0], [[0, 2, 0, 0], [0, 1, 2, 3], [1, 3, 0, 0]])
        np.testing.assert_allclose(skin[1], [[.7, .3, 0, 0], [.3, .1, .2, .4], [.4, .6, 0, 0]])
        for weights in ({'a': [.5, .3]}, {'a': [np.nan]}, {'a': [.5], 'b': [.5]},
                        {'a': [.2], 'b': [.1], 'c': [.1]}):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                blend_body(skin_coordinates([.5], 1, [0, 1]), weights, bones, lambda name: None)

    def test_invalid_rig(self):
        for changes in (dict(bones=['A', 'A', 'B']), dict(points=[[0, 0, 0]] * 3),
                        dict(reuse=[HEAD]), dict(radius=-1), dict(drag=1.1), dict(parts={}),
                        dict(parent=self.bone), dict(blend_parent=True), dict(parent=HEAD, blend_parent='true')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(**changes)


if __name__ == '__main__':
    unittest.main()
