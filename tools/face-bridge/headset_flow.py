"""Refine the Headset 33 ponytail in a copy. Preserve its topology and skin."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from headset_deck import Glb, RIG, RINGS, SIDES, digest

SOURCES = {'c255919cfbf1d1841d8310da6b1099f81e4ec100897da61b3dc709e353b915ec',
           'd9f55ff34db3a3e92210d287f9526f0542b25cdf4946bb73f2056ca257b1efd2'}
GENERATED = (9, 5, 6, 3, 6, 4)


def smooth(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


def lobe(x, center, width):
    return np.exp(-((x - center) / width)**2)


def envelope(x, branch):
    """Headset anchors in metres. Screen right in the front view is positive X."""
    xx, y, z = x.T
    rear = smooth((-z - .133) / .044)
    crown = lobe(y, 1.684, .053) * rear
    drop = smooth((1.626 - y) / .24)
    fan = lobe(y, (1.00, 1.09, 1.217)[branch], (.226, .202, .194)[branch])
    dx = .035 * crown + (-.054, -.056, .068)[branch] * fan
    dx += drop * (-.006, -.012, .014)[branch]
    dx += (.005, .023, -.055)[branch] * lobe(y, 1.37, .128)
    dy = .023 * crown + (.012, .020, .029)[branch] * fan
    dz = -.018 * crown - (.033, .018, .029)[branch] * lobe(y, 1.51, .11) * rear
    dz += .009 * lobe(y, 1.32, .115) - (.019, .033, .043)[branch] * drop
    return np.c_[dx, dy, dz]


def sculpt(x, part):
    branch = part // 2
    result = x.copy()
    t = np.linspace(0, 1, RINGS)
    for n in range(GENERATED[part]):
        sl = slice(n * RINGS * SIDES, (n + 1) * RINGS * SIDES)
        rings = x[sl].reshape(RINGS, SIDES, 3)
        center = rings.mean(axis=1)
        phase = (n * 2.4 + part * 1.7)
        rank = (n + .5) / GENERATED[part] - .5
        delta = envelope(center, branch)
        wave = np.sin(8.5 * t + phase)
        flare = np.sin(np.pi * t)**2
        delta[:, 0] += (.019 * wave + .046 * rank) * flare
        delta[:, 2] += (.012 * np.cos(8.5 * t + phase) - .031 * rank) * flare
        tip = smooth((t - .65) / .32)
        delta[:, 0] += (.019 * np.sin(phase) + .057 * rank) * tip
        delta[:, 1] += (.024 * np.cos(phase) + .012) * tip
        delta[:, 2] += .014 * np.sin(phase) * tip
        scale = (1 + .13 * lobe(t, .12, .08) - .055 * flare) * (1 - .19 * tip)
        if part % 2:
            scale *= 1 + .35 * flare
        shift = gaussian_filter1d(delta, 1.35, axis=0) * smooth(t[:, None] / .076)
        result[sl] = (center[:, None] + shift[:, None] +
                      (rings - center[:, None]) * scale[:, None, None]).reshape(-1, 3)
    first = GENERATED[part] * RINGS * SIDES
    if first < len(x):
        extra = x[first:]
        result[first:] += envelope(extra, branch) * [.78, .83, .82]
        # Seat the old tracing wisps below the new crest.
        result[first:, 1] -= .021 * smooth((extra[:, 1] - 1.623) / .076)
    return result


def soften_wisps(x, uv, component, part):
    for k in range(GENERATED[part], component.max() + 1):
        mask = component == k
        v, ring = np.unique(uv[mask, 1], return_inverse=True)
        centers = np.array([np.bincount(ring, weights=c) / np.bincount(ring) for c in x[mask].T]).T
        # Smooth only the tracing strands near the tie. Keep the authored curl at the tip.
        blend = smooth((centers[:, 1] - 1.515) / .127) * smooth(v / .065)
        shift = (gaussian_filter1d(centers, 1.08, axis=0) - centers) * blend[:, None]
        scale = 1 + (.83 if part == 3 else .37) * np.sin(np.pi * v)**2
        x[mask] = (centers + shift)[ring] + (x[mask] - centers[ring]) * scale[ring, None]


def cavity(x, normal, components):
    """Short-range inter-lock shadow. Exclude the entire connected strand."""
    tree = cKDTree(x)
    distance, ids = tree.query(x, k=48, distance_upper_bound=.053)
    valid = np.isfinite(distance)
    ids[~valid] = 0
    direction = x[ids] - x[:, None]
    facing = np.einsum('ijk,ik->ij', direction, normal) / np.maximum(distance, 1e-6)
    weight = smooth((.053 - distance) / .045) * smooth((facing + .12) / .94)
    weight[~valid | (components[ids] == components[:, None])] = 0
    return np.mean(np.partition(weight, -6, axis=1)[:, -6:], axis=1)


def spring_fit(springs):
    for b, name in enumerate(RIG):
        chain = next(s['joints'] for s in springs if s['name'] == name)
        for i, joint in enumerate(chain[:-1]):
            t = i / (len(chain) - 2)
            joint['stiffness'] = round(2.56 - (1.16, .91, 1.06)[b] * smooth(t / .82), 4)
            joint['dragForce'] = round(.61 - (.15, .105, .18)[b] * t, 4)
            joint['hitRadius'] = round(.025 + .011 * np.sin(np.pi * t)**2, 5)


def prepare(m, folder):
    doc = m.json
    nodes = doc['nodes']
    bones = doc['skins'][next(n['skin'] for n in nodes if n.get('mesh') == 2)]['joints']
    parents = {child: i for i, node in enumerate(nodes) for child in node.get('children', [])}
    springs = doc['extensions']['VRMC_springBone']['springs']
    guides = {s['name']: [m.node_world(j['node'], parents)[:3, 3].tolist() for j in s['joints']]
              for s in springs if s['name'] in RIG}
    groups, data, vertices, normals, components = [], [], [], [], []
    for i, part in enumerate(doc['meshes'][2]['primitives'][14:20]):
        attr = {k: m.view(v).copy() for k, v in part['attributes'].items()}
        x = sculpt(attr['POSITION'].astype(float), i)
        faces = m.view(part['indices']).reshape(-1, 3).copy()
        edge = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
        count, component = connected_components(coo_matrix((np.ones(faces.size), edge)), directed=False)
        soften_wisps(x, attr['TEXCOORD_0'], component, i)
        components.append(component + 100 * i)
        groups.append(dict(name=doc['materials'][part['material']]['name'], locks=count))
        vertices.append(x)
        normals.append(attr['NORMAL'])
        data.append(dict(x=x, faces=faces, uv=attr['TEXCOORD_0'],
                         joints=attr['JOINTS_0'], weights=attr['WEIGHTS_0']))
    ao = cavity(np.vstack(vertices), np.vstack(normals), np.concatenate(components))
    for i, row in enumerate(data):
        shade, ao = ao[:len(row['x'])], ao[len(row['x']):]
        end = GENERATED[i] * RINGS * SIDES
        grid = shade[:end].reshape(-1, RINGS, SIDES)
        grid[:] = gaussian_filter1d(grid, .95, axis=1)
        row['flow'] = np.c_[shade, row['uv'][:, 1]]
        np.savez(folder / f'{i}.npz', **row)
    atlas = doc['bufferViews'][doc['images'][104]['bufferView']]
    start = atlas.get('byteOffset', 0)
    (folder / 'Hair.png').write_bytes(m.bin[start:start + atlas['byteLength']])
    meta = dict(names=[nodes[i]['name'] for i in bones], guides=guides, groups=groups)
    (folder / 'rig.json').write_text(json.dumps(meta), encoding='utf8')
    spring_fit(springs)
    return groups


def apply(m, folder):
    report = []
    for i, part in enumerate(m.json['meshes'][2]['primitives'][14:20]):
        with np.load(folder / f'clean{i}.npz') as data, np.load(folder / f'{i}.npz') as source:
            x, normals, flow = data['x'], data['normal'], source['flow']
        attr = part['attributes']
        old = m.view(attr['POSITION']).copy()
        faces = m.view(part['indices']).reshape(-1, 3).copy()
        a, b, c = faces.T
        if not np.isfinite(x).all() or not np.allclose(np.linalg.norm(normals, axis=1), 1, atol=.001):
            raise ValueError('Invalid positions or normals')
        geometric = np.cross(x[b] - x[a], x[c] - x[a])
        folded = (geometric * (normals[a] + normals[b] + normals[c])).sum(axis=1) <= 0
        if folded.any():
            raise ValueError(f'Folded strand in part {i} at {a[folded][:12]}')
        if not np.all((0 <= flow) & (flow <= 1)):
            raise ValueError('Bad shading coordinates')
        attr['POSITION'] = m.accessor(x, 'VEC3', 5126, bounds=True, target=34962)
        attr['NORMAL'] = m.accessor(normals, 'VEC3', 5126, target=34962)
        attr['TEXCOORD_1'] = m.accessor(flow, 'VEC2', 5126, target=34962)
        report.append(dict(vertices=len(x), triangles=len(faces), cavityMean=round(float(flow[:, 0].mean()), 5),
                           maxShiftMm=round(float(np.linalg.norm(x - old, axis=1).max()) * 1000, 2)))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'output', 'blend', 'report'):
        ap.add_argument(key, type=Path)
    ap.add_argument('--blender', default='blender')
    args = ap.parse_args()
    if digest(args.before) not in SOURCES:
        ap.error('Expected verified Headset 33')
    targets = [args.output, args.blend, args.report]
    if len(set(p.resolve() for p in targets)) != 3 or any(p.exists() for p in targets):
        ap.error('Use distinct new output paths')
    m = Glb(args.before)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        groups = prepare(m, folder)
        subprocess.run([args.blender, '--background', '--factory-startup', '--disable-autoexec',
                        '--python-exit-code', '1', '--python', str(Path(__file__).with_name('blender_deck.py')),
                        '--', tmp, str(args.blend.resolve())], check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        stats = apply(m, folder)
        m.save(args.output)
    check = Glb(args.output)
    if check.json != m.json or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('VRM readback mismatch')
    hashes = {key: digest(getattr(args, key)) for key in ('before', 'output', 'blend')}
    args.report.write_text(json.dumps(dict(hashes=hashes, groups=groups, stats=stats), indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
