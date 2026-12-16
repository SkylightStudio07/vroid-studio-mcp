"""Offline face transfer checks with synthetic app-style VRMs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from carry_expressions import carry
from merge_face import Glb, MergeError


def model(extended=False, legacy=False):
    glb = Glb.__new__(Glb)
    glb.bin = bytearray()
    g = glb.json = {'asset': {'version': '2.0'}, 'accessors': [], 'bufferViews': [], 'buffers': [{}],
                    'nodes': [], 'meshes': [], 'skins': [{}], 'extensions': {}}
    # A clothing change may renumber the mesh and node independently.
    if extended:
        g['nodes'].extend([{'name': 'Root'}, {'name': 'Child'}])
        g['meshes'].append({'name': 'Other', 'primitives': []})
    node, mesh = len(g['nodes']), len(g['meshes'])
    names = ['Fcl_ALL_Joy'] + (['Grin', 'Talk'] if extended else [])
    xyz = np.eye(3, dtype=np.float32) * 0.1
    attrs = {'POSITION': glb.accessor(xyz, 'VEC3', 5126)}
    targets = [{'POSITION': glb.accessor(xyz * i, 'VEC3', 5126),
                'NORMAL': glb.accessor(-xyz * i, 'VEC3', 5126)}
               for i in ([1, 2, 3] if extended else [4])]
    primitives = [{'attributes': attrs, 'indices': glb.accessor(ids, 'SCALAR', 5123),
                   'extras': {'targetNames': names}, 'targets': targets} for ids in [[0, 1, 2], [0, 2, 1]]]
    g['nodes'].append({'name': 'Face', 'mesh': mesh, 'weights': [0] * len(names)})
    g['meshes'].append({'primitives': primitives, 'weights': [0] * len(names), 'extras': {'targetNames': names}})
    if legacy:
        groups = [{'name': name if i else 'Joy', 'presetName': 'unknown' if i else 'joy',
                   'binds': [{'mesh': mesh, 'index': i, 'weight': 100}], 'materialValues': []}
                  for i, name in enumerate(names)]
        g['extensions']['VRM'] = {'blendShapeMaster': {'blendShapeGroups': groups}}
    else:
        data = [{'morphTargetBinds': [{'node': node, 'index': i, 'weight': 1}],
                 'overrideMouth': 'blend' if extended and i != 2 else 'none'} for i in range(len(names))]
        g['extensions']['VRMC_vrm'] = {'expressions': {'preset': {'happy': data[0]},
                                                      'custom': dict(zip(names[1:], data[1:]))}}
    return glb


class CarryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src, self.donor, self.out = [self.root / name for name in ('base.vrm', 'extra.vrm', 'fresh.vrm')]
        model().save(self.src)
        model(True).save(self.donor)

    def test_both_versions_rebind_and_keep_edited_base(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                model(legacy=legacy).save(self.src)
                model(True, legacy).save(self.donor)
                before = self.src.read_bytes(), self.donor.read_bytes()
                out = self.root / f'result-{legacy}.vrm'
                report = carry(self.src, self.donor, out)
                self.assertEqual(report['added'], ['Grin', 'Talk'])
                self.assertEqual(before, (self.src.read_bytes(), self.donor.read_bytes()))
                old, donor, new = map(Glb, (self.src, self.donor, out))
                g = new.json
                self.assertEqual(old.bin, new.bin[:len(old.bin)])
                mesh = g['meshes'][0]
                self.assertEqual(mesh['weights'], [0, 0, 0])
                self.assertEqual(g['nodes'][0]['weights'], [0, 0, 0])
                self.assertEqual(mesh['extras']['targetNames'], ['Fcl_ALL_Joy', 'Grin', 'Talk'])
                for p in mesh['primitives']:
                    self.assertEqual(p['extras'], mesh['extras'])
                    self.assertEqual(len(p['targets']), 3)
                    for i in (1, 2):
                        want = donor.json['meshes'][1]['primitives'][0]['targets'][i]
                        for key in ('POSITION', 'NORMAL'):
                            np.testing.assert_array_equal(new.view(p['targets'][i][key]), donor.view(want[key]))
                if legacy:
                    groups = g['extensions']['VRM']['blendShapeMaster']['blendShapeGroups']
                    self.assertEqual(groups[2]['binds'], [{'mesh': 0, 'weight': 100, 'index': 2}])
                else:
                    ex = g['extensions']['VRMC_vrm']['expressions']
                    self.assertEqual(ex['custom']['Grin']['morphTargetBinds'], [{'node': 0, 'weight': 1, 'index': 1}])
                    self.assertEqual(ex['custom']['Talk']['overrideMouth'], 'none')
                    self.assertEqual(ex['preset']['happy']['overrideMouth'], 'blend')

    def test_incompatible_or_ambiguous_input(self):
        for case in ('version', 'vertices', 'triangle', 'names', 'bind', 'shared', 'nan', 'weights',
                     'material', 'collision', 'duplicates', 'renamed', 'other'):
            with self.subTest(case=case):
                d = model(True, case == 'version')
                g = d.json
                mesh = g['meshes'][1]
                p = mesh['primitives'][0]
                ex = g['extensions'].get('VRMC_vrm', {}).get('expressions', {})
                if case == 'vertices':
                    d.view(p['attributes']['POSITION'])[0, 0] += 0.001
                if case == 'triangle':
                    d.view(p['indices'])[0, 0] = 1
                if case == 'names':
                    mesh['extras']['targetNames'][0] = 'Base'
                if case == 'bind':
                    ex['custom']['Grin']['morphTargetBinds'][0]['index'] = 0
                if case == 'shared':
                    g['nodes'].append({'mesh': 1})
                if case == 'nan':
                    d.view(p['targets'][2]['NORMAL'])[0, 0] = np.nan
                if case == 'weights':
                    mesh['weights'][-1] = 0.25
                if case == 'material':
                    ex['custom']['Talk']['materialColorBinds'] = [{'material': 1}]
                if case == 'collision':
                    mesh['extras']['targetNames'][1] = 'HAPPY'
                if case == 'duplicates':
                    mesh['extras']['targetNames'][2] = 'grin'
                if case == 'renamed':
                    g['nodes'][-1]['name'] = 'Head'
                if case == 'other':
                    g['meshes'][0] = {'name': 'FaceBridgeDetails', 'primitives': [p]}
                d.save(self.donor)
                with self.assertRaises(MergeError):
                    carry(self.src, self.donor, self.out)
                self.assertFalse(self.out.exists())

    def test_existing_file_is_preserved(self):
        self.out.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            carry(self.src, self.donor, self.out)
        self.assertEqual(self.out.read_bytes(), b'keep')

    def test_invalid_container_cannot_be_rewritten_as_valid(self):
        original = self.donor.read_bytes()
        for invalid in (b'glTF', original[:-4], original[:16] + b'NONE' + original[20:]):
            self.donor.write_bytes(invalid)
            with self.assertRaises(MergeError):
                carry(self.src, self.donor, self.out)
            self.assertFalse(self.out.exists())

    def test_optional_weights_and_primitive_extras(self):
        src = model()
        del src.json['nodes'][0]['weights']
        del src.json['meshes'][0]['weights']
        del src.json['meshes'][0]['primitives'][0]['extras']
        src.save(self.src)
        carry(self.src, self.donor, self.out)
        g = Glb(self.out).json
        self.assertNotIn('weights', g['nodes'][0])
        self.assertNotIn('weights', g['meshes'][0])
        self.assertEqual(len(g['meshes'][0]['primitives'][0]['targets']), 3)

    def test_handoff_is_transactional(self):
        (self.root / 'Packages').mkdir()
        (self.root / 'Packages/manifest.json').write_text('{}')
        (self.root / 'Assets').mkdir()
        config = self.root / 'config.json'
        config.write_text(json.dumps({'profiles': {'unity': {'project': str(self.root), 'engine': 'unity'}}}))
        cmd = [sys.executable, str(Path(__file__).with_name('handoff.py')), '--config', str(config),
               '--source', str(self.src), '--expressions-from', str(self.donor), '--name', 'Character']
        result = json.loads(subprocess.check_output(cmd))
        self.assertEqual(result['expressions']['added'], ['Grin', 'Talk'])
        asset = Path(result['asset'])
        before = asset.read_bytes()
        meta = asset.with_suffix('.vrm.meta')
        meta.write_bytes(b'guid-test')
        model(True, True).save(self.donor)
        bad = subprocess.run(cmd, stdout=subprocess.PIPE)
        self.assertNotEqual(bad.returncode, 0)
        self.assertFalse(json.loads(bad.stdout)['ok'])
        self.assertEqual(asset.read_bytes(), before)
        self.assertEqual(meta.read_bytes(), b'guid-test')


if __name__ == '__main__':
    unittest.main()
