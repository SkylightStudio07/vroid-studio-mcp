"""Screen-space UV pass: import Gray-code patterns into one face texture layer and decode,
per screen pixel, which texel is visible there. Usage: uvpass.py <GroupSuffix> <out.npz> [cell] [layer_id]"""
import sys, io, base64, tempfile, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vc
from PIL import Image
W = vc.texture_workspace()

def target(suffix, layer):
    ts = vc.text('texture_targets', section='Face')['targets']
    matches = [t for t in ts if t['group_type'].endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f'Expected one Face target for {suffix}, found {len(matches)}')
    x = matches[0]
    L = vc.text('texture_layers', target_id=x['target_id'])
    layers = [item for item in L['layers'] if layer is None or item['layer_id'] == layer]
    if len(layers) != 1:
        raise ValueError('Pass one current layer_id after the cell size')
    return x['target_id'], layers[0]['layer_id']

def put(tid, lid, name, revision):
    r = vc.text('texture_import', target_id=tid, layer_id=lid, input_path=str(name),
                expected_revision=revision, alpha_mode='replace')
    if not isinstance(r, dict) or not r.get('ok'):
        raise RuntimeError(r)
    return r

def grab():
    r = vc.call('screenshot')
    for c in r['content']:
        if c['type'] == 'image':
            return np.asarray(Image.open(io.BytesIO(base64.b64decode(c['data']))).convert('L'), dtype=np.int16)
    raise RuntimeError('No preview image in screenshot response')

def main(suffix, out, cell=2, layer=None):
    tid, lid = target(suffix, layer)
    work = Path(tempfile.mkdtemp(prefix='uvpass-', dir=W))
    backup = work / 'orig.png'
    print('UV recovery image:', backup, flush=True)
    saved = vc.text('texture_export', target_id=tid, layer_id=lid, output_path=str(backup))
    with Image.open(backup) as src:
        w, h = src.size
    if cell < 1 or w % cell or h % cell:
        raise ValueError('Cell size must divide both layer dimensions')
    revision = saved['revision']
    changed = False

    def project(arr):
        nonlocal revision, changed
        tmp = work / 'tmp.png'
        Image.fromarray(arr).save(tmp)
        revision = put(tid, lid, tmp, revision)['revision']
        changed = True
        return grab()

    try:
        result = measure(project, w, h, cell)
    finally:
        if changed:
            restored = put(tid, lid, backup, revision)
            if restored['pixel_sha256'] != saved['pixel_sha256']:
                raise RuntimeError(f'UV restoration mismatch. Backup: {backup}')
    np.savez_compressed(out, u=result[0], v=result[1], size=(w, h))

def measure(project, w, h, cell):
    def solid(v):
        a = np.zeros((h, w, 4), np.uint8); a[..., :3] = v; a[..., 3] = 255; return a
    white = project(solid(255))
    black = project(solid(0))
    mask = (white - black) > 60
    if not mask.any():
        raise ValueError('No visible layer pixels in this view')
    mid = (white + black) // 2
    res = []
    for size, axis in ((w, 1), (h, 0)):
        n = size // cell; bits = int(np.ceil(np.log2(n)))
        idx = np.arange(size) // cell; g = idx ^ (idx >> 1)
        code = np.zeros(white.shape, np.int32)
        for k in range(bits):
            line = (((g >> k) & 1) * 255).astype(np.uint8)
            a = solid(0)
            if axis == 1: a[..., :3] = line[None, :, None]
            else: a[..., :3] = line[:, None, None]
            code |= ((project(a) > mid).astype(np.int32) << k)
        b = code.copy(); s = code >> 1
        while s.any(): b ^= s; s >>= 1
        res.append(np.where(mask, b * cell + cell / 2, np.nan))
    print((w, h), 'visible px', int(mask.sum()))
    return [a.astype(np.float32) for a in res]

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2,
         sys.argv[4] if len(sys.argv) > 4 else None)
