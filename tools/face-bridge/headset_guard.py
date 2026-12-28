"""Compare a Headset 41 candidate with its 40b parent and scan actual triangles in Blender."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np


def triangles(model, mesh, part):
    p = model.json['meshes'][mesh]['primitives'][part]
    indices = model.view(p['indices']).reshape(-1, 3)
    return model.view(p['attributes']['POSITION'])[indices]


def surfaces(model):
    bridge = model.json['meshes'][2]
    output = {}
    if 'earLocks' in bridge['extras']:
        for i in (6, 7, 8):
            output['ear'+str(i)] = triangles(model, 2, i)
        count = bridge['extras']['earLocks']['3']['parentIndices']//3
        output['earLocks'] = triangles(model, 2, 3)[count:]
    if 'templeLocks' in bridge['extras']:
        count = bridge['extras']['templeLocks']['2']['parentIndices']//3
        output['temple'] = triangles(model, 2, 2)[count:]
    for i in (3, 4):
        count = bridge['extras']['innerLocks'][str(i)]['parentIndices']//3
        t = triangles(model, 2, i)
        if i == 3 and 'earLocks' in output:
            t = t[:-len(output['earLocks'])]
        output['source'+str(i)] = t[:count]
        output['insert'+str(i)] = t[count:]
    for i in [9, 10, 11, 12, 13]:
        output['gear'+str(i)] = triangles(model, 2, i)
    output['body'] = triangles(model, 1, 0)
    for i in [28, 29, 30, 33]:
        output['cloth'+str(i)] = triangles(model, 2, i)
    face = model.json['meshes'][0]
    for name, i in [('iris', 1), ('lid', 5), ('skin', 2)]:
        p = face['primitives'][i]
        v = model.view(p['attributes']['POSITION'])
        idx = model.view(p['indices']).reshape(-1, 3)
        def pose(key):
            slot = face['extras']['targetNames'].index(key)
            return model.view(p['targets'][slot]['POSITION'])
        for percent in [0, 50, 100]:
            w = percent/100
            output[name+str(percent)] = (v+(1-w)*pose('Signature')+w*pose('SignatureClosed'))[idx]
    return output


def scan(src, dst):
    from mathutils.bvhtree import BVHTree
    with np.load(src) as data:
        surfaces_mm = {k: data[k]*1000 for k in data.files}
    trees = {}
    for name, t in surfaces_mm.items():
        trees[name] = BVHTree.FromPolygons(t.reshape(-1, 3).tolist(),
                                           np.arange(len(t)*3).reshape(-1, 3).tolist(), all_triangles=True)
    report = {}
    layers = ['source3', 'source4', 'insert3', 'insert4']
    layers.extend(k for k in ('ear6', 'ear7', 'ear8', 'earLocks') if k in trees)
    if 'temple' in trees:
        layers.append('temple')
    for name in layers:
        targets = ['gear9', 'gear10', 'gear11', 'gear12', 'gear13', 'skin0', 'body', 'cloth28', 'cloth29', 'cloth30', 'cloth33']
        if name == 'temple':
            targets.extend(['lid0', 'lid50', 'lid100', 'iris0', 'iris50', 'iris100'])
        for gear in targets:
            pairs = trees[name].overlap(trees[gear])
            if pairs:
                points = surfaces_mm[name][[a for a, b in pairs]].mean(1)
                points[:, 0] = abs(points[:, 0])
                report[name+'/'+gear] = dict(pairs=len(pairs), boundsMm=np.round(
                    [points.min(0), points.max(0)], 1).astype(float).round(1).tolist())
    for key in ['0', '50', '100']:
        for other in ['lid', 'skin']:
            report['iris/'+other+key] = dict(pairs=len(trees['iris'+key].overlap(trees[other+key])))
    dst.write_text(json.dumps(report, indent=2), encoding='utf8')


def contacts(model, blender):
    with tempfile.TemporaryDirectory() as folder:
        src, dst = Path(folder)/'surfaces.npz', Path(folder)/'contacts.json'
        np.savez(src, **surfaces(model))
        subprocess.run([str(blender), '-b', '--factory-startup', '--python-exit-code', '1', '-P',
                        str(Path(__file__).resolve()), '--', str(src), str(dst)], check=True, timeout=180)
        return json.loads(dst.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_lock(x, f, joints, weights):
    require(len(f) and len(x) and np.isfinite(x).all(), 'Missing or non-finite locks')
    require(f.min() == 0 and f.max() == len(x)-1 and len(np.unique(f)) == len(x), 'Incomplete topology')
    require(np.allclose(weights.sum(axis=1), 1) and np.all(weights >= 0)
            and np.all(joints[weights > 0] == 0), 'Detached head binding')
    t = x[f]
    area = np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])
    require(np.all(np.linalg.norm(area, axis=1) > 1e-10), 'Degenerate lock')
    edges = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    pairs, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    require(np.all(counts == 2) and len(np.unique(edges, axis=0)) == len(pairs)*2,
            'Open or reversed lock faces')
    require(np.einsum('ij,ij->i', t[:, 0], area).sum() > 0, 'Inverted locks')


def preserved(before, model, temple=False):
    a, b = before.json, model.json
    require(model.bin.startswith(before.bin), 'Original binary payload changed')
    for key, value in a.items():
        if key in ('buffers', 'meshes'):
            continue
        if key in ('accessors', 'bufferViews'):
            value_b = b[key][:len(value)]
        else:
            value_b = b[key]
        require(value_b == value, 'Unexpected change in '+key)
    require(a['meshes'][:2]+a['meshes'][3:] == b['meshes'][:2]+b['meshes'][3:],
            'Face, body or tool changed')
    head = b['extensions']['VRMC_vrm']['humanoid']['humanBones']['head']['node']
    require(b['skins'][2]['joints'][0] == head, 'Head joint changed')
    original = a['meshes'][2]['primitives']
    result = b['meshes'][2]['primitives']
    require(len(original) == len(result), 'Unexpected layer count')
    if temple:
        require(a['meshes'][2]['extras']['innerLocks'] == b['meshes'][2]['extras']['innerLocks'],
                'Inner lock metadata changed')
    meta = b['meshes'][2]['extras']['templeLocks' if temple else 'innerLocks']
    groups = (2,) if temple else (3, 4)
    for i, (base, p) in enumerate(zip(original, result)):
        if i not in groups:
            require(base == p, 'Changed equipment or hair layer '+str(i))
            continue
        require(base['material'] == p['material'] and base['mode'] == p['mode'] == 4, 'Material change')
        keys, inverse = np.unique(before.view(base['indices']).ravel(), return_inverse=True)
        n = len(keys)
        extent = meta[str(i)]
        require(extent['parentVertices'] == n and extent['parentIndices'] == inverse.size, 'Wrong parent range')
        faces = model.view(p['indices']).ravel().astype(int)
        require(np.array_equal(faces[:inverse.size], inverse.ravel()), 'Original hair topology changed')
        data = {}
        for key, idx in base['attributes'].items():
            stream = model.view(p['attributes'][key])
            require(np.array_equal(stream[:n], before.view(idx)[keys]), 'Original lock changed '+key)
            data[key] = stream[n:]
            require(np.isfinite(data[key]).all() and len(data[key]) == extent['addedVertices'], 'Invalid '+key)
        f = faces[inverse.size:].reshape(-1, 3)-n
        require(len(f) == extent['addedTriangles'], 'Missing lock triangles')
        verify_lock(data['POSITION'], f, data['JOINTS_0'], data['WEIGHTS_0'])
    return meta


def eye_row(row, gaze=False):
    # Ordered spans run from the lateral lid towards the nose, for either eye.
    spans = np.flatnonzero(np.diff(np.r_[False, row[:, 0] < 120, False])).reshape(-1, 2)
    spans = spans[(spans[:, 1]-spans[:, 0]) >= 3]
    require(len(spans) >= 4, 'Missing iris boundary or pupil')
    outer, rim, pupil, inner = spans[:4]
    offset = float(pupil.mean()-(rim[0]+inner[1])/2)
    require(abs(offset) <= 2 and pupil[1]-pupil[0] >= 15, 'Pupil off axis or clipped')
    require(pupil[0]-rim[1] > 9 and inner[0]-pupil[1] > 9, 'Missing iris interior')
    white = (row[:, 2] > 190) & (row[:, 2] >= row[:, 1]-3)
    lateral = int(white[outer[1]:rim[0]].sum())
    nasal = int(white[inner[1]:].sum())
    require(rim[1]-rim[0] >= 6 and inner[1]-inner[0] >= 6, 'Incomplete iris rim')
    require(lateral >= 4 and (gaze or nasal >= 4), 'Iris against aperture edge')
    return dict(offsetPx=offset, lateralPx=lateral, nasalPx=nasal, lowClearance=nasal < 4,
                ratio=round(nasal/lateral, 3), centerPx=float(pupil.mean()))


def read(path):
    from PIL import Image
    with Image.open(path) as im:
        return np.array(im.convert('RGB'), dtype=np.int16)


def eyes(folder):
    front = read(folder/'Axis.png')
    gaze = read(folder/'Gaze.png')
    closure = read(folder/'Closure.png')
    require(front.shape == (660, 1100, 3) and gaze.shape == (420, 1320, 3)
            and closure.shape == (630, 1320, 3), 'Unexpected QA layout')
    measurements = {}
    for name, row in [('front', front[480]), ('minus6', gaze[90, 660:]),
                      ('plus6', gaze[300, 660:]), ('baked', closure[300, 660:])]:
        scale = len(row)/1100
        pair = [eye_row(r[int(180*scale):int(495*scale)], name in ('minus6', 'plus6')) for r in (row, row[::-1])]
        if name in ('front', 'baked'):
            require(all(.60 < e['ratio'] < 1.1 for e in pair) and
                    abs(pair[0]['ratio']-pair[1]['ratio']) < .08, 'Neutral white imbalance')
        measurements[name] = pair
    for i, sign in enumerate([1, -1]):
        delta = measurements['plus6'][i]['centerPx']-measurements['minus6'][i]['centerPx']
        require(sign*delta > 25, 'Gaze failed to track')
    for y in (0, 210, 420):
        for x in (810, 1076):
            r, g, b = closure[y+75:y+121, x:x+94].transpose(2, 0, 1)
            gold = (r > 190) & (g > 145) & (g < 235) & (b < 160) & (g-b > 45)
            require(gold.sum() == 0 if y == 420 else gold.sum() > 200, 'Unexpected iris exposure during closure')
    return measurements


def orbit(folder):
    report = {}
    for yaw in (0, -45, 45, -70, 70, -90, 90, -125, 125, 180):
        a, b, c = [read(folder/f'{name}{yaw}.png') for name in ('Parent', 'Restored', 'Current')]
        require(a.shape == b.shape == c.shape == (540, 900, 3), 'Wrong orbit capture')
        error = abs(a-b).max(2)
        require(error.max() <= 1 and np.count_nonzero(error) <= 16, 'Unexpected parent drift')
        bg, fg = [np.max(abs(v-[242, 239, 233]), axis=2) < 2 for v in (a, c)]
        removed, added = int((fg & ~bg).sum()), int((bg & ~fg).sum())
        changed = int(np.count_nonzero(abs(a-c).max(2) > 2))
        require(removed <= 10 and added < 1500, 'Unexpected outline change')
        if abs(yaw) in (70, 90, 125):
            require(changed > 10000, 'Missing inner layer at yaw '+str(yaw))
        if yaw == 180:
            require(changed == 0, 'Rear ponytail drift')
        if yaw == 0:
            require(np.array_equal(b[222:315, 295:605], c[222:315, 295:605]), 'Eye drift')
        report[yaw] = dict(changed=changed, lostSilhouette=removed, gainedSilhouette=added,
                           restorePixels=int(np.count_nonzero(error)))
    return report


def main():
    from headset_inner import Glb, SOURCES, digest
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--blender', required=True)
    args = parser.parse_args()
    folder = args.directory
    report = dict(profiles={})
    for profile in ('Portable', 'Unity'):
        path = folder/profile
        parent, current = path/'Before.vrm', path/'Portrait.vrm'
        require(digest(parent) in SOURCES, 'Expected verified Headset 40b')
        model = Glb(current)
        parts = preserved(Glb(parent), model)
        hits = contacts(model, args.blender)
        require(not any(k.startswith('insert') for k in hits), 'New lock collision '+str(hits))
        report['profiles'][profile] = dict(parent=digest(parent), current=digest(current),
                                           locks=parts, inheritedContacts=hits)
    report['eyes'] = eyes(folder)
    report['orbit'] = orbit(folder/'Orbit')
    report['warnings'] = [name+' near nasal edge' for name, pair in report['eyes'].items()
                          if any(m['lowClearance'] for m in pair)]
    report['status'] = 'passed with inherited contacts'
    with (folder/'Guard.json').open('x', encoding='utf8') as f:
        json.dump(report, f, indent=2)
    print(report['status'])


if __name__ == '__main__':
    if 'bpy' in sys.modules and '--' in sys.argv:
        scan(*map(Path, sys.argv[sys.argv.index('--')+1:]))
    else:
        main()
