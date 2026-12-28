"""Align Headset 40 iris coverage and pupil centers without changing the rig."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_gold import Glb, decode, digest, validate

SOURCES = {'1d1ff8c4452eb889cd47f71479630d97578d0fc45645d81e0de168249f2f3b3f',
           '1df00dfb3fac42b63ab2a53b80eaf8ae8240e33f93ebad7d511a78d77770a047'}
INWARD_MM = 2.15


def align(position, ids):
    result = position.copy()
    side = np.sign(position[ids, 0])
    if not np.isfinite(position[ids]).all() or set(side) != {-1, 1}:
        raise ValueError('Expected paired iris surfaces')
    # Follow the local eye tangent. A UV shift clips the nasal rim on this mesh.
    result[ids, 0] -= side * (INWARD_MM / 1000)
    result[ids, 2] += .00072
    return result


def install(model, atlas):
    doc = model.json
    prims = doc['meshes'][0]['primitives']
    iris = prims[1]
    mat = doc['materials'][iris['material']]
    lit = mat['pbrMetallicRoughness']['baseColorTexture']
    shade = mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']
    if lit['index'] != 114 or shade['index'] != 114 or not mat['name'].endswith('_HeadsetGold39'):
        raise ValueError('Unexpected eye material')
    view = doc['bufferViews'][doc['images'][doc['textures'][114]['source']]['bufferView']]
    start = view['byteOffset']
    original = decode(model.bin[start:start+view['byteLength']])
    baked = decode(atlas)
    validate(original, baked)
    for center in (518, 1530):
        dark = np.flatnonzero(baked[525, center-80:center+80, 0] < 95)
        if len(dark) < 40 or abs(dark.mean()-79.5) > 3:
            raise ValueError('Expected centered pupil bake')
    ids = np.unique(model.view(iris['indices']))
    old = iris['attributes']['POSITION']
    if len(ids) != 232 or any(p['attributes']['POSITION'] != old or
                              np.intersect1d(ids, model.view(p['indices'])).size
                              for p in prims if p is not iris):
        raise ValueError('Expected isolated Headset iris vertices')
    position = align(model.view(old), ids)
    new = model.accessor(position, 'VEC3', 5126, bounds=True, target=34962)
    for p in prims:
        p['attributes']['POSITION'] = new
    mat['name'] += '_Axis40b'
    mat.setdefault('extras', {})['axisParent'] = dict(position=old, texture=lit['index'])
    lit['index'] = shade['index'] = model.texture(atlas)
    return dict(inwardMm=INWARD_MM, vertices=len(ids), position=new, texture=lit['index'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('before', 'atlas', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = args.output.with_suffix('.json')
    if digest(args.before) not in SOURCES:
        parser.error('Expected verified Headset 40')
    if args.output.exists() or report.exists() or args.output == report:
        parser.error('Expected new VRM and report paths')
    model = Glb(args.before)
    result = install(model, args.atlas.read_bytes())
    model.save(args.output)
    check = Glb(args.output)
    if check.json != model.json or check.bin != model.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('Unexpected VRM readback')
    result['hashes'] = {k: digest(getattr(args, k)) for k in ('before', 'atlas', 'output')}
    report.write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
