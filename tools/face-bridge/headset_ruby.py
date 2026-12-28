"""Rebuild the Headset 41/42 upper lash band, retaining its roots and fully closed shape."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from headset_deck import Glb, digest
from headset_lashes import BAND, ribbon, verify

SOURCES = {'ecae3b1e2ed26d7dd767e233d73d3aca2de6a85bda61dd6389bc2c3ec7d9a8aa',
           'd329356c0e4a8f7a3c8389a066ee898b9334d174bdf0f3b7525e2b99f7ccd1aa'}


def strokes():
    # Lift in millimetres, fading to zero at the sharp outer tip.
    lift = np.array([0, .62, 1., 1.32, 1.53, 1.56, 1.49, 1.39, 1.23, 1.07, .91, .82, .51, 0])
    uv = ribbon(1, False)[2]*[2048, 512]
    offset = np.zeros((len(uv), 3))
    offset[:42, 1] = (lift[:, None]*[0, .71, 1]).ravel()
    offset[42:44, 1] = lift[[7, 9]]
    uv[:42, 1] = np.tile([470, 392, 350], len(BAND))
    uv[42:44, 1] = 460
    uv[44:, 0] = np.tile([1686, 1740], 4)
    uv[44:, 1] = 444
    return offset/1000, uv/[2048, 512]


def check_preservation(model, count):
    face = model.json['meshes'][0]
    parts = face['primitives']
    part = parts[5]
    prior = model.json['materials'][part['material']]['extras']['rubyParent']
    pos = model.view(part['attributes']['POSITION'])
    keep = len(pos)-count
    if any(model.view(p['indices']).max() >= keep for p in parts if p is not part):
        raise ValueError('Unexpected shared lash vertices')
    old = model.view(prior['position'])
    uv = model.view(part['attributes']['TEXCOORD_0'])
    if not np.array_equal(old[:keep], pos[:keep]) or not np.array_equal(model.view(prior['uv'])[:keep], uv[:keep]):
        raise ValueError('Unexpected face edit')
    for name, source, target in zip(face['extras']['targetNames'], prior['targets'], part['targets']):
        a, b = model.view(source), model.view(target['POSITION'])
        if not np.array_equal(a[:keep], b[:keep]):
            raise ValueError('Unexpected expression edit '+name)
        if name == 'Fcl_EYE_Close' and not np.allclose(old+a, pos+b, rtol=0, atol=2e-7):
            raise ValueError('Changed closed lid shape')


def rebuild(model, png):
    face = model.json['meshes'][0]
    parts = face['primitives']
    part = parts[5]
    mat = model.json['materials'][part['material']]
    lit = mat['pbrMetallicRoughness']['baseColorTexture']
    shade = mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']
    if lit['index'] != 113 or shade['index'] != 113 or not mat['name'].endswith('_HeadsetInk36'):
        raise ValueError('Unexpected Headset lash material')
    prior = dict(texture=lit['index'], position=part['attributes']['POSITION'],
                 uv=part['attributes']['TEXCOORD_0'], targets=[t['POSITION'] for t in part['targets']])
    mat.setdefault('extras', {})['rubyParent'] = prior
    mat['name'] += '_Ruby43'
    lit['index'] = shade['index'] = model.texture(png)
    pos = model.view(prior['position']).copy()
    uv = model.view(prior['uv']).copy()
    names = face['extras']['targetNames']
    closed = model.view(prior['targets'][names.index('Fcl_EYE_Close')]).copy()
    lift, strip = strokes()
    n = len(lift)
    halves = []
    for side, start in [(1, len(pos)-2*n), (-1, len(pos)-n)]:
        block = slice(start, start+n)
        roots = ribbon(side, False)[0]
        shift = lift.copy()
        shift[39:42, 0] = -.00068*side
        pos[block] += shift
        uv[block] = strip
        if side < 0:
            uv[block, 0] = 1-strip[:, 0]
        halves.append((block, roots, shift))

    def replace(data, key, index=None):
        acc = model.accessor(data, 'VEC2' if key == 'TEXCOORD_0' else 'VEC3', 5126,
                             bounds=key == 'POSITION', target=34962)
        for p in parts:
            (p['attributes'] if index is None else p['targets'][index])[key] = acc

    replace(pos, 'POSITION')
    replace(uv, 'TEXCOORD_0')
    for i, (name, acc) in enumerate(zip(names, prior['targets'])):
        if name.startswith('VertexView'):
            continue
        delta = model.view(acc).copy()
        changed = False
        for block, roots, shift in halves:
            b = closed[roots]
            amount = np.clip(np.sum(b*delta[roots])/np.sum(b*b), 0, 1)
            if amount:
                delta[block] -= shift*amount
                changed = True
        if changed:
            replace(delta, 'POSITION', i)
    return dict(vertices=n*2, retained=68, targets=len(names), texture=lit['index'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'atlas', 'output', 'report'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if digest(args.before) not in SOURCES:
        parser.error('Expected a verified Headset 41/42 VRM')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        parser.error('Use distinct new output paths')
    with Image.open(args.atlas) as image:
        if image.format != 'PNG' or image.mode != 'RGBA' or image.size != (2048, 512):
            parser.error('Expected a 2048 by 512 RGBA PNG')
        alpha = np.asarray(image)[:, :, 3]
        for half in (alpha, alpha[:, ::-1]):
            if half[348:472, 1158:1752].min() < 255:
                parser.error('Incomplete upper lash strip')
    model = Glb(args.before)
    result = rebuild(model, args.atlas.read_bytes())
    check_preservation(model, result['vertices'])
    result['minOrientationRatio'] = verify(model, result)
    model.save(args.output)
    check = Glb(args.output)
    if check.json != model.json or check.bin != model.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('VRM readback mismatch')
    result['hashes'] = {k: digest(getattr(args, k)) for k in ('before', 'atlas', 'output')}
    args.report.write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
