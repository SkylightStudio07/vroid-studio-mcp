"""Build skinned upper eyelid ribbons and lash blades on Headset 37."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_deck import Glb, digest

SOURCES = {'47dabc13e4fa5344151a9026d0e1de3189b137aed514b77f1e3328a55018134e',
           '0ec6874bbf2636d173747b9b1c301c3ba06a12a88d42b207c5d69327e000cfb6'}

# From nose to temple. Root offsets, band width and forward curl in millimetres.
# u samples pigment inside the existing atlas. The mesh defines the silhouette.
#       anchor   dx    dy    dz   width  curl  u
BAND = [
    (3356, -.25, -3.45, -.25, .13, .12, 1160),
    (3356,  1.72, -1.89, .52, 2.2, .6, 1190),
    (3357,   0, -.33, .78, 2.95, 1.3, 1230),
    (3361,   0, -.14, .6, 3.88, 1.7, 1270),
    (3362,   0, -.37, .5, 4.22, 2.0, 1320),
    (3369,   0, -.54, .5, 3.94, 2.1, 1380),
    (3374,   0, -.61, .5, 3.65, 2.2, 1460),
    (3375,   0, -.55, .5, 3.53, 2.1, 1540),
    (3380,   0, -.46, .5, 3.55, 1.8, 1610),
    (3385,   0, -.39, .6, 3.37, 1.65, 1650),
    (3390,   -.04, -.31, .6, 3.09, 1.5, 1680),
    (3394,   0, -.65, 1.05, 2.93, 1.2, 1710),
    (3394, 2.4,  .75, .4, 1.94, .92, 1730),
    (3394, 6.3,  3.7, -.1, .13, .05, 1750),
]
# Closed eyelids have a different inner tangent and a thinner, shorter wing.
CLOSED = [
    (-2.8, .62, 2.2, .15), (0, -.5, 2.1, 1.2), (0, -.1, 1.8, 1.9),
    (0, .1, 1.3, 2.32), (0, 0, .9, 2.48), (0, 0, .8, 2.55),
    (0, 0, .8, 2.6), (0, 0, .8, 2.45), (0, 0, .8, 2.3),
    (0, 0, 1.4, 2.15), (-1.1, 0, 2.5, 1.85), (0, -.8, 3.35, 1.64),
    (2.3, -.25, 2.85, 1.36), (5.3, 1.1, 1.05, .13),
]
CLEARANCE = [0, .35, 1.25, 2., 2.65, 2.15, 1.65, 1.9, 2.25, 2.5, 2.1, 1.45, .92, .15]
BLADES = [(7, 4.25, 1.18, 1.35), (9, 4.1, 1.31, 1.48)]


def ribbon(side, closed):
    vertices, faces = [], []

    def vertex(i, offset, u, v):
        if side < 0:
            i += 55
        vertices.append((i, np.array(offset)*[side, 1, 1], [.5+side*(u/2048-.5), v/512]))
        return len(vertices)-1

    for j, (i, dx, dy, dz, width, curl, u) in enumerate(BAND):
        curl += CLEARANCE[j]
        if closed:
            dx, dy, dz, width = CLOSED[j]
            curl *= .42
        for level, y in [(0, 218), (.71, 185), (1, 163 if 1250 < u < 1600 else 179 if u >= 1600 else 197)]:
            k = vertex(i, (dx, dy+width*level, dz+curl*level), u, y)
            if j and level:
                faces.extend([(k-4, k-1, k), (k-4, k, k-3)])
    for j, reach, lift, depth in BLADES:
        # Share the full root edge, including during winks and expression blends.
        k = 3*j+2
        i, _, _, _, width, curl, u = BAND[j+1]
        z = curl+depth+1.6
        if closed:
            width = CLOSED[j+1][-1]
            z = CLOSED[j+1][2]+CLEARANCE[j+1]*.42+.65
            reach, lift = CLOSED[j+1][0]-.55, .52
        tip = vertex(i, (reach, width+lift, z), u, 190)
        faces.append((k, k+3, tip))
    # Join the outer bend to the upper edge and taper towards the lower lid.
    a, b = 30, 33
    for i, width in [(3400, 1.23), (3403, .91), (3405, .66), (3407, .32)]:
        dx = (-1.24 if i == 3400 else -.24) if closed else {3400: -1.79, 3403: -.81}.get(i, -.37)
        if not closed:
            width *= .71
        dy = (-1.36 if i == 3400 else -.86 if i == 3405 else -.18) if closed else -.03
        r = vertex(i, (dx, dy, .66), 1735, 202)
        t = vertex(i, (width+dx, dy-(1.86 if closed and i >= 3403 else .94)*width, .62), 1750, 202)
        faces.extend([(a, r, t), (a, t, b)])
        a, b = r, t
    roots, offsets, uv = zip(*vertices)
    triangles = np.array(faces)
    return (np.array(roots), np.array(offsets)/1000, np.array(uv),
            triangles if side > 0 else triangles[:, ::-1])


def orientation_margin(points, triangles, delta):
    """Minimum signed projected area ratio for all linear weights in [0, 1]."""
    def area(q):
        a, b, c = q[triangles].transpose(1, 0, 2)
        return np.cross(b-a, c-a)

    normal = area(points)
    base = np.sum(normal*normal, axis=1)
    if np.any(base < 1e-18):
        raise ValueError('Collapsed lash triangle')
    # Projected area is quadratic in the blend weight. Include the vertex
    # of each convex parabola so a transient inversion cannot pass.
    quad = np.sum(normal*area(delta), axis=1)
    end = np.sum(normal*area(points+delta), axis=1)
    slope = end-base-quad
    t = np.clip(-slope/(2*np.maximum(quad, 1e-30)), 0, 1)
    margin = float(np.min(np.minimum(end, base+t*(slope+t*quad))/base))
    if not np.isfinite(margin) or margin <= 0:
        raise ValueError('Lash triangle inversion')
    return margin


def verify(model, report):
    mesh = model.json['meshes'][0]
    p = mesh['primitives'][5]
    size = report['vertices']
    pos = model.view(p['attributes']['POSITION'])
    indices = model.view(p['indices']).reshape(-1, 3)[report['retained']:].astype(int)
    indices -= len(pos)-size
    if not np.array_equal(np.unique(indices), np.arange(size)):
        raise ValueError('Incomplete lash surface')
    if not np.allclose(model.view(p['attributes']['WEIGHTS_0'])[-size:], [1, 0, 0, 0]):
        raise ValueError('Unexpected lash binding')
    margins = {}
    for name, target in zip(mesh['extras']['targetNames'], p['targets']):
        delta = model.view(target['POSITION'])[-size:].astype(float)
        margins[name] = orientation_margin(pos[-size:].astype(float), indices, delta)
    return min(margins.values())


def generate(model):
    mesh = model.json['meshes'][0]
    parts = mesh['primitives']
    part = parts[5]
    attr = part['attributes']
    if any(q['attributes'] != attr or q['targets'] != part['targets'] for q in parts):
        raise ValueError('Expected shared face streams')
    n = len(model.view(attr['POSITION']))
    indices = model.view(part['indices']).copy().reshape(-1, 3)
    uv = model.view(attr['TEXCOORD_0']).copy()
    # Retain the separate crease and lower rim.
    keep = (indices >= 3463).all(axis=1) | (uv[indices, 1].min(axis=1)*512 < 80)
    right, left = [ribbon(s, False) for s in (1, -1)]
    roots, offset, tex = (np.concatenate([right[i], left[i]]) for i in range(3))
    closed = np.concatenate([ribbon(s, True)[1] for s in (1, -1)])
    faces = np.vstack([indices[keep], right[3]+n, left[3]+n+len(right[0])])
    names = mesh['extras']['targetNames']
    reference = model.view(part['targets'][names.index('Fcl_EYE_Close')]['POSITION'])[roots].copy()
    src = [attr, *part['targets']]
    for j, stream in enumerate(src):
        for key, index in stream.items():
            old = model.view(index).copy()
            extra = old[roots].copy()
            if key == 'POSITION':
                if j == 0:
                    extra += offset
                else:
                    # Project the expression on each eye's local blink motion.
                    for half in np.split(np.arange(len(roots)), 2):
                        b = reference[half]
                        amount = np.clip(np.sum(b*extra[half])/np.sum(b*b), 0, 1)
                        if names[j-1].startswith('VertexView'):
                            amount = 0
                        extra[half] += (closed-offset)[half]*amount
            elif key == 'TEXCOORD_0':
                extra = tex
            meta = model.json['accessors'][index]
            data = np.vstack([old, extra])
            acc = model.accessor(data, meta['type'], meta['componentType'],
                                 bounds=key=='POSITION', target=34962)
            for q in parts:
                (q['attributes'] if j == 0 else q['targets'][j-1])[key] = acc
    part['indices'] = model.accessor(faces.ravel(), 'SCALAR', 5125, target=34963)
    return dict(vertices=len(roots), triangles=len(faces)-int(keep.sum()),
                retained=int(keep.sum()), morphTargets=len(names))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'output', 'report'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if digest(args.before) not in SOURCES:
        parser.error('Expected verified Headset 37')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        parser.error('Use distinct new output paths')
    model = Glb(args.before)
    result = generate(model)
    verify(model, result)
    model.save(args.output)
    check = Glb(args.output)
    if model.json != check.json or model.bin != check.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('Unexpected VRM readback')
    result['minOrientationRatio'] = verify(check, result)
    result['hashes'] = dict(before=digest(args.before), output=digest(args.output))
    args.report.write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
