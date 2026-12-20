"""Render, measure, fit and re-render a source-calibrated VRM 1.0 study."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

from fit_reference import Glb, find_face, measure, parameters, transform


def render(profile, folder, label, models, views, *, stdout=None):
    cfg = folder / (label + '.json')
    cfg.write_text(json.dumps(dict(size=profile['size'], focus=profile['focus'], views=views)), encoding='utf-8')
    subprocess.run(['node', str(Path(__file__).parent/'render'/'render.mjs'), str(cfg),
                    *[str(path) for path in models]], check=True, timeout=300, stdout=stdout)


def verify(original, fitted):
    a, b = original.json, fitted.json
    for key in ['nodes', 'skins', 'meshes', 'extensions', 'images', 'textures']:
        if a[key] != b[key]:
            raise ValueError('Incompatible ' + key)
    return verify_orientation(original, fitted)


def verify_orientation(original, fitted):
    part, _, _ = find_face(original)
    mesh, = [m for m in original.json['meshes'] if part in m['primitives']]
    tris = np.concatenate([original.view(p['indices']).reshape(-1, 3) for p in mesh['primitives']])

    def cross(g, target):
        pts = g.view(part['attributes']['POSITION']).astype(float)
        if target is not None:
            pts += g.view(target['POSITION'])
        if not np.isfinite(pts).all():
            raise ValueError('Non-finite geometry')
        x, y, z = pts[tris].transpose(1, 0, 2)
        return np.cross(y-x, z-x)

    for target in [None] + part['targets']:
        old, new = cross(original, target), cross(fitted, target)
        if np.any((np.linalg.norm(old, axis=1) > 1e-9) & ((old*new).sum(axis=1) <= 0)):
            return False
    return True


def score(target, current):
    # Absolute feature errors in pixels. Jaw and skin are not part of this score.
    errors = []
    for a, b in zip(target['eyes'], current['eyes']):
        errors.extend(abs(a[k]-b[k]) for k in ['arch', 'thickness', 'medial', 'opening', 'floor', 'iris'])
    errors.extend(abs(target[k]-current[k]) for k in ['lip_width', 'lip_y'])
    return float(np.mean(errors))


def adjust(p, target, observed):
    residual = parameters(target, observed)
    q = p.copy()
    for key, lo, hi in [('arch', -3, 7), ('floor', -3, 6), ('corner', -3, 6), ('lip_lift', -4, 4)]:
        q[key] = float(np.clip(p[key]+.5*residual[key], lo, hi))
    for key, lo, hi in [('iris', .92, 1.15), ('line', .85, 1.35), ('lip_width', .87, 1.14)]:
        q[key] = float(np.clip(p[key]*(.5+.5*residual[key]), lo, hi))
    return q


def search(source, reference, profile_file, out):
    profile = json.loads(profile_file.read_text(encoding='utf-8'))
    view = profile['camera']
    if not (0 < view[4] and all(0 < v <= 4096 for v in profile['size'])):
        raise ValueError('Invalid camera or canvas')
    out.mkdir(parents=True, exist_ok=False)
    original = Glb(source)
    find_face(original)
    base = out/'baseline.vrm'
    shutil.copyfile(source, base)
    target = measure(reference, profile['reference'])
    render(profile, out, 'calibration', [base], {'match': view})

    def capture(path):
        return measure(str(path)+'.match.png', profile['render'])

    current = capture(base)
    initial = parameters(target, current)
    reports = {'baseline': dict(score=score(target, current), measured=current)}
    best = base
    lowest = reports['baseline']['score']
    best_params = initial
    best_observed = current
    for iteration in range(2):
        if iteration == 0:
            options = [initial, dict(initial, corner=0., arch=initial['arch']*.8),
                       dict(initial, arch=initial['arch']*.65, floor=initial['floor']*.8)]
        else:
            feedback = adjust(best_params, target, best_observed)
            options = [feedback, dict(best_params, line=feedback['line'], iris=feedback['iris'])]
        candidates = []
        for i, settings in enumerate(options):
            name = f'fit-{iteration}-{i}'
            path = out/(name+'.vrm')
            model = Glb(base)
            details = transform(model, settings, profile.get('temple_clearance', False), view[4])
            if not verify(original, model):
                reports[name] = dict(rejected='Face triangle orientation changed')
                continue
            model.save(path)
            candidates.append(path)
            reports[name] = dict(parameters=settings, **details)
        if not candidates:
            break
        render(profile, out, f'round-{iteration}', candidates, {'match': view})
        for path in candidates:
            try:
                observed = capture(path)
            except ValueError as exc:
                reports[path.stem]['rejected'] = str(exc)
                continue
            value = score(target, observed)
            reports[path.stem].update(measured=observed, score=value)
            if value < lowest:
                best, lowest, best_observed = path, value, observed
                best_params = reports[path.stem]['parameters']
    manifest = dict(target=target, trials=reports, best=best.stem,
                    hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in [source, reference, profile_file, best]})
    (out/'scores.json').write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding='utf-8')
    if best == base:
        print('No improvement. Retain the source.')
        return
    output = out/'candidate.vrm'
    shutil.copyfile(best, output)
    if not verify(original, Glb(output)):
        raise ValueError('Reopened candidate failed verification')
    render(profile, out, 'review', [output], {'match': view, **profile.get('review', {})})
    if Path(str(output)+'.match.png').read_bytes() != Path(str(best)+'.match.png').read_bytes():
        raise ValueError('Reopened render differs')
    print('Selected', best.stem, 'mean absolute pixel error', reports['baseline']['score'], '->', lowest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ['source', 'reference', 'profile', 'out']:
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    search(args.source, args.reference, args.profile, args.out)
