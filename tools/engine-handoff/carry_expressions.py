"""Copy appended, single-target face expressions onto a matching fresh app export."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np

from merge_face import Glb, MATCH_TOLERANCE, MergeError


def require(ok, message):
    if not ok:
        raise MergeError(f'EXPRESSION_MISMATCH: {message}')


class Face:
    def __init__(self, path):
        self.glb = Glb(path)
        g = self.glb.json
        formats = {'VRMC_vrm', 'VRM'}.intersection(g['extensions'])
        require(len(formats) == 1, 'expected one VRM version')
        self.modern = 'VRMC_vrm' in formats
        nodes = [i for i, n in enumerate(g['nodes']) if n.get('name') == 'Face' and 'mesh' in n]
        require(len(nodes) == 1, 'expected one Face mesh node')
        self.node = nodes[0]
        self.mesh = g['nodes'][self.node]['mesh']
        require(sum(n.get('mesh') == self.mesh for n in g['nodes']) == 1, 'shared face mesh')
        self.data = g['meshes'][self.mesh]
        self.names = self.data.get('extras', {}).get('targetNames', [])
        require(self.names and all(isinstance(n, str) and n.strip() for n in self.names)
                and len({n.casefold() for n in self.names}) == len(self.names), 'invalid face target names')
        for i, mesh in enumerate(g['meshes']):
            if i != self.mesh and any(p.get('targets') for p in mesh['primitives']):
                require(mesh.get('name') != 'FaceBridgeDetails'
                        and not set(self.names).intersection(mesh.get('extras', {}).get('targetNames', [])),
                        'a secondary mesh follows face morphs')
        self.primitives = self.data['primitives']
        first = self.primitives[0]
        self.position = first['attributes']['POSITION']
        self.targets = first['targets']
        require(len(self.names) == len(self.targets), 'incomplete target table')
        for p in self.primitives:
            require(p['attributes']['POSITION'] == self.position and p['targets'] == self.targets
                    and p.get('extras', {}).get('targetNames', self.names) == self.names,
                    'face primitives disagree on vertex or morph layout')
        for obj in (self.data, g['nodes'][self.node]):
            require(len(obj.get('weights', [])) in (0, len(self.names)), 'invalid weight count')
        if self.modern:
            self.expressions = g['extensions']['VRMC_vrm']['expressions']
        else:
            self.groups = g['extensions']['VRM']['blendShapeMaster']['blendShapeGroups']

    def vector(self, index):
        a = self.glb.json['accessors'][index]
        require(a['componentType'] == 5126 and a['type'] == 'VEC3', 'expected float3 face data')
        values = self.glb.view(index)
        require(len(values) == self.glb.json['accessors'][self.position]['count'] and np.isfinite(values).all(),
                'invalid vertex count or non-finite face data')
        return values

    def binding(self, index):
        if self.modern:
            return {'node': self.node, 'index': index, 'weight': 1.0}
        return {'mesh': self.mesh, 'index': index, 'weight': 100.0}


def match(target, donor):
    require(target.modern == donor.modern, 'use the same VRM version for both files')
    base = len(target.names)
    require(donor.names[:base] == target.names and len(donor.names) > base,
            'expected the same base targets followed by extra face targets')
    require(len(target.primitives) == len(donor.primitives), 'face primitive count changed')
    for a, b in zip(target.primitives, donor.primitives):
        require(a.get('mode', 4) == b.get('mode', 4)
                and np.array_equal(target.glb.view(a['indices']), donor.glb.view(b['indices'])),
                'face topology changed')
    x, y = target.vector(target.position), donor.vector(donor.position)
    require(x.shape == y.shape, 'face vertex count changed')
    error = float(np.linalg.norm(x - y, axis=1).max())
    require(error <= MATCH_TOLERANCE, f'rest face changed by {error * 1000:.4f} mm')
    for obj in (donor.data, donor.glb.json['nodes'][donor.node]):
        require(not any(obj.get('weights', [])[base:]), 'extra targets must be neutral at rest')
    return error


def bind(target, donor, names):
    if target.modern:
        custom = target.expressions.setdefault('custom', {})
        used = list(target.expressions['preset']) + list(custom)
        source = donor.expressions.get('custom', {})
        field, allowed = 'morphTargetBinds', {'isBinary', 'overrideBlink', 'overrideMouth', 'overrideLookAt'}
    else:
        used = [g['name'] for g in target.groups]
        source = {g['name']: g for g in donor.groups}
        require(len(source) == len(donor.groups), 'duplicate group names')
        field, allowed = 'binds', {'isBinary', 'name', 'presetName'}
    require(not {s.casefold() for s in used}.intersection(n.casefold() for n in names),
            'expression name already in use')
    for index, name in enumerate(names, len(target.names)):
        item = source.get(name)
        require(item and item.get(field) == [donor.binding(index)], f'{name} needs one matching full-weight bind')
        require(isinstance(item.get('isBinary', False), bool), f'{name} has invalid isBinary')
        require(all(k in allowed or k == field or (k in ('materialValues', 'materialColorBinds',
                    'textureTransformBinds') and v == []) for k, v in item.items()),
                f'{name} has unsupported expression data')
        clone = copy.deepcopy(item)
        clone[field] = [target.binding(index)]
        if target.modern:
            for k in ('overrideBlink', 'overrideMouth', 'overrideLookAt'):
                require(clone.get(k, 'none') in ('none', 'block', 'blend'), f'{name} has invalid {k}')
            custom[name] = clone
        else:
            require(clone.get('presetName') == 'unknown', f'{name} is a preset')
            target.groups.append(clone)
    if not target.modern:
        return []
    changes = []
    for name in ('happy', 'angry', 'sad', 'relaxed', 'surprised'):
        a = target.expressions['preset'].get(name)
        b = donor.expressions['preset'].get(name)
        if not (a and b):
            continue
        for key in ('overrideBlink', 'overrideMouth'):
            if key not in b or a.get(key, 'none') == b[key]:
                continue
            binding = b.get('morphTargetBinds', [])
            i = binding[0]['index'] if binding else -1
            require(0 <= i < len(target.names) and binding == [donor.binding(i)]
                    and a.get('morphTargetBinds') == [target.binding(i)] and b[key] in ('none', 'block', 'blend'),
                    f'incompatible preset override on {name}')
            a[key] = b[key]
            changes.append(f'{name}.{key}')
    return changes


def carry(source, expressions_from, output):
    """Create a new file. Preserve the current model's base morphs, rig, materials and geometry."""
    target, donor = Face(source), Face(expressions_from)
    error = match(target, donor)
    names = donor.names[len(target.names):]
    overrides = bind(target, donor, names)
    new = []
    for entry in donor.targets[len(target.names):]:
        require(set(entry) in ({'POSITION'}, {'POSITION', 'NORMAL'}), 'unsupported morph attributes')
        new.append({key: target.glb.accessor(donor.vector(index), 'VEC3', 5126, bounds=key == 'POSITION',
                                             target=34962) for key, index in entry.items()})
    for p in target.primitives:
        p['targets'].extend(new)
        if 'targetNames' in p.get('extras', {}):
            p['extras']['targetNames'].extend(names)
    target.names.extend(names)
    for obj in (target.data, target.glb.json['nodes'][target.node]):
        if obj.get('weights'):
            obj['weights'].extend([0.0] * len(names))
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / 'model.vrm'
        target.glb.save(file)
        with file.open('rb') as src, Path(output).open('xb') as out:
            shutil.copyfileobj(src, out)
    return {'added': names, 'preset_overrides': overrides, 'max_rest_error_mm': error * 1000}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, help='new VRM export')
    parser.add_argument('--expressions-from', required=True, help='extended VRM of the same face and version')
    parser.add_argument('--output', required=True, help='new VRM filename')
    args = parser.parse_args()
    try:
        print(json.dumps(carry(args.source, args.expressions_from, args.output), ensure_ascii=False))
    except Exception as error:
        parser.exit(1, f'{error}\n')
