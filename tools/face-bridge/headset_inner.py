"""Add head-bound inner locks behind the existing Headset curls and nape."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from headset_deck import Glb, digest

SOURCES = {'a05ce58725f62c619ee5dbf57274f50bd3161e8b122af4a117fa4d8f39b9a178',
           '3155633e582ed8604762f1afb607b6b8893f813d2be2394c534a75ffb917ad9a'}

# Headset bind space in mm. Each station sets height, lateral offset, depth,
# half span along the scalp, thickness and slope across the strand.
GUIDES = {
    3: [
        [(1610,82,12,4,1,-.22),(1570,95,12,22,5,-.16),(1547,96,17,22,5,-.22),
         (1520,92,25,13,5,-.23),(1498,87,27,13,5,-.25),(1475,79,22,12,5,-.30),
         (1457,74,8,7,3,-.27),(1447,74,-8,.35,.28,-.20)],
        [(1600,82,29,5,2,-.33),(1560,91,29,14,5,-.32),(1530,90,33,13,5,-.32),
         (1505,89,35,13,5,-.32),(1481,86,31,11,4,-.35),(1460,80,21,7,3,-.29),
         (1450,79,8,.28,.25,-.2)],
        [(1575,95,13,6,1,-.2),(1548,95,13,13,4,-.22),(1522,98,20,8,4,-.23),
         (1505,98,24,9,4,-.25),(1483,93,22,9,4,-.27),(1471,92,13,5,2,-.31),
         (1464,94,5,.28,.24,-.1)]
    ],
    4: [
        [(1476,72,-45,6,2,.15),(1461,67,-41,20,6,.2),(1446,59,-38,22,7,.32),
         (1427,50,-41,16,6,.45),(1411,45,-51,7,4,.5),(1403,46,-62,.3,.23,.5)],
        [(1476,75,-22,6,2,.15),(1461,70,-17,18,5,.1),(1440,63,-19,15,5,.25),
         (1423,57,-25,10,4,.35),(1410,56,-38,.25,.25,.4)],
        [(1460,58,-70,8,3,-.32),(1440,50,-62,17,7,-.32),(1424,43,-62,14,6,-.16),
         (1416,40,-63,8,4,.22),(1408,36,-56,.25,.22,.4)],
        [(1447,16,-86,7,3,.22),(1430,18,-79,17,6,.25),(1421,16,-75,16,5,.29),
         (1414,14,-72,10,4,.24),(1409,16,-68,.23,.21,.4)]
    ]
}


def sweep(guide, side, across_face):
    stations = np.asarray(guide)
    y = np.linspace(stations[0, 0], stations[-1, 0], 33)
    x, z, span, depth, slope = PchipInterpolator(-stations[:, 0], stations[:, 1:])(-y).T
    n = 16
    a = np.arange(n)*2*np.pi/n
    dz = span[:, None]*np.sin(a)
    dx = depth[:, None]*np.cos(a)+slope[:, None]*dz
    if across_face:
        dx, dz = dz, -depth[:, None]*np.cos(a)+slope[:, None]*dz
    points = np.stack([side*(x[:, None]+dx), np.broadcast_to(y[:, None], dz.shape), z[:, None]+dz], -1)
    v = points.reshape(-1, 3)
    i = np.arange((len(y)-1)*n)
    j = i+1-n*(i%n == n-1)
    t = np.vstack([np.c_[i, j, i+n], np.c_[j, j+n, i+n]])
    k = np.arange(1, n-1)
    cap = np.c_[k*0, k, k+1]
    t = np.vstack([t, cap[:, ::-1], cap+len(v)-n])
    if side < 0:
        t = t[:, ::-1]
    f = v[t]
    area = np.cross(f[:, 1]-f[:, 0], f[:, 2]-f[:, 0])
    normals = np.zeros_like(v)
    for col in t.T:
        np.add.at(normals, col, area)
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    return v/1000, normals, np.sin(a), y, t


def lock(guide, side, index, group):
    v, normals, width, y, t = sweep(guide, side, group == 4 and index == 3)
    u = (.33+.06*index if group == 3 else .52+.12*index)+width*.052
    stripe = (1650-y)/400 if group == 3 else .55+(1490-y)/235
    uv = np.stack(np.broadcast_arrays(u, stripe[:, None]), -1).reshape(-1, 2)
    return v, normals, uv, t


def install(model, groups=GUIDES, build=lock, key_name='innerLocks'):
    mesh = model.json['meshes'][2]
    parts = mesh['primitives']
    meta = {}
    for group, guides in groups.items():
        p = parts[group]
        a = p['attributes']
        ids, ids_local = np.unique(model.view(p['indices']).ravel(), return_inverse=True)
        before = ids_local.reshape(-1, 3)
        rows = {k: [model.view(i)[ids]] for k, i in a.items()}
        offset = len(ids)
        faces = [before]
        for side in [-1, 1]:
            for i, guide in enumerate(guides):
                v, normal, uv, t = build(guide, side, i, group)
                rows['POSITION'].append(v)
                rows['NORMAL'].append(normal)
                rows['TEXCOORD_0'].append(uv)
                rows['WEIGHTS_0'].append(np.tile([1, 0, 0, 0], (len(v), 1)))
                rows['JOINTS_0'].append(np.zeros((len(v), 4)))
                faces.append(t+offset)
                offset += len(v)
        for key, streams in rows.items():
            old = model.json['accessors'][a[key]]
            a[key] = model.accessor(np.vstack(streams), old['type'], old['componentType'],
                                    bounds=key == 'POSITION', target=34962)
        p['indices'] = model.accessor(np.vstack(faces).ravel(), 'SCALAR', 5125, target=34963)
        meta[str(group)] = dict(parentVertices=len(ids), parentIndices=before.size,
                                addedVertices=offset-len(ids), addedTriangles=sum(len(f) for f in faces[1:]))
    mesh.setdefault('extras', {})[key_name] = meta
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if digest(args.source) not in SOURCES:
        parser.error('Expected Headset 40b')
    if args.output.exists():
        parser.error('Use a fresh VRM path')
    model = Glb(args.source)
    print(install(model))
    model.save(args.output)
    check = Glb(args.output)
    if check.json != model.json or check.bin != model.bin:
        raise ValueError('Unexpected VRM readback')


if __name__ == '__main__':
    main()
