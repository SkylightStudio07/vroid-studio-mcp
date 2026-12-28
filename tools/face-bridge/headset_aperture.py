"""Sculpt the Headset 34 eye openings while locking existing blink endpoints."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from headset_flow import Glb, digest, smooth

SOURCES = {'50a58d962e3212f012e04f12c51fae4a8752cc5156b8ee70f2cd37d85cfa895c',
           'bad46e852da43bf9f0684bbc6afce1174769b6a87671d86fcbebbe3edb69d99d'}
LOCKS = {'Fcl_EYE_Close': 0, 'Fcl_EYE_Close_R': -1, 'Fcl_EYE_Close_L': 1,
         'SignatureClosed': 0, 'SmirkClosed': 0, 'TalkWarmClosed': 0}
# Approximate near-eye guides on the 1024 x 1536 illustration. The lash and
# skin have distinct borders. Hidden parts of the far eye are not fit.
GUIDES = {3353: ('inner lash', 503, 187), 3362: ('upper inner', 516, 177),
          3374: ('upper mid', 526, 175), 3380: ('upper outer', 535, 173),
          3395: ('wing', 545, 166), 1916: ('lower outer', 539, 182),
          1915: ('lower mid', 535, 185), 1920: ('lower centre', 526, 187),
          1926: ('lower inner', 518, 189)}


def project(points):
    yaw, pitch, roll = np.radians([16, 4.472382426888538, 19.96591311289948])
    right = np.array([np.cos(yaw), 0, -np.sin(yaw)])
    up = np.array([-np.sin(yaw)*np.sin(pitch), np.cos(pitch), -np.cos(yaw)*np.sin(pitch)])
    a, b = (points - [0, 1.465, .035]) @ np.stack([right, up]).T
    pixel = 470.7718266194513 + 479.78562034096296j + 3955.986240649247 * (a - 1j*b) * np.exp(-1j*roll)
    art = 470 + 201j + (pixel - (260+413j)) * (55-23j) / (290-99j)
    return np.array([art.real, art.imag])


def field(points, yaw):
    """Common deformation in millimetres for skin, sclera and lash seams."""
    sx, y, z = points.T
    x = np.abs(sx)
    knots = [0, 9, 16, 23, 32, 39, 46, 54, 60, 65, 70, 78]
    def curve(values):
        return PchipInterpolator(knots, values)(np.clip(x, 0, knots[-1]))

    upper = curve([0, 0, .45, -.25, -1.5, -1, -.8, -.65, .15, .1, 0, 0])
    lower = curve([0, 0, .2, .55, .6, .25, .05, -.05, .2, 0, 0, 0])
    inward = curve([0, 0, 3, 2.55, 1.75, .65, .4, 1.35, 1.7, 1, .55, 0])
    mix = smooth((y - 1491) / 10)
    weight = smooth((y-1477)/11) * smooth((1519-y)/11) * smooth((z-32)/11)
    # The reference tilts both eyes in the same screen direction. Fade the
    # shear with the existing orbit weights so the front and blink stay clean.
    shear = curve([0, 0, 1.2, 1.6, 1.55, .55, -.7, -2.05, -2.4, -2.15, -1.35, 0])
    dy = lower+(upper-lower)*mix + yaw*np.sign(sx)*shear
    # Track the cheek's depth gradient as the outer seam moves medially.
    # Otherwise the rigid, rotating iris can show through the lower lid.
    dz = smooth((x-34)/16) * (inward*.88 + .35) * smooth((71-x)/9)
    return np.column_stack((-np.sign(sx)*inward, dy, dz)) * weight[:, None]


def deform(x, n, active, strength, yaw=0, field=field):
    points = x[active].astype(float)*1000
    out, normals = x.copy(), n.copy()
    out[active] = (points + strength*field(points, yaw))/1000
    # Transport painted normals by the local inverse transpose.
    diff = np.stack([(field(points+d, yaw)-field(points-d, yaw))/.02 for d in np.eye(3)*.01], axis=1)
    jac = np.eye(3) + strength*diff
    if np.min(np.linalg.det(jac)) <= 0:
        raise ValueError('Folded deformation')
    v = np.linalg.solve(jac, n[active, :, None])[:, :, 0]
    v /= np.maximum(1e-12, np.linalg.norm(v, axis=1, keepdims=True))
    changed = np.any(diff != 0, axis=(1, 2))
    normals[active[changed]] = v[changed]
    return out, normals


def apply(m, strength):
    if not 0 < strength <= 1:
        raise ValueError('Strength must be in (0, 1]')
    mesh = m.json['meshes'][0]
    parts = mesh['primitives']
    names = mesh['extras']['targetNames']
    base = parts[0]
    streams = [base['attributes'], *base['targets']]
    faces = [m.view(p['indices']).copy().reshape(-1, 3) for p in parts]
    active = np.unique(np.concatenate([faces[i] for i in (2, 3, 5)]))
    if np.intersect1d(active, np.concatenate([faces[i] for i in (0, 1, 4)])).size:
        raise ValueError('Unexpected shared eye vertices')
    x, n = (m.view(streams[0][k]).copy() for k in ('POSITION', 'NORMAL'))
    out, normals = deform(x, n, active, strength)
    a, b, c = np.concatenate(faces).T
    def cross(p):
        return np.cross(p[b]-p[a], p[c]-p[a])
    if np.any((cross(x)*cross(out)).sum(axis=1) < 0):
        raise ValueError('Reversed face triangle')
    shifts = np.linalg.norm(out-x, axis=1)*1000
    checks = {}
    def verify_pose(original, edited):
        for weight in (.37, .65, 1.):
            start = cross(x + original*weight)
            end = cross(out + edited*weight)
            if np.any((start*end).sum(axis=1) < 0):
                raise ValueError('Reversed triangle in expression')

    for index, side in [(0, 0)] + [(names.index(name)+1, side) for name, side in LOCKS.items()]:
        for k, old, new in [('POSITION', x, out), ('NORMAL', n, normals)]:
            data = new
            if index:
                delta = m.view(streams[index][k]).copy()
                mask = x[:, 0]*side >= 0
                data = delta.copy()
                data[mask] -= (new[mask]-old[mask])
                if k == "POSITION":
                    verify_pose(delta, data)
                err = abs((new+data)[mask]-(old+delta)[mask]).max()
                if err > 2e-7:
                    raise ValueError('Endpoint drift')
                checks.setdefault(names[index-1], {})[k] = float(err)
            acc = m.accessor(data, 'VEC3', 5126, bounds=k=='POSITION', target=34962)
            for part in parts:
                (part['attributes'] if not index else part['targets'][index-1])[k] = acc
    for name, yaw in [('VertexViewOrbitPlus', -1), ('VertexViewOrbitMinus', 1)]:
        index = names.index(name)
        turned, shaded = deform(x, n, active, strength, yaw)
        for k, old, new in [('POSITION', out, turned), ('NORMAL', normals, shaded)]:
            delta = m.view(streams[index+1][k]).copy()
            if k == 'POSITION':
                verify_pose(delta, delta+(new-old))
            delta += new-old
            acc = m.accessor(delta, 'VEC3', 5126, bounds=k=='POSITION', target=34962)
            for part in parts:
                part['targets'][index][k] = acc
    projected = out + (turned-out)*smooth((16-4)/28)*(1-smooth((4.472382426888538-4)/24))
    guides = [dict(vertex=i, label=label, target=[u,v], before=project(x[i]).round(2).tolist(),
                   after=project(projected[i]).round(2).tolist()) for i,(label,u,v) in GUIDES.items()]
    return dict(strength=strength, moved=int(np.count_nonzero(shifts)), maxMm=float(shifts.max()),
                endpointMaxAbs=checks, estimatedProjection=guides)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'output', 'report'):
        ap.add_argument(key, type=Path)
    ap.add_argument('--strength', type=float, default=1.)
    args = ap.parse_args()
    if digest(args.before) not in SOURCES:
        ap.error('Expected verified Headset 34')
    if args.output.resolve()==args.report.resolve() or args.output.exists() or args.report.exists():
        ap.error('Use distinct new output paths')
    m = Glb(args.before)
    report = apply(m, args.strength)
    m.save(args.output)
    check = Glb(args.output)
    if check.json != m.json or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('VRM readback mismatch')
    report['hashes'] = dict(before=digest(args.before), output=digest(args.output))
    args.report.write_text(json.dumps(report, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
