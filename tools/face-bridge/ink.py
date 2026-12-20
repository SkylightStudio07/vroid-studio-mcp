"""Bake reference-calibrated ink into a separate VRM 1.0 using the Headset UV layout."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from fit_reference import Glb, find_face, smooth
from search_fit import verify

RENDER = Path(__file__).resolve().parent / 'render'


def calibrate(profile, reference):
    with Image.open(reference) as image:
        if list(image.size) != profile['size']:
            raise ValueError('Expected the aligned crop at the profile resolution')
        rgb = np.asarray(image.convert('RGB'))
    iris = profile['iris'].copy()
    for key in ('honey', 'sand', 'rim', 'plum', 'ink'):
        x, y = profile['samples'][key]
        if not (1 <= x < image.width-1 and 1 <= y < image.height-1):
            raise ValueError('Invalid sample for ' + key)
        value = np.median(rgb[y-1:y+2, x-1:x+2], axis=(0, 1))
        if key in ('honey', 'sand'):
            if value[0]-value[2] < 40 or value[1] < 110:
                raise ValueError('Expected amber iris at ' + key)
            value *= .94
        elif value.max() > 135:
            raise ValueError('Expected a dark sample at ' + key)
        iris[key] = value.round().tolist()
    for key in ('radius', 'pupilHeight', 'pupilWidth', 'pupilY', 'ringWidth', 'glint'):
        if not 0 < iris[key] <= 1:
            raise ValueError('Invalid iris parameter ' + key)
    return iris


def shape(model, profile, *, frame=None):
    part, ids, mats = find_face(model)
    attr = part['attributes']
    uv = model.view(attr['TEXCOORD_0']).copy()
    center = np.median(np.abs(model.view(attr['POSITION'])[ids['EyeIris_']]), axis=0)
    if frame is None and not np.allclose(center, [.044, 1.499, .054], atol=.004):
        raise ValueError('Expected Headset face scale and coordinates')
    for tag, bounds in [('FaceEyeline_', [.086, .093, .914, .615]),
                        ('EyeIris_', [.134, .211, .866, .816])]:
        shell = uv[ids[tag]]
        if frame is None and not np.allclose(np.r_[shell.min(0), shell.max(0)], bounds, atol=.006):
            raise ValueError('Unsupported UV layout for ' + tag)
        if mats[tag].get('alphaMode') != 'BLEND':
            raise ValueError('Expected transparent ' + tag)

    idx = ids['FaceEyeline_']
    u, v = uv[idx].T
    outer = smooth((np.abs(u-.5)-.34)/.06) * smooth((.48-v)/.13)
    original = model.view(attr['POSITION']).copy()
    origin, scale = (0., 1.) if frame is None else frame
    pos = (original-origin)/scale
    # The outer wing rotates down towards the lower lash. Keep the lid seam fixed.
    wing = np.zeros(len(pos))
    wing[idx] = outer
    fold = np.zeros(len(pos))
    fold[idx] = smooth((.214-v)/.12) * smooth((.35-np.abs(u-.5))/.06)
    if frame is not None and v.min() < .06:
        fold[idx] = smooth((.17-v)/.14) * smooth((.35-np.abs(u-.5))/.06)
    # Widen the existing lower ribbon below its attachment, including the lash tip.
    lower = np.zeros(len(pos))
    lateral_uv = np.abs(u-.5)
    hem = smooth((v-.483)/.056) * smooth((.373-lateral_uv)/.02)
    lower[idx] = hem * (1.35*smooth((lateral_uv-.07)/.08)
                         + 4.1*smooth((u-.74)/.06))
    attached = smooth((pos[:, 2]-.02)/.016)
    attached[ids['EyeIris_']] = 0

    def offset(points):
        x, y, _ = points.T
        lateral = np.abs(x)
        low = smooth((1.501-y)/.011) * smooth((y-1.467)/.016)
        corner = np.exp(-((lateral-.061)/.008)**2)
        bridge = np.exp(-((lateral-.023)/.009)**2) * np.exp(-((y-1.5)/.009)**2)
        shift = np.zeros_like(points)
        shift[:, 1] = -.001 * (wing*profile['wingDropMm'] + attached*(
            low*corner*profile['lowerDropMm'] + bridge*profile['medialDropMm']))
        # Keep the crease attached to the same skinned ribbon, behind the bangs.
        shift[:, 1] += .001*fold*profile['foldLiftMm']
        # The higher crease follows the orbital ridge more than the blinking lid.
        shift[:, 1] += fold*.48*np.maximum(0, pos[:, 1]-y)
        shift[:, 2] += .00025*fold*profile['foldLiftMm']
        shift[:, 1] -= .001*lower
        shift[:, 2] += .00066*lower
        shoulder = np.exp(-((lateral-.067)/.007)**2-((y-1.498)/.004)**2)
        shift[:, 0] = -.001*np.sign(x)*attached*shoulder*profile['angularMm']
        return shift

    rest = offset(pos)
    face, = [mesh for mesh in model.json['meshes'] if part in mesh['primitives']]
    names = face['extras']['targetNames']
    for name, target in zip(names, part['targets'], strict=True):
        key = target['POSITION']
        delta = model.view(key).copy()/scale
        if name in ('Fcl_EYE_Close', 'Fcl_EYE_Close_L', 'Fcl_EYE_Close_R'):
            # Cover the inner iris rim on a sideways glance with the lids fully shut.
            px, py, _ = pos.T
            lid = attached*np.exp(-((np.abs(px)-.027)/.006)**2-((py-1.496)/.013)**2)
            if name.endswith(('_R', '_L')):
                lid *= px > 0 if name.endswith('_L') else px < 0
            delta[:, 1] -= .00165*lid*np.tanh((py-1.495)/.004)
            if frame is not None and v.min() < .06:
                seal = attached*np.exp(-((np.abs(px)-.045)/.023)**4-((py-1.496)/.018)**4)
                if name.endswith(('_R', '_L')):
                    seal *= px > 0 if name.endswith('_L') else px < 0
                delta[:, 2] += .0012*seal
        delta += offset(pos + delta)-rest
        posed = delta*scale
        posed[ids['EyeIris_']] = model.view(key)[ids['EyeIris_']]
        model.write(key, posed)
    model.write(attr['POSITION'], original+rest*scale)
    return mats


def bind(model, mats, profile, folder):
    for name, tag in [('iris', 'EyeIris_'), ('liner', 'FaceEyeline_')]:
        mat = mats[tag]
        pbr = mat['pbrMetallicRoughness']
        toon = mat['extensions']['VRMC_materials_mtoon']
        index = model.texture((folder / (name+'.png')).read_bytes())
        pbr['baseColorTexture']['index'] = toon['shadeMultiplyTexture']['index'] = index
        pbr['baseColorFactor'] = [1, 1, 1, 1]
        toon.update(shadeColorFactor=[1, 1, 1], matcapFactor=[0, 0, 0], parametricRimColorFactor=[0, 0, 0])

    def contour(mat, width, rgb):
        toon = mat['extensions']['VRMC_materials_mtoon']
        color = ((np.array(rgb)/255+.055)/1.055)**2.4
        toon.update(outlineWidthMode='worldCoordinates', outlineWidthFactor=width*.001,
                    outlineColorFactor=color.tolist(), outlineLightingMixFactor=0)

    contour(mats['Face_'], profile['faceOutlineMm'], [74, 28, 32])
    skin = mats['Face_']['pbrMetallicRoughness']
    skin['baseColorFactor'] = [1, .975, .902, 1]
    for mat in model.json['materials']:
        if mat['name'].startswith(tuple(f'FaceBridge_{i:02}_' for i in range(1, 7))):
            contour(mat, profile['hairOutlineMm'], [87, 46, 42])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--profile', type=Path, default=RENDER/'headset-ink.json')
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != '.vrm':
        parser.error('Choose a new .vrm path')
    profile = json.loads(args.profile.read_text(encoding='utf-8'))
    for key in ('wingDropMm', 'lowerDropMm', 'medialDropMm', 'hairOutlineMm', 'faceOutlineMm',
                'angularMm'):
        if not 0 <= profile[key] <= 3:
            parser.error('Expected 0 to 3 mm for ' + key)
    if not 0 <= profile['foldLiftMm'] <= 8:
        parser.error('Expected 0 to 8 mm for foldLiftMm')
    iris = calibrate(profile, args.reference)
    model = Glb(args.source)
    mats = shape(model, profile)
    if not verify(Glb(args.source), model):
        raise ValueError('Wing deformation flips a face triangle')
    with tempfile.TemporaryDirectory() as folder:
        palette = Path(folder)/'palette.json'
        palette.write_text(json.dumps({'iris': iris}), encoding='utf-8')
        subprocess.run(['node', str(RENDER/'bake.mjs'), folder, str(palette)], check=True, timeout=90)
        bind(model, mats, profile, Path(folder))
        temp = Path(folder)/'ink.vrm'
        model.save(temp)
        with args.output.open('xb') as f:
            f.write(temp.read_bytes())


if __name__ == '__main__':
    main()
