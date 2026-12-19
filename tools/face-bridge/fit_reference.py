"""Fit a VRoid VRM 1.0 face to aligned reference and baseline crops.

Run with a reviewed ROI profile. Input images are sampled only. All edits are 3D vertex,
morph, UV and material changes on an independent copy of the model.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine-handoff'))
from merge_face import Glb


def region(image, box):
    x, y, right, bottom = box
    if not (0 <= x < right <= image.shape[1] and 0 <= y < bottom <= image.shape[0]):
        raise ValueError('Invalid crop bounds')
    return image[y:bottom, x:right]


def eye_profile(rgb, left):
    # Map both eyes from nose to temple. Ignore isolated hairs and the lower rim.
    if left:
        rgb = rgb[:, ::-1]
    h, w = rgb.shape[:2]
    r, g, b = rgb.transpose(2, 0, 1)
    ink = (r < 154) & (g < 89) & (b < 115)
    gold = (r > 170) & (r-b > 57) & (g > 117)
    gold[:h//3] = False
    columns = np.where(gold.sum(0) >= h*.12)[0]
    if len(columns) < 4:
        raise ValueError('Cannot isolate amber iris. Review the eye box or color mask.')
    points = []
    for x in range(w):
        starts = np.where(np.convolve(ink[:, x], np.ones(3), mode='valid') == 3)[0]
        if not len(starts) or starts[0] > h*.6:
            continue
        y = int(starts[0])
        thickness = ink[y:y+round(.33*h), x].sum()
        points.append((x/(w-1), y, thickness))
    if len(points) < w*.5:
        raise ValueError('Insufficient upper lash evidence')
    t, y, widths = np.asarray(points).T
    def arc(p, u):
        return p[0] + p[1]*u - p[2]*4*u*(1-u)
    fit = least_squares(lambda p: arc(p, t)-y, [h*.3, -h*.18, h*.1], loss='soft_l1').x
    central = (t > .18) & (t < .82)
    top = arc(fit, .5)
    floor = np.quantile(np.where(gold)[0], .98)
    return dict(arch=float(fit[2]), slope=float(fit[1]),
                thickness=float(np.quantile(widths[central], .32)),
                iris=float(np.ptp(columns)+1), opening=float(floor-top),
                medial=float(arc(fit, .03)-top))


def measure(path, boxes):
    rgb = np.asarray(Image.open(path).convert('RGB'), dtype=float)
    eyes = []
    for i, box in enumerate(boxes['eyes']):
        crop = region(rgb, box)
        metrics = eye_profile(crop, i == 0)
        r, g, b = crop.transpose(2, 0, 1)
        metrics['floor'] = box[1] + float(np.quantile(np.where((r > 170) & (r-b > 57) & (g > 117))[0], .98))
        eyes.append(metrics)
    lip = region(rgb, boxes['lip'])
    r, g, b = lip.transpose(2, 0, 1)
    y, x = np.where((r-g > 42) & (g < 185))
    if len(x) < 5:
        raise ValueError('Missing lip pixels')
    return dict(eyes=eyes, lip_width=int(np.ptp(x)+1), lip_y=float(np.mean(y)+boxes['lip'][1]),
                skin=np.median(region(rgb, boxes['skin']), axis=(0, 1)).tolist(),
                jaw_width=float(np.ptp(np.array(boxes['jaw'])[:, 0])), chin_y=boxes['chin'][1])


def parameters(target, current):
    def eye(key):
        return np.array([i[key] for i in target['eyes']]), np.array([i[key] for i in current['eyes']])
    def ratio(key):
        a, b = eye(key)
        return float(np.median(a / np.maximum(1, b)))
    def delta(key):
        a, b = eye(key)
        return float(np.median(a-b))
    clamp = np.clip
    near = np.argmax([p['iris'] for p in target['eyes']])
    arch = .6*delta('arch') + .4*(target['eyes'][near]['arch']-current['eyes'][near]['arch'])
    return dict(arch=clamp(arch, -3, 7),
                drop=clamp(delta('medial'), 0, 3),
                floor=clamp(-delta('floor'), -3, 6),
                line=clamp(1+.68*(ratio('thickness')-1), .85, 1.35),
                iris=clamp(ratio('iris'), .92, 1.12),
                corner=clamp(delta('slope'), -3, 6),
                lip_width=clamp(target['lip_width']/current['lip_width'], .87, 1.14),
                lip_lift=clamp(current['lip_y']-target['lip_y'], -4, 4),
                jaw=clamp(target['jaw_width']/current['jaw_width'], .93, 1.06),
                chin=float(clamp(target['chin_y']-current['chin_y'], -4, 4)),
                tone=clamp((np.array(target['skin'])/np.maximum(current['skin'], 1))**2.2, .85, 1).tolist())


def find_face(glb):
    doc = glb.json
    if 'VRMC_vrm' not in doc['extensions']:
        raise ValueError('Expected a VRM 1.0 export')
    face, = [mesh for mesh in doc['meshes'] if 'Fcl_EYE_Close' in mesh.get('extras', {}).get('targetNames', [])]
    items = face['primitives']
    if any(p['attributes'] != items[0]['attributes'] or p['targets'] != items[0]['targets'] for p in items):
        raise ValueError('Expected merged face buffers')
    ids, materials = {}, {}
    for tag in ('Face_', 'FaceEyeline_', 'EyeIris_', 'FaceMouth_', 'EyeWhite_'):
        part, = [p for p in items if ('_'+tag) in doc['materials'][p['material']]['name']]
        ids[tag] = np.unique(glb.view(part['indices']))
        materials[tag] = doc['materials'][part['material']]
    return items[0], ids, materials


def smooth(v):
    v = np.clip(v, 0, 1)
    return v*v*(3-2*v)


def transform(glb, param, clearance, scale=1590):
    part, ids, mats = find_face(glb)
    attr = part['attributes']
    xyz = glb.view(attr['POSITION']).astype(float)
    uv = glb.view(attr['TEXCOORD_0']).copy()
    iris = ids['EyeIris_']
    liner = ids['FaceEyeline_']
    ref = xyz[iris]
    cx, cy, cz = np.median(np.abs(ref), axis=0)
    unit = cx / .044
    if not .65 < unit < 1.5 or not cz > 0:
        raise ValueError('Unsupported face axes or scale')
    px = 1 / scale
    mx = np.abs(xyz[:, 0])
    y = xyz[:, 1]
    z = xyz[:, 2]
    front = smooth((z-.006*unit)/(.028*unit))
    eye = smooth((mx/unit-.006)/.016) * smooth((.089-mx/unit)/.018)
    eye *= smooth((.038-np.abs(y-cy)/unit)/.019) * front
    eye[iris] = 0
    mouth = smooth((.037-mx/unit)/.020) * smooth((.029-np.abs((y-cy)/unit+.053))/.018) * front
    mouth[ids['FaceMouth_']] = 1
    jaw = np.exp(-(((y-cy)/unit+.070)/.026)**2) * smooth((mx/unit-.016)/.030) * front
    chin = smooth(((cy-y)/unit-.071)/.018) * front
    # Use fixed attachment weights across all morphs. Evaluate the bend on posed points.
    def warp(points):
        out = points.copy()
        x, h, _ = points.T
        u = (np.abs(x)-cx)/(.028*unit)
        arch = np.maximum(0, 1-u*u)**1.4
        inner = np.exp(-((u+.82)/.26)**2)
        v = (h-cy)/unit
        upper = smooth((v+.006)/.010)
        lift = param['floor'] + .25*param['arch'] + smooth((u-.35)/.36)*param['arch']*.3
        out[:, 1] += eye * (upper * (param['arch']*arch - param['drop']*inner)*px +
                            (1-upper)*lift*px)
        outer = smooth((u-.25)/.45)
        bend = np.clip((.007-v)/.019, 0, 1)
        out[:, 0] -= np.sign(x)*eye*outer*bend*param['corner']*px*.67
        out[:, 1] -= eye*outer*upper*param['corner']*.44*px
        out[:, 0] += x * (jaw*(param['jaw']-1) + mouth*(param['lip_width']-1))
        out[:, 1] += px*(mouth*param['lip_lift'] - chin*param['chin'])
        out[iris, 0] += (x[iris]-np.sign(x[iris])*cx)*(param['iris']-1)
        out[iris, 1] += .45*(h[iris]-cy)*(param['iris']-1) + px*param['floor']*1.35
        return out
    new = warp(xyz)
    # Change the UV sampling of the native lash ribbon while keeping its lid edge attached.
    v = uv[liner, 1]
    uv[liner, 1] = np.where(v < .436, .436 + (v-.436)/param['line'], v)
    # Concentrate the expansion near each pupil, keeping the outer ink rim in place.
    u = uv[iris, 0]
    offset = u - np.where(u < .5, .26, .74)
    uv[iris, 0] -= offset*np.exp(-(offset/.046)**2)*(param['iris']-1)*1.5
    glb.write(attr['TEXCOORD_0'], uv)
    for target in part['targets']:
        a = target['POSITION']
        old = glb.view(a).astype(float)
        glb.write(a, warp(xyz+old)-new)
    glb.write(attr['POSITION'], new)
    toon = mats['Face_']['extensions']['VRMC_materials_mtoon']
    if 'outlineWidthFactor' in toon:
        toon['outlineWidthFactor'] *= .85
    for key, rgb in [('Face_', param['tone']), ('FaceEyeline_', [.65, .57, .62]),
                     ('EyeIris_', [1, .93, .85])]:
        mat = mats[key]['pbrMetallicRoughness']
        value = mat.get('baseColorFactor', [1]*4)
        mat['baseColorFactor'] = [float(a*b) for a,b in zip(value, rgb)] + [value[3]]
    if clearance:
        for mesh in glb.json['meshes']:
            for p in mesh['primitives']:
                name = glb.json['materials'][p['material']]['name']
                if name not in ('FaceBridge_01_Fringe_Silk','FaceBridge_02_Hairline_Details', 'FaceBridge_03_Temple_Curls'):
                    continue
                index = p['attributes']['POSITION']
                sel = np.unique(glb.view(p['indices']))
                data = glb.view(index).copy()
                x, h, d = data[sel].T
                amount = smooth((d/unit-.035)/.033)*np.exp(-(((h-cy)/unit)/.054)**2)
                data[sel, 0] += np.sign(x)*amount*.014*unit*smooth((np.abs(x)/unit-.034)/.025)
                data[sel, 1] += amount*.003*unit*smooth((h-cy)/unit/.01)*smooth((np.abs(x)/unit-.025)/.025)
                glb.write(index, data)
    return dict(vertices=len(xyz), morphs=len(part['targets']), max_delta_mm=float(
        np.linalg.norm(new-xyz, axis=1).max()*1000))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('model', 'reference', 'baseline', 'profile', 'output'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.output.suffix != '.vrm' or args.output.exists() or args.output.with_suffix('.json').exists():
        parser.error('Use a fresh .vrm and report path')
    profile = json.loads(args.profile.read_text(encoding='utf-8'))
    target = measure(args.reference, profile['reference'])
    current = measure(args.baseline, profile['render'])
    param = parameters(target, current)
    model = Glb(args.model)
    report = transform(model, param, profile.get('temple_clearance', False), profile['camera'][4])
    report.update(target=target, baseline=current, parameters=param,
                  hashes={k: hashlib.sha256(v.read_bytes()).hexdigest()
                          for k, v in vars(args).items() if k != 'output'})
    encoded = json.dumps(report, indent=2, allow_nan=False)
    model.save(args.output)
    args.output.with_suffix('.json').write_text(encoded, encoding='utf-8')
    print(json.dumps(param))


if __name__ == '__main__':
    main()
