"""Scale the Headset eye assembly around fixed bilateral pivots."""

import argparse
from pathlib import Path

import numpy as np

from headset_aperture import deform, smooth
from headset_deck import Glb, digest

SOURCES = {'9a4912808dfa968201d9dd503e6294b1077827ca4aaadfbea3ea3b6ea8e6193c',
           'cf05164db8d9057eb0363f74424d55be7a82ab37feaf70666a7b3d48394dc42c'}
DEFAULT_RATIO = 1.05


def field(points, yaw=0):
    x, y, z = points.T
    dx = abs(x)
    w = smooth(dx/14)*smooth((93-dx)/21)*smooth((z-12)/24)
    w *= smooth((47-abs(y-1499))/23)
    return np.column_stack((np.sign(x)*(dx-39.71), y-1499, np.zeros_like(x)))*w[:, None]


def fit(m, ratio):
    if not 1 < ratio <= 1.1:
        raise ValueError('Expected scale in (1, 1.1]')
    mesh = m.json['meshes'][0]
    parts = mesh['primitives']
    streams = [parts[0]['attributes'], *parts[0]['targets']]
    source = [{key: s[key] for key in ('POSITION', 'NORMAL')} for s in streams]
    mesh['extras']['eyeScale'] = dict(ratio=ratio, parent=source)
    faces = [m.view(p['indices']).copy().reshape(-1, 3) for p in parts]
    active = np.unique(np.concatenate([faces[i] for i in (1, 2, 3, 5)]))
    if np.intersect1d(active, np.concatenate([faces[0], faces[4]])).size:
        raise ValueError('Unexpected shared brow or mouth')
    x, n = (m.view(source[0][k]).copy() for k in ('POSITION', 'NORMAL'))
    out, normal = deform(x, n, active, ratio-1, field=field)
    a, b, c = np.concatenate(faces).T

    def cross(v):
        return np.cross(v[b]-v[a], v[c]-v[a])

    if np.any((cross(x)*cross(out)).sum(axis=1) < 0):
        raise ValueError('Inverted face')
    for i, stream in enumerate(source):
        data = {'POSITION': out, 'NORMAL': normal}
        if i:
            delta = m.view(stream['POSITION']).copy()
            move = active[np.any(delta[active] != 0, axis=1)]
            if not len(move):
                continue
            points = x[move].astype(float)*1000
            delta[move] += (ratio-1)*(field(points+delta[move]*1000)-field(points))/1000
            data = {'POSITION': delta}
        for key, value in data.items():
            if np.array_equal(m.view(stream[key]), value):
                continue
            acc = m.accessor(value, 'VEC3', 5126, bounds=key=='POSITION', target=34962)
            for p in parts:
                (p['attributes'] if not i else p['targets'][i-1])[key] = acc


def build(source, output, ratio=DEFAULT_RATIO):
    if digest(source) not in SOURCES:
        raise ValueError('Expected Headset 46 temple export')
    if output.exists():
        raise FileExistsError(output)
    m = Glb(source)
    fit(m, ratio)
    m.save(output)
    check = Glb(output)
    if check.json != m.json or check.bin != m.bin:
        raise ValueError('Unexpected VRM readback')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--ratio', type=float, default=DEFAULT_RATIO)
    args = parser.parse_args()
    build(args.source, args.output, args.ratio)
