"""Sculpt the Headset pinnae, recessed fur and the locks above the headphones."""
import argparse
from copy import deepcopy
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from headset_deck import Glb, digest
from headset_guard import verify_lock
from headset_inner import install

SOURCES = {'0dd2405836b61c1404e6168edfe6707fce8987f23726f6d1d8d18ef49b432fe2',
           'af03c40976b33b0c0bef6a298f847308d2bb9ef43ce13c0511a925c2ec7b2adb'}


def rings(x, y, z, u, v, side):
    xyz = np.stack(np.broadcast_arrays(x*side, y, z), -1)
    rows, n = xyz.shape[:2]
    uv = np.stack(np.broadcast_arrays(u, v, x, y, z)[:2], -1)
    points = xyz.reshape(-1, 3)
    i = np.arange(n*(rows-1))
    j = i+1-(i % n == n-1)*n
    cap = np.arange(1, n-1)
    fan = np.c_[cap*0, cap, cap+1]
    faces = np.vstack((np.c_[i, i+n, j], np.c_[j, i+n, j+n], fan, fan[:, ::-1]+len(points)-n))
    if side < 0:
        faces = faces[:, ::-1]
    tri = points[faces]
    area = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    normals = np.zeros_like(points)
    for col in faces.T:
        np.add.at(normals, col, area)
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    return points*.001, normals, uv.reshape(-1, 2), faces


def pinna(t, f, g, side):
    # Longitudinal section follows the asymmetric 46C silhouette in bind-space mm.
    h = [0, .12, .30, .48, .7, .85, .94, .98, .996, 1]
    w = PchipInterpolator(h, [18, 32, 43.6, 40, 28, 18.6, 11.7, 7.6, 3.4, .85])(t)
    d = PchipInterpolator(h, [18, 24, 28, 26, 20, 13, 8, 5, 2.6, .68])(t)
    x = 59+(40 if side > 0 else 43.4)*t+3.2*np.sin(np.pi*t)+f*w
    y = 1570+(132 if side > 0 else 124)*t-16*(1-t)*f
    front = np.maximum(0, g)
    fold = np.sin(np.pi*t)**.8
    z = 1-19*t-18*f*(1-.56*t)*np.minimum(1, w/13)+d*g
    z += fold*(5*np.exp(-((f-.51)/.235)**2)*front-15*front**5)
    back = -13.-.186*(y-1580)
    z += np.logaddexp(0., (back-z)/4.)*3.72
    return x, y, z


def shell(side):
    t = np.r_[np.linspace(0, .94, 39), .96, .975, .987, .995, .999, 1][:, None]
    angle = np.arange(56)*2*np.pi/56
    f, g = np.cos(angle), np.sin(angle)
    x, y, z = pinna(t, f, g, side)
    # The warm, unmarked half of the shell atlas keeps the fur separate.
    return rings(x, y, z, .5+.47*f, .536+.44*t*(1-.91*np.exp(-(f/.52)**2)*np.maximum(0, g)), side)


def vane(side, guide, shade=None, samples=21):
    # Embed tapered locks in the curved front surface rather than a flat plane.
    t = np.linspace(guide[0][0], guide[-1][0], samples)[:, None]
    a = np.arange(12)*np.pi/6
    guide = np.array(guide)
    c, span, lift, thickness = np.moveaxis(PchipInterpolator(guide[:, 0], guide[:, 1:])(t), -1, 0)
    f = c+span*np.cos(a)
    x, y, z = pinna(t, f, np.sqrt(1-f*f), side)
    z += lift+thickness*np.sin(a)
    if shade is None:
        u = .1+.063*np.cos(a)
        v = .89-.56*t+.08*np.cos(a)
    else:
        u = shade+.49*np.cos(a)**2+.3*(2*t-1)**2
        v = .5
    return rings(x, y, z, u, v, side)


def fur(side):
    # Narrow dark bowl. End it under the small inner fold near the tip.
    yield 8, vane(side, [
        (.39, -.16, .012, -.4, .25), (.435, -.12, .15, -.32, 1.4),
        (.48, -.07, .30, -.3, 1.9), (.60, -.02, .256, -.18, 1.6),
        (.75, .046, .184, -.16, 1.24), (.855, .15, .089, -.13, .75),
        (.907, .21, .012, -.18, .22)], .294, 38)
    for start, end, root, tip, width in [
            (.245, .534, .11, -.124, .18), (.296, .602, .24, -.019, .112),
            (.375, .659, .32, -.092, .123), (.507, .718, .315, .087, .077),
            (.542, .78, .345, .03, .085), (.69, .84, .297, .126, .064)]:
        h = end-start
        yield 7, vane(side, [
            (start, root, .013, -.45, .24),
            (start+.38*h, root*.77+tip*.23, width, 1.4, 2.2),
            (start+.73*h, root*.62+tip*.38, width*.48, 2.58, 1.1),
            (start+.92*h, root*.29+tip*.71, width*.14, 2.74, .53),
            (end, tip, .006, 2.75, .13)])
    for start, end, root, tip in [
            (.403, .537, -.195, -.107), (.48, .648, -.264, -.16),
            (.545, .686, -.228, -.12), (.62, .787, -.141, -.025), (.738, .848, -.056, .09)]:
        yield 7, vane(side, [
            (start, root, .012, -.2, .16), ((start+end)/2, root-.04, .099, 1.5, 1.55),
            (end, tip, .005, 2.6, .12)])

# Height, lateral distance, forward offset, span, thickness and twist.
ROOTS = [
    [(1634, 69, 25, 2, 1, -.5), (1611, 83, 46, 13, 6, -.44),
     (1589, 98, 42, 16, 7, -.39), (1567, 104, 32, 16, 7, -.32),
     (1548, 108, 33, 11, 5, -.43), (1528, 103, 47, 3, 2, -.4),
     (1521, 100, 52, .22, .19, -.4)],
    [(1612, 80, 15, 2, 1, -.2), (1593, 94, 32, 11, 6, -.31),
     (1570, 106, 21, 14, 7, -.23), (1558, 110, 16, 11, 6, -.18),
     (1544, 113, 23, 7, 4, -.35), (1533, 109, 36, .24, .22, -.4)],
    [(1622, 79, 45, 1, 1, -.46), (1594, 94, 57, 10, 6, -.43),
     (1570, 103, 53, 13, 6, -.39), (1550, 109, 47, 11, 5, -.36),
     (1535, 112, 43, 6, 3, -.31), (1522, 110, 29, .22, .22, -.3)]
]


def pieces():
    for side in (-1, 1):
        yield 6, shell(side)
        yield from fur(side)


def sculpt(model):
    mesh = model.json['meshes'][2]
    parts = mesh['primitives']
    saved = mesh['extras']['auricleParent'] = deepcopy([parts[3], *parts[6:9]])
    install(model, {3: ROOTS}, key_name='earLocks')
    groups = {k: [] for k in range(6, 9)}
    for k, obj in pieces():
        groups[k].append(obj)
    for k, items in groups.items():
        p = parts[k]
        streams = p['attributes']
        xyz, n, uv = [np.vstack([o[i] for o in items]) for i in range(3)]
        offset = np.cumsum([0]+[len(o[0]) for o in items])
        faces = np.vstack([o[3]+a for o, a in zip(items, offset)])
        data = dict(POSITION=xyz, NORMAL=n, TEXCOORD_0=uv,
                    JOINTS_0=np.zeros((len(xyz), 4)), WEIGHTS_0=np.tile([1, 0, 0, 0], (len(xyz), 1)))
        verify_lock(xyz, faces, data['JOINTS_0'], data['WEIGHTS_0'])
        for name, values in data.items():
            old = model.json['accessors'][streams[name]]
            streams[name] = model.accessor(values, old['type'], old['componentType'],
                                            bounds=name=='POSITION', target=34962)
        p['indices'] = model.accessor(faces.ravel(), 'SCALAR', 5125, target=34963)
    return saved


def build(source, output):
    if digest(source) not in SOURCES:
        raise ValueError('Expected Headset 46C/47')
    if output.exists():
        raise FileExistsError(output)
    model = Glb(source)
    sculpt(model)
    model.save(output)
    test = Glb(output)
    if test.json != model.json or test.bin != model.bin:
        raise ValueError('VRM readback failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.source, args.output)
