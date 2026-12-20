"""Regression checks for the Headset ink pass and its standard review renders."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image

from fit_reference import Glb, find_face
from search_fit import render, verify_orientation


def check_occlusion(result, review):
    profile = json.loads(review.read_text(encoding='utf-8'))
    views = {key: profile['views'][key] for key in ('front', 'closed', 'gazeclose', 'wink')}
    model = Glb(result)
    part, _, materials = find_face(model)
    mesh, = [m for m in model.json['meshes'] if part in m['primitives']]
    iris, = [p for p in mesh['primitives'] if model.json['materials'][p['material']] is materials['EyeIris_']]
    mesh['primitives'].remove(iris)
    with tempfile.TemporaryDirectory() as tmp:
        control = Path(tmp)/'without-iris.vrm'
        model.save(control)
        render(profile, control.parent, 'control', [control], views, stdout=sys.stderr)
        counts = {}
        for view in views:
            def pixels(path):
                with Image.open(str(path)+'.'+view+'.png') as image:
                    return np.asarray(image.convert('RGB'))
            changed = (pixels(result) != pixels(control)).any(axis=2)
            counts[view] = int(changed.sum())
            if view == 'wink' and changed[:, 325:].any():
                raise ValueError('Iris visible on closed side of WinkLeft')
    if not counts['front'] > counts['wink'] > 0 or counts['closed'] or counts['gazeclose']:
        raise ValueError('Unexpected iris visibility ' + str(counts))
    return counts


def measure(path, view):
    with Image.open(str(path)+'.'+view+'.png') as image:
        if image.size != (660, 648):
            raise ValueError('Expected Headset review resolution')
        rgb = np.asarray(image.convert('RGB'), dtype=float)
    eyes = []
    for x in [193, 325]:
        r, g, b = rgb[370:410, x:x+82].transpose(2, 0, 1)
        # Peach creases are redder than amber even when both have high red-blue contrast.
        amber = (r-b > 65) & (r > 170) & (g > 125) & (g-b > r-g)
        columns = np.where(amber)[1]
        eyes.append(dict(count=len(columns), center_x=round(x+float(columns.mean()), 2) if len(columns) else None))
    return eyes


def check(source, result):
    old, new = Glb(source), Glb(result)
    a, b = old.json, new.json
    for key in ['nodes', 'meshes', 'skins', 'extensions']:
        if a[key] != b[key]:
            raise ValueError('Changed ' + key)
    for key in ['images', 'textures']:
        if len(b[key]) != len(a[key])+2 or a[key] != b[key][:-2]:
            raise ValueError('Unexpected ' + key)
    part, ids, mats = find_face(new)
    for offset, tag in [(-2, 'EyeIris_'), (-1, 'FaceEyeline_')]:
        mat = mats[tag]
        index = len(b['textures']) + offset
        if (mat['pbrMetallicRoughness']['baseColorTexture']['index'] != index or
                mat['extensions']['VRMC_materials_mtoon']['shadeMultiplyTexture']['index'] != index):
            raise ValueError('Missing ink binding for ' + tag)
    positions = {item['POSITION'] for item in [part['attributes'], *part['targets']]}
    for i in range(len(a['accessors'])):
        before, after = old.view(i), new.view(i)
        if i in positions:
            before, after = before[ids['EyeIris_']], after[ids['EyeIris_']]
        if not np.array_equal(before, after):
            raise ValueError(f'Unexpected edit to accessor {i}')
    if not verify_orientation(old, new):
        raise ValueError('Face triangle flipped')
    views = {k: measure(result, k) for k in ['front', 'left', 'right', 'half', 'closed', 'wink']}
    for i in range(2):
        if not views['front'][i]['count'] > views['half'][i]['count'] > views['closed'][i]['count'] == 0:
            raise ValueError('Blink coverage failed')
        if views['right'][i]['center_x'] - views['left'][i]['center_x'] < 5:
            raise ValueError('Gaze movement failed')
    if sum(eye['count'] > 0 for eye in views['wink']) != 1:
        raise ValueError('Wink coverage failed')
    return dict(sha256=hashlib.sha256(result.read_bytes()).hexdigest(),
                expressions=sum(map(len, b['extensions']['VRMC_vrm']['expressions'].values())),
                morph_endpoints=len(part['targets']), amber_pixels=views)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('result', type=Path)
    parser.add_argument('--occlusion', type=Path, help='Headset review JSON for an iris-free control render')
    args = parser.parse_args()
    report = check(args.source, args.result)
    if args.occlusion:
        report['iris_visible_pixels'] = check_occlusion(args.result, args.occlusion)
    print(json.dumps(report, indent=2))
