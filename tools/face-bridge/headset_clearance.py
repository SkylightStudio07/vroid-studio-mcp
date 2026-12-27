"""Replay viewer skinning and measure ponytail intersections with accessory triangles."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

GROUPS = {'headset': (9, 10, 11, 12), 'tail': (20, 21), 'sleeves': range(22, 28),
          'jacket': range(28, 36), 'belt': range(36, 45), 'tools': range(45, 51)}


def collect(m, parts):
    streams = {key: [] for key in ('POSITION', 'JOINTS_0', 'WEIGHTS_0')}
    triangles, labels = [], []
    offset = 0
    for i in parts:
        p = m.json['meshes'][2]['primitives'][i]
        indices, inverse = np.unique(m.view(p['indices']).ravel(), return_inverse=True)
        for key, rows in streams.items():
            rows.append(m.view(p['attributes'][key])[indices])
        triangles.append(inverse.reshape(-1, 3) + offset)
        labels.extend([i] * (inverse.size // 3))
        offset += len(indices)
    return dict(x=np.vstack(streams['POSITION']), joints=np.vstack(streams['JOINTS_0']),
                weights=np.vstack(streams['WEIGHTS_0']), faces=np.vstack(triangles), labels=labels)


def scan(folder, report):
    from mathutils.bvhtree import BVHTree

    def tree(part, matrices):
        v = part['x']
        x = np.zeros_like(v)
        for j, w in zip(part['joints'].T, part['weights'].T):
            hit = w > 0
            mat = matrices[j[hit]]
            x[hit] += w[hit, None] * (np.einsum('ij,ijk->ik', v[hit], mat[:, :3, :3]) + mat[:, 3, :3])
        return BVHTree.FromPolygons(x.tolist(), part['faces'], all_triangles=True)

    meshes = {}
    for k in ['hair', *GROUPS]:
        with np.load(folder / (k + '.npz')) as data:
            meshes[k] = dict(data)
        meshes[k]['faces'] = meshes[k]['faces'].tolist()
    frames = []
    for frame in json.loads((folder / 'motion.json').read_bytes())['frames']:
        matrices = np.asarray(frame['matrices']).reshape(-1, 4, 4)
        hair = tree(meshes['hair'], matrices)
        hits = {}
        for key in GROUPS:
            pairs = hair.overlap(tree(meshes[key], matrices))
            for a, b in pairs:
                label = f"{key}.{meshes[key]['labels'][b]}/hair.{meshes['hair']['labels'][a]}"
                hits.setdefault(label, set()).add(a)
        frames.append(dict(step=frame['step'], contacts={k: len(v) for k, v in hits.items()}))
    summary = {k: sum(any(n.startswith(k+'.') for n in f['contacts']) for f in frames) for k in GROUPS}
    report.write_text(json.dumps(dict(contactFrames=summary, frames=frames), indent=2), encoding='utf8')
    print(summary)


def main():
    from fit_reference import Glb
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model', type=Path)
    ap.add_argument('report', type=Path)
    ap.add_argument('--blender', default='blender')
    args = ap.parse_args()
    if args.report.exists():
        ap.error('Choose a new report path')
    model = Glb(args.model)
    script = Path(__file__).with_name('render') / 'sample-headset-flow.mjs'
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        motion = folder / 'motion.json'
        subprocess.run(['node', str(script), str(args.model), str(motion)], check=True, creationflags=flags)
        doc = model.json
        bones = doc['skins'][next(n['skin'] for n in doc['nodes'] if n.get('mesh') == 2)]['joints']
        if json.loads(motion.read_bytes())['bones'] != [doc['nodes'][i]['name'] for i in bones]:
            raise ValueError('Unexpected skin joint order')
        for k, ids in dict(hair=range(14, 20), **GROUPS).items():
            np.savez(folder / (k + '.npz'), **collect(model, ids))
        subprocess.run([args.blender, '--background', '--factory-startup', '--disable-autoexec',
                        '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
                        '--', tmp, str(args.report.resolve())], check=True, creationflags=flags)


if __name__ == '__main__':
    if 'bpy' in sys.modules and '--' in sys.argv:
        scan(*map(Path, sys.argv[sys.argv.index('--')+1:]))
    else:
        main()
