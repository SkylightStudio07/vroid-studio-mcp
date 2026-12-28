"""Fit Headset 44 aperture and iris values on a verified 43 build."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_aperture import LOCKS, deform, smooth
from headset_gold import Glb, decode, digest, validate
from headset_lashes import verify

SOURCES = {'dcce3394a82eb8fc6af9a136648eaa07514d0cd910eb942a98f1cbee8b555f77',
           'fed9e3ee31238655d8628d2df887954f3751345bd27b5e76f9fc62d19cdd4221'}
SHUT = {**LOCKS, 'WinkLeft': 1, 'WinkRight': -1, 'Laugh': 0,
        'Fcl_EYE_Joy_L': 1, 'Fcl_EYE_Joy_R': -1}


def opening(points, yaw=0):
    """Vertical displacement in mm. Keep the full upper ribbon in the plateau."""
    x, y, z = points.T
    x = abs(x)
    span = smooth((x-14)/17)*smooth((65-x)/19)
    mask = span*smooth((z-35)/10)*smooth((y-1472)/14)*smooth((1523-y)/13)
    distance = 2.00*(1-.12*((x-39)/25)**2)
    shift = (smooth((y-1491)/10)-.37)*distance*mask
    return np.column_stack((np.zeros_like(x), shift, np.zeros_like(x)))


def install(model, png):
    doc = model.json
    mat = doc['materials'][1]
    lit = mat['pbrMetallicRoughness']['baseColorTexture']
    shade = mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']
    if lit['index'] != 119 or shade['index'] != 119 or not mat['name'].endswith('_Axis40b'):
        raise ValueError('Unexpected iris material')
    view = doc['bufferViews'][doc['images'][doc['textures'][119]['source']]['bufferView']]
    start = view['byteOffset']
    baked = decode(png)
    validate(decode(model.bin[start:start+view['byteLength']]), baked)
    for center in (518, 1530):
        dark = np.flatnonzero(baked[525, center-80:center+80, 0] < 95)
        if len(dark) < 40 or abs(dark.mean()-79.5) > 3:
            raise ValueError('Unexpected pupil axis')
    mat['name'] += '_Honey44'
    mat['extras']['honeyParent'] = lit['index']
    lit['index'] = shade['index'] = model.texture(png)
    return lit['index']


def fit(model, strength):
    if not 0 < strength <= 1.2:
        raise ValueError('Expected strength in (0, 1.2]')
    mesh = model.json['meshes'][0]
    parts = mesh['primitives']
    names = mesh['extras']['targetNames']
    streams = [parts[0]['attributes'], *parts[0]['targets']]
    parent = [{k: s[k] for k in ('POSITION', 'NORMAL')} for s in streams]
    mesh['extras']['openingParent'] = parent
    faces = [model.view(p['indices']).copy().reshape(-1, 3) for p in parts]
    active = np.unique(np.concatenate([faces[i] for i in (2, 3, 5)]))
    if np.intersect1d(active, np.concatenate([faces[i] for i in (0, 1, 4)])).size:
        raise ValueError('Shared iris, brow or mouth vertices')
    x, n = (model.view(parent[0][k]).copy() for k in ('POSITION', 'NORMAL'))
    out, normals = deform(x, n, active, strength, field=opening)
    # The three rails share one displacement, including the tapered hooks.
    for start in (len(x)-104, len(x)-52):
        for i in range(start, start+42, 3):
            out[i+1:i+3] = x[i+1:i+3]+(out[i]-x[i])
        for tip, root in [(42, 21), (43, 27)]:
            out[start+tip] = x[start+tip]+(out[start+root]-x[start+root])
    for index, side in [(0, 0)]+[(names.index(name)+1, side) for name, side in SHUT.items()]:
        for key, old, new in [('POSITION', x, out), ('NORMAL', n, normals)]:
            data = new
            if index:
                data = model.view(parent[index][key]).copy()
                mask = x[:, 0]*side >= 0
                data[mask] -= new[mask]-old[mask]
            acc = model.accessor(data, 'VEC3', 5126, bounds=key=='POSITION', target=34962)
            for part in parts:
                (part['attributes'] if not index else part['targets'][index-1])[key] = acc
    return dict(strength=strength, moved=int(np.count_nonzero(out[:, 1]-x[:, 1])),
                centerMm=float((out[4065, 1]-out[1920, 1]-x[4065, 1]+x[1920, 1])*1000))


def check_fit(model):
    mesh = model.json['meshes'][0]
    parts = mesh['primitives']
    prior = mesh['extras']['openingParent']
    current = [parts[0]['attributes'], *parts[0]['targets']]
    x, out = (model.view(s[0]['POSITION']) for s in (prior, current))
    fixed = np.unique(np.concatenate([model.view(parts[i]['indices']) for i in (0, 1, 4)]))
    if not np.array_equal(x[:, [0, 2]], out[:, [0, 2]]):
        raise ValueError('Unexpected horizontal or depth edit')
    a, b, c = np.concatenate([model.view(p['indices']) for p in parts]).reshape(-1, 3).T

    def cross(y):
        return np.cross(y[b]-y[a], y[c]-y[a])

    max_error = 0.
    for name, old, new in zip(['base', *mesh['extras']['targetNames']], prior, current):
        for key in ('POSITION', 'NORMAL'):
            if not np.array_equal(model.view(old[key])[fixed], model.view(new[key])[fixed]):
                raise ValueError('Changed protected stream '+name)
        before, after = model.view(old['POSITION']), model.view(new['POSITION'])
        if name in SHUT:
            mask = x[:, 0]*SHUT[name] >= 0
            max_error = max(max_error, float(np.max(abs((x+before)[mask]-(out+after)[mask]))))
        for w in ([0.] if name == 'base' else [.37, .65, 1.]):
            product = (cross(x+w*before)*cross(out+w*after)).sum(axis=1)
            if not np.isfinite(product).all() or product.min() < 0:
                raise ValueError('Invalid face triangle in '+name)
    if max_error > 2e-7:
        raise ValueError('Closed endpoint drift')
    margin = verify(model, dict(vertices=104, retained=68))
    return dict(locked=len(SHUT), maxClosedError=max_error, minLashMargin=margin,
                targets=len(current)-1, protectedVertices=len(fixed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'atlas', 'output', 'report'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--strength', type=float, default=.55)
    args = parser.parse_args()
    if digest(args.before) not in SOURCES:
        parser.error('Expected a verified Headset 43 VRM')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        parser.error('Use distinct new output paths')
    model = Glb(args.before)
    result = fit(model, args.strength)
    result['texture'] = install(model, args.atlas.read_bytes())
    result.update(check_fit(model))
    model.save(args.output)
    check = Glb(args.output)
    if check.json != model.json or check.bin != model.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('Unexpected VRM readback')
    result['hashes'] = {k: digest(getattr(args, k)) for k in ('before', 'atlas', 'output')}
    args.report.write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
