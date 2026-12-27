"""Recover the archived Headset wrench and fit a movable copy to Headset 39."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_deck import Glb, digest

SOURCES = {'2f876699bdb808537c6425c4a1076402649fdcd74c73599c27bda95641231ffb',
           '20f05c56dff9455a8b901b273e08f6ca61e15c41a72e6817d284b0b170212571'}
DONOR = '2c7c6b0444a8deacd15984755abcb42fff342860c5129053c1f2f01def7c99f7'
TARGETS = ['WrenchTravel', 'WrenchHalfTurn', 'WrenchSin', 'WrenchSinReverse']
TRAVEL = .007
PITCH = .024/8.6


def extract(folder, output):
    donor = folder/'45-spanner/rig/Vertex-Headset-Wrench-vrm1.vrm'
    if digest(donor) != DONOR:
        raise ValueError('Expected archived 45-spanner build')
    src = Glb(donor)
    doc = src.json
    fit = json.loads((folder/'hand/fitting.json').read_text(encoding='utf8'))
    data = dict(center=np.array(fit['center'])/1000, rotation=np.array(fit['rotation']))
    for i, p in enumerate(doc['meshes'][2]['primitives'][-4:]):
        indices = src.view(p['indices']).reshape(-1, 3)
        ids, remap = np.unique(indices.ravel(), return_inverse=True)
        data['faces'+str(i)] = remap.reshape(-1, 3)
        for key in ('POSITION', 'NORMAL', 'TEXCOORD_0'):
            data[key+str(i)] = src.view(p['attributes'][key])[ids]
        mat = doc['materials'][p['material']]
        image = doc['textures'][mat['pbrMetallicRoughness']['baseColorTexture']['index']]['source']
        view = doc['bufferViews'][doc['images'][image]['bufferView']]
        start = view['byteOffset']
        data['png'+str(i)] = np.frombuffer(src.bin, dtype=np.uint8, count=view['byteLength'], offset=start)
        data['material'+str(i)] = json.dumps(mat)
    # The archived handle cut through curled fingers on the 39 body.
    axes = data['rotation']
    origin = data['center']
    for i in range(4):
        key = 'POSITION'+str(i)
        local = (data[key]-origin) @ axes
        if i == 0:
            scale = np.array([.92, 1., .85])
            local *= scale
            normals = data['NORMAL0'] @ axes / scale
            data['NORMAL0'] = (normals / np.linalg.norm(normals, axis=1, keepdims=True)) @ axes.T
        data[key] = origin + (local-[.001, 0., 0.]) @ axes.T
    data['center'] = origin-.001*axes[:, 0]
    with output.open('xb') as f:
        np.savez_compressed(f, **data)


def mechanism(data):
    axes = data['rotation']
    if axes.shape != (3, 3) or data['center'].shape != (3,) or not np.isfinite(data['center']).all():
        raise ValueError('Invalid grip frame')
    angle = np.radians(11)
    c, s = np.cos(angle), np.sin(angle)
    basis = axes @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    pivot = data['center'] + .062*axes[:, 1] + basis @ [.0027, .030, 0]
    if not np.allclose(basis.T @ basis, np.eye(3), atol=1e-6) or np.linalg.det(basis) < .999:
        raise ValueError('Invalid grip frame')
    return basis[:, 0], pivot


def rotation_streams(v, axis):
    # A rotation is a linear blend of the radial and tangential displacements.
    radial = v - np.outer(v @ axis, axis)
    tangent = np.cross(axis, radial)
    return -2*radial, tangent, -tangent


def weights(travel):
    if not 0 <= travel <= TRAVEL:
        raise ValueError('Jaw travel outside range')
    angle = -2*np.pi*travel/PITCH
    return np.array([travel/TRAVEL, (1-np.cos(angle))/2, max(0, np.sin(angle)), max(0, -np.sin(angle))])


def append(model, data):
    doc = model.json
    axis, pivot = mechanism(data)
    hand = doc['extensions']['VRMC_vrm']['humanoid']['humanBones']['leftHand']['node']
    parents = {c: i for i, n in enumerate(doc['nodes']) for c in n.get('children', [])}
    bind = np.linalg.inv(model.node_world(hand, parents))
    if not .052 < np.linalg.norm(bind[:3, :3] @ data['center'] + bind[:3, 3]) < .08:
        raise ValueError('Mismatched wrist')
    prims = []
    counts = [len(data['POSITION'+str(i)]) for i in range(4)]
    for i in range(4):
        mat = json.loads(str(data['material'+str(i)]))
        tex = model.texture(data['png'+str(i)].tobytes())
        mat['pbrMetallicRoughness']['baseColorTexture']['index'] = tex
        mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']['index'] = tex
        doc['materials'].append(mat)
        faces = data['faces'+str(i)]
        if faces.min() != 0 or faces.max() != counts[i]-1:
            raise ValueError('Invalid wrench indices')
        index = model.accessor((faces+sum(counts[:i])).ravel(), 'SCALAR', 5125, target=34963)
        prims.append(dict(indices=index, material=len(doc['materials'])-1))
    n = sum(counts)
    attrs, targets = {}, [{} for _ in TARGETS]
    for key in ('POSITION', 'NORMAL', 'TEXCOORD_0'):
        values = np.vstack([data[key+str(i)] for i in range(4)])
        pos = key == 'POSITION'
        if not np.isfinite(values).all():
            raise ValueError('Non-finite vertex stream')
        attrs[key] = model.accessor(values, 'VEC'+str(values.shape[1]), 5126, bounds=pos, target=34962)
        if key == 'TEXCOORD_0':
            continue
        deltas = np.zeros((4, n, 3))
        if pos:
            deltas[0, sum(counts[:2]):sum(counts[:3])] = TRAVEL*axis
        wheel = values[-counts[3]:].astype(float)
        deltas[1:, -counts[3]:] = rotation_streams(wheel-pivot if pos else wheel, axis)
        for t, delta in zip(targets, deltas):
            t[key] = model.accessor(delta, 'VEC3', 5126, bounds=pos, target=34962)
    attrs['JOINTS_0'] = model.accessor(np.zeros((n, 4)), 'VEC4', 5123, target=34962)
    attrs['WEIGHTS_0'] = model.accessor(np.tile([1, 0, 0, 0], (n, 1)), 'VEC4', 5126, target=34962)
    for p in prims:
        p.update(attributes=attrs, targets=targets)
    ibm = model.accessor(bind.T.reshape(1, 16), 'MAT4', 5126)
    doc['scenes'][0]['nodes'].append(len(doc['nodes']))
    doc['nodes'].append(dict(name='HeadsetWrench', skin=len(doc['skins']), mesh=len(doc['meshes'])))
    doc['skins'].append(dict(joints=[hand], inverseBindMatrices=ibm))
    doc['meshes'].append(dict(name='HeadsetWrench', primitives=prims, weights=[0]*4,
                              extras=dict(targetNames=TARGETS)))
    return dict(hand=hand, vertices=n, triangles=sum(len(data['faces'+str(i)]) for i in range(4)),
                travelMm=7, pitchMm=PITCH*1000)


def grip_sample(model, kit, pose):
    """Skin the left hand in the wrist rest frame for Blender collision review."""
    from merge_face import local_matrix
    doc = model.json
    p = doc['meshes'][1]['primitives'][0]
    attr = p['attributes']
    triangles = model.view(p['indices']).reshape(-1, 3)
    x = model.view(attr['POSITION'])
    sample = triangles[(x[triangles, 0] > .542).all(axis=1)]
    sel, faces = np.unique(sample.ravel(), return_inverse=True)
    skin = doc['skins'][1]
    parents = {c: i for i, n in enumerate(doc['nodes']) for c in n.get('children', [])}
    matrices = {i: model.node_world(i, parents) for i in skin['joints']}
    local = {v['name']: [v[k] for k in 'xyzw'] for v in pose['joints']}
    for i in range(27, 42):
        node = doc['nodes'][i]
        matrices[i] = matrices[parents[i]] @ local_matrix(dict(node, rotation=local[node['name']]))
    inverse = model.view(skin['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
    transforms = np.stack([matrices[i] for i in skin['joints']]) @ inverse
    blend = model.view(attr['WEIGHTS_0'])[sel]
    ids = model.view(attr['JOINTS_0'])[sel]
    mat = np.sum(transforms[ids] * blend[:, :, None, None], axis=1)
    hand = (mat @ np.c_[x[sel], np.ones(len(sel))][:, :, None])[:, :3, 0]
    joints = np.asarray(skin['joints'])[ids[np.arange(len(sel)), blend.argmax(axis=1)]]
    return dict(vertices=(hand-kit['center']) @ kit['rotation']*1000,
                faces=faces.reshape(-1, 3), joints=joints)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('kit', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--hand', type=Path)
    args = parser.parse_args()
    if args.output is None:
        return extract(args.source, args.kit)
    if digest(args.source) not in SOURCES:
        parser.error('Expected verified Headset 39')
    report = args.output.with_suffix('.json')
    if args.output.exists() or report.exists() or report == args.output or args.hand in (args.output, report):
        parser.error('Expected fresh output and report paths')
    model = Glb(args.source)
    with np.load(args.kit, allow_pickle=False) as data:
        if args.hand:
            pose = Path(__file__).resolve().parents[1]/'engine-handoff/unity-runtime/Runtime/Resources/HeadsetGrip.json'
            with args.hand.open('xb') as hand:
                np.savez_compressed(hand, **grip_sample(model, data, json.loads(pose.read_text())))
        result = append(model, data)
    model.save(args.output)
    check = Glb(args.output)
    if model.json != check.json or model.bin != check.bin or not check.bin.startswith(Glb(args.source).bin):
        raise ValueError('Unexpected VRM readback')
    result['hashes'] = dict(before=digest(args.source), kit=digest(args.kit), output=digest(args.output))
    report.write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
