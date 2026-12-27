"""Attach the neutral Headset 39 iris bake to a verified Headset 38 VRM."""

import argparse
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from headset_deck import Glb, digest

SOURCES = {'c2069701ed0bf7fd898b58ddb276047cc0a397df8e943c22ecf12d7b4c9b8d3b',
           'c913452ae010a1584c688b9967966d8bea0148b352a75083f82ba3f1224b51d5'}


def decode(data):
    with Image.open(BytesIO(data)) as img:
        if img.format != 'PNG' or img.mode != 'RGBA' or img.size != (2048, 1024):
            raise ValueError('Expected paired 2048 x 1024 RGBA iris atlas')
        return np.asarray(img)


def validate(original, baked):
    if not np.array_equal(original[:, :, 3], baked[:, :, 3]):
        raise ValueError('Changed iris coverage')
    for center in (518, 1530):
        rgb = baked[:, center-160:center+160, :3]
        if rgb[610:660, 90:230, 1].mean() < 165:
            raise ValueError('Missing lower gold')
        if rgb[465:525, 125:195, 0].mean() > 110:
            raise ValueError('Missing dark pupil')
        if rgb[500:600, :12, 1].mean() > 85 or rgb[500:600, -12:, 1].mean() > 85:
            raise ValueError('Missing dark rim')


def install(model, data):
    doc = model.json
    mat = doc['materials'][1]
    lit = mat['pbrMetallicRoughness']['baseColorTexture']
    shade = mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']
    if '_EyeIris_00_EYE' not in mat['name'] or lit['index'] != 68 or shade['index'] != 68:
        raise ValueError('Unexpected Headset iris')
    view = doc['bufferViews'][doc['images'][doc['textures'][68]['source']]['bufferView']]
    i = view['byteOffset']
    validate(decode(model.bin[i:i+view['byteLength']]), decode(data))
    mat['name'] += '_HeadsetGold39'
    lit['index'] = shade['index'] = model.texture(data)
    return lit['index']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'atlas', 'output', 'report'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if digest(args.before) not in SOURCES:
        parser.error('Expected verified Headset 38')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        parser.error('Use distinct new output paths')
    model = Glb(args.before)
    index = install(model, args.atlas.read_bytes())
    model.save(args.output)
    check = Glb(args.output)
    if model.json != check.json or model.bin != check.bin or not check.bin.startswith(Glb(args.before).bin):
        raise ValueError('Unexpected VRM readback')
    hashes = {key: digest(getattr(args, key)) for key in ('before', 'atlas', 'output')}
    args.report.write_text(json.dumps(dict(hashes=hashes, texture=index, alphaUnchanged=True),
                                     indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
