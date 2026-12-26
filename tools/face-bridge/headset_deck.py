"""Fit generated HairDeck locks to a verified Headset 32 bind pose."""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d, minimum_filter1d

from fit_reference import Glb
from transfer import digest

SOURCES = {
    '2aac3434dff259c1c25b4e43f328124e4918088b7eff883d251606d68b1c19e9',
    '4aff09fe0737f7986f7137e0d246abfb748e035db4cc2bca3bdd7ee6acf9d31f',
}
RIG = ('VH_Long_Wave', 'VH_Underflow', 'VH_Outer_Wave')
RINGS, SIDES = 55, 8


def arc(x):
    lengths = np.linalg.norm(np.diff(x[:, :3], axis=0), axis=1)
    return np.r_[0, lengths.cumsum()]


def sample(x, t):
    length = arc(x)
    if not np.isfinite(x).all() or length[-1] < 1e-5:
        raise ValueError('Invalid hair path')
    return np.array([np.interp(t, length / length[-1], col) for col in x.T]).T


def select(cards, chains, t):
    paths = {i: sample(np.asarray(c['joints'], float), t) for i, c in enumerate(chains)
             if c['joints'][0][1] - c['joints'][-1][1] > .32}
    if not paths:
        raise ValueError('Missing long HairDeck chains')
    locks = []
    for i, card in enumerate(cards):
        seq = np.asarray(card['seq'], float)
        if seq.ndim != 2 or seq.shape[1] != 8 or not np.isfinite(seq).all():
            raise ValueError('Expected finite HairDeck samples with eight components')
        if seq[0, 1] - seq[-1, 1] < .39 or seq[-1, 2] > -.015:
            continue
        colors = np.asarray(card['colors'], float)
        if colors.shape != (16, 3) or not np.isfinite(colors).all():
            raise ValueError('Expected a 16-stop HairDeck RGB ramp')
        ramp = np.array([np.interp(t, np.linspace(0, 1, len(colors)), c) for c in colors.T]).T
        curve = np.c_[sample(seq, t), ramp]
        closest = min(paths, key=lambda k: np.mean((paths[k] - curve[:, :3]) ** 2))
        locks.append((i, closest, curve, paths[closest], arc(seq)[-1]))
    # Preserve the outer sweep, the secondary layer and the shorter counter-sweep.
    locks.sort(key=lambda q: np.mean(q[2][-12:, 0] + q[3][-12:, 0]))
    if len(locks) < 9:
        raise ValueError('Too few descending locks for three layers')
    split = [0, round(.42 * len(locks)), round(.70 * len(locks)), len(locks)]
    return [locks[a:b] for a, b in zip(split, split[1:])]


def unit(x):
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    if np.any(norm < 1e-8):
        raise ValueError('Degenerate strand frame')
    return x / norm


def tube(center, width, depth, twist):
    tangents = unit(np.gradient(center, axis=0))
    axis = np.array([1., 0., 0.])
    frames = []
    for tangent in tangents:
        axis = unit(axis - tangent * np.dot(axis, tangent))
        frames.append(axis)
    a = np.arange(SIDES) * (2 * np.pi / SIDES)
    u, v = np.array(frames), np.cross(tangents, frames)
    c, s = np.cos(twist[:, None]), np.sin(twist[:, None])
    w, h = width[:, None] * (u * c + v * s), depth[:, None] * (v * c - u * s)
    points = center[:, None] + w[:, None] * np.cos(a)[:, None] + h[:, None] * np.sin(a)[:, None]
    rings = np.arange(len(center) * SIDES).reshape(-1, SIDES)
    i, j = rings[:-1].ravel(), np.roll(rings[:-1], -1, axis=1).ravel()
    strip = np.vstack([np.c_[i, j, i + SIDES], np.c_[j, j + SIDES, i + SIDES]])
    cap = np.array([[0, n, n + 1] for n in range(1, SIDES - 1)])
    triangles = np.vstack([strip, cap[:, ::-1], cap + rings[-1, 0]])
    uv = np.stack(np.meshgrid(.5 + .48 * np.cos(a), np.linspace(0, 1, len(center))), axis=-1)
    return points.reshape(-1, 3), triangles, uv.reshape(-1, 2)


def skinning(distance, knots, slots):
    # The terminal joint has no skin slot. Blend the first joint into the head at the tie.
    f = np.interp(distance, knots, np.minimum(np.arange(len(knots)), len(slots) - 1))
    low = f.astype(int)
    mix = f - low
    root = np.clip(1 - distance / .055, 0, 1)
    slots = np.array(slots)
    zero = np.zeros_like(low)
    j = np.c_[zero, slots[low], slots[np.ceil(f).astype(int)], zero]
    w = np.c_[root, (1 - root) * (1 - mix), (1 - root) * mix, zero]
    return j.repeat(SIDES, axis=0), w.repeat(SIDES, axis=0)


def layer(locks, guide, slots, t, branch):
    knots = arc(guide)
    spline = CubicSpline(knots, guide, bc_type='natural')
    profiles = np.array([q[:, :3] - .45 * path for _, _, q, path, _ in locks])
    profiles -= profiles.mean(axis=0)
    lengths = [x[-1] for x in locks]
    widths = [np.percentile(q[:, 3:5].max(axis=1), 80) for _, _, q, _, _ in locks]
    order = np.argsort(widths).argsort()
    for k, (index, cluster, curve, path, length) in enumerate(locks):
        fine = order[k] < round(len(locks) * .36)
        bundle = min(2, k * 3 // len(locks))
        reach = (.85, .95, .79)[bundle] + .08 * (length - min(lengths)) / max(.001, np.ptp(lengths))
        distance = t * reach * knots[-1]
        center = spline(distance)
        fade = np.minimum(distance / .35, 1)
        spread = (k + .5) / len(locks) - .5
        delta = gaussian_filter1d(profiles[k], 1.7, axis=0)
        delta = np.tanh(delta / [.105, .12, .13]) * [.073, .033, .054]
        delta[:, 0] += spread * (.073 if branch != 1 else .058)
        delta[:, 0] += (-.020, -.020, .007)[branch] * np.sin(2 * np.pi * t)**3
        delta[:, 0] += (-.026, -.068, .042)[branch] * np.exp(-((t - .69) / .21)**2)
        delta[:, 2] -= .028 * np.sin(np.pi * t)
        center += delta * fade[:, None]
        center[:, 0] += (.014, -.007, -.031)[branch] * np.exp(-((distance - .17) / .131)**2)
        center[:, 2] += .013 * np.exp(-distance * 18)
        center[:, 1] += .011 * np.exp(-((distance - .055) / .047)**2)
        # Finish with staggered inward hooks. Keep the generated bend through the shoulder.
        start = int(.77 * len(t))
        u = np.linspace(0, 1, len(t) - start)[:, None]
        side = 1 if branch == 2 else -1
        p = center[start].copy()
        q = p + unit(center[start] - center[start-1]) * .089
        r = center[-1].copy()
        r[0] = .42 * r[0] + .58 * guide[-1, 0] + side * (.041, -.049, -.034)[bundle]
        r[1] += (.056, .012, .053)[bundle] + (.025 if fine else 0)
        control = r + [side * (.073, .129, -.096)[bundle], -.101, -.012]
        center[start:] = (1-u)**3*p + 3*(1-u)**2*u*q + 3*(1-u)*u**2*control + u**3*r
        center[1:-1] = gaussian_filter1d(center, 1.12, axis=0, mode='nearest')[1:-1]
        section = gaussian_filter1d(np.maximum(curve[:, 3], curve[:, 4]), 1.6)
        shape = np.clip(section / max(widths[k], .001), .28, 1.12)
        scale = (.005 if fine else np.clip(widths[k] * .69, .019, .038))
        width = scale * (.49 + .51 * shape) * (.92 + .18 * fade)
        width *= 1 + .16 * np.exp(-((distance - .092) / .079)**2)
        width *= np.clip((1 - t) * 4.5, .017, 1)**1.2
        # Keep the inside of a tight curl narrower than its bend radius.
        speed = np.linalg.norm(np.gradient(center, axis=0), axis=1)
        turn = np.linalg.norm(np.gradient(unit(np.gradient(center, axis=0)), axis=0), axis=1)
        radius = speed / np.maximum(turn, .001)
        width = np.minimum(width, .58 * minimum_filter1d(radius, 3))
        depth = width * (.42 + .24 * np.clip(curve[:, 4] / np.maximum(.001, section), 0, 1))
        twist = gaussian_filter1d(curve[:, 5], 3) * .58 + spread * .54
        x, faces, uv = tube(center, width, depth, twist)
        joints, weights = skinning(distance, knots, slots)
        yield int(fine), dict(card=index, chain=cluster), dict(
            x=x, faces=faces, uv=uv, joints=joints, weights=weights,
            color=curve[:, 8:].repeat(SIDES, axis=0).clip(0, 1))


def fit(m, cards, chains, folder):
    doc = m.json
    nodes = doc['nodes']
    bones = doc['skins'][next(n['skin'] for n in nodes if n.get('mesh') == 2)]['joints']
    parents = {child: i for i, n in enumerate(nodes) for child in n.get('children', [])}
    rig = {s['name']: s for s in doc['extensions']['VRMC_springBone']['springs']}
    parts = doc['meshes'][2]['primitives'][14:20]
    meta = dict(names=[nodes[i]['name'] for i in bones], groups=[], guides={})
    t = np.linspace(0, 1, RINGS)
    if meta['names'][0] != 'J_Bip_C_Head':
        raise ValueError('Expected head slot 0')
    for b, locks in enumerate(select(cards, chains, t)):
        ids = [j['node'] for j in rig[RIG[b]]['joints']]
        guide = np.array([m.node_world(i, parents)[:3, 3] for i in ids])
        meta['guides'][RIG[b]] = guide.tolist()
        slots = [bones.index(i) for i in ids[:-1]]
        layers = list(layer(locks, guide, slots, t, b))
        for fine in range(2):
            n = 2 * b + fine
            name = doc['materials'][parts[n]['material']]['name']
            group = [data for f, info, data in layers if f == fine]
            meta['groups'].append(dict(name=name, locks=[info for f, info, _ in layers if f == fine]))
            for j, data in enumerate(group):
                data['faces'] += j * RINGS * SIDES
            if fine:
                # Keep the authored flyaway curls that trace the original illustration.
                indices, inverse = np.unique(m.view(parts[n]['indices']).ravel(), return_inverse=True)
                attrs = parts[n]['attributes']
                group.append(dict(x=m.view(attrs['POSITION'])[indices],
                                  faces=inverse.reshape(-1, 3) + len(group) * RINGS * SIDES,
                                  uv=m.view(attrs['TEXCOORD_0'])[indices],
                                  joints=m.view(attrs['JOINTS_0'])[indices],
                                  weights=m.view(attrs['WEIGHTS_0'])[indices],
                                  color=np.ones((len(indices), 3))))
                meta['groups'][-1]['retainedVertices'] = len(indices)
            np.savez(folder / f'{n}.npz', **{k: np.vstack([a[k] for a in group]) for k in group[0]})
    view = doc['bufferViews'][doc['images'][104]['bufferView']]
    start = view.get('byteOffset', 0)
    (folder / 'Hair.png').write_bytes(m.bin[start:start + view['byteLength']])
    (folder / 'rig.json').write_text(json.dumps(meta), encoding='utf8')
    return meta


def inject(m, folder):
    groups = []
    for i in range(6):
        with np.load(folder / f'clean{i}.npz') as data:
            group = dict(data)
        if not all(np.isfinite(a).all() for a in group.values()):
            raise ValueError('Non-finite Blender output')
        if not np.allclose(np.linalg.norm(group['normal'], axis=1), 1, atol=.001):
            raise ValueError('Missing normals')
        if not np.allclose(group['weights'].sum(axis=1), 1):
            raise ValueError('Bad weights')
        a, b, c = group['faces'].T
        x, normals = group['x'], group['normal']
        outward = np.cross(x[b] - x[a], x[c] - x[a])
        folded = (outward * (normals[a] + normals[b] + normals[c])).sum(axis=1) <= 0
        if np.any(folded):
            raise ValueError(f'Folded strand in part {i} at vertices {a[folded][:8]}')
        groups.append(group)
    # UniVRM can copy every vertex in a shared accessor once per primitive.
    for p, g in zip(m.json['meshes'][2]['primitives'][14:20], groups):
        attrs = {}
        for key, field, size, component in [('POSITION', 'x', 3, 5126), ('NORMAL', 'normal', 3, 5126),
                                            ('TEXCOORD_0', 'uv', 2, 5126), ('JOINTS_0', 'joints', 4, 5123),
                                            ('WEIGHTS_0', 'weights', 4, 5126)]:
            attrs[key] = m.accessor(g[field], f'VEC{size}', component, bounds=key == 'POSITION', target=34962)
        p['attributes'] = attrs
        p['indices'] = m.accessor(g['faces'].ravel(), 'SCALAR', 5125, target=34963)
    return dict(vertices=sum(len(g['x']) for g in groups), triangles=sum(len(g['faces']) for g in groups))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('before', 'cards', 'chains', 'output', 'blend', 'report'):
        ap.add_argument(arg, type=Path)
    ap.add_argument('--blender', default='blender')
    args = ap.parse_args()
    if digest(args.before) not in SOURCES:
        ap.error('Expected the original Headset 32 VRM')
    targets = [args.output, args.blend, args.report]
    if len(set(p.resolve() for p in targets)) != 3 or any(p.exists() for p in targets):
        ap.error('Use three distinct new output paths')
    m = Glb(args.before)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        meta = fit(m, json.loads(args.cards.read_bytes()), json.loads(args.chains.read_bytes()), folder)
        subprocess.run([args.blender, '--background', '--factory-startup', '--disable-autoexec',
                        '--python-exit-code', '1', '--python', str(Path(__file__).with_name('blender_deck.py')),
                        '--', tmp, str(args.blend.resolve())], check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        stats = inject(m, folder)
        m.save(args.output)
    check = Glb(args.output)
    before = Glb(args.before)
    if not check.bin.startswith(before.bin) or check.json != m.json:
        raise ValueError('VRM readback mismatch')
    hashes = {key: digest(getattr(args, key)) for key in ('before', 'cards', 'chains', 'output', 'blend')}
    args.report.write_text(json.dumps(dict(**stats, hashes=hashes, groups=meta['groups']), indent=2), encoding='utf8')
    print(stats)


if __name__ == '__main__':
    main()
