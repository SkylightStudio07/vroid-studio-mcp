"""Install a newly drawn lash atlas on a verified Headset 35 copy."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from headset_deck import Glb, digest

SOURCES = {'d0f6225e4ad88e6e4b952e0cd643479b5d0a78adefe36439b7839f837f36c784',
           'e98c9e9b3a627e2ecb1f080354abe1d0487ff78b99b42998c6558454983b92e2'}


def validate(alpha):
    if alpha.shape != (512, 2048):
        raise ValueError('Expected a 2048 by 512 lash atlas')
    y, x = np.nonzero(alpha)
    x = np.maximum(x, 2047-x)
    if np.any((x < 1035) | (x > 1871) | (y < 48) | (y > 315)):
        raise ValueError('Paint outside lash layout')
    for half in (alpha, alpha[:, ::-1]):
        if np.any(half[175:224, 1250:1720].max(axis=0) < 192):
            raise ValueError('Broken upper root')
        if not half[247:261, 1470:1610].any():
            raise ValueError('Missing lower rim')
    return int(len(y))


def install(m, png):
    slot = m.json['meshes'][0]['primitives'][5]['material']
    material = m.json['materials'][slot]
    lit = material['pbrMetallicRoughness']['baseColorTexture']
    shade = material['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']
    if '_FaceEyeline_' not in material['name'] or lit['index'] != 74 or shade['index'] != 74:
        raise ValueError('Unexpected lash material')
    material['name'] += '_HeadsetInk36'
    lit['index'] = shade['index'] = m.texture(png)
    return lit['index']


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'atlas', 'output', 'report'):
        ap.add_argument(key, type=Path)
    args = ap.parse_args()
    if digest(args.before) not in SOURCES:
        ap.error('Expected verified Headset 35')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        ap.error('Use distinct new output paths')
    with Image.open(args.atlas) as image:
        if image.format != 'PNG' or image.mode != 'RGBA' or image.size != (2048, 512):
            ap.error('Expected RGBA PNG in the Headset lash layout')
        painted = validate(np.asarray(image)[:, :, 3])
    m = Glb(args.before)
    index = install(m, args.atlas.read_bytes())
    m.save(args.output)
    check = Glb(args.output)
    if check.json != m.json or check.bin != m.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('VRM readback mismatch')
    hashes = {key: digest(getattr(args, key)) for key in ('before', 'atlas', 'output')}
    args.report.write_text(json.dumps(dict(hashes=hashes, painted=painted, texture=index), indent=2),
                           encoding='utf8')


if __name__ == '__main__':
    main()
