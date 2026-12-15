"""Screen-space UV pass: import Gray-code patterns into one face texture layer and decode,
per screen pixel, which texel is visible there. Usage: uvpass.py <GroupSuffix> <out.npz> [cell]"""
import sys, io, base64, numpy as np
sys.path.insert(0, __file__.rsplit('orch', 1)[0])
import vc
from PIL import Image
W = 'G:/Unity/vroid-studio-mcp/run/game/texture-workspace/haruna/'

def target(suffix):
    ts = vc.text('texture_targets', section='Face')['targets']
    x = [t for t in ts if t['group_type'].endswith(suffix)][0]
    L = vc.text('texture_layers', target_id=x['target_id'])
    return x['target_id'], L['layers'][0]['layer_id'], L

def put(tid, lid, arr, name):
    Image.fromarray(arr, 'RGBA').save(W + name)
    L = vc.text('texture_layers', target_id=tid)
    r = vc.text('texture_import', target_id=tid, layer_id=lid, input_path=W + name,
                expected_revision=L['revision'], alpha_mode='replace')
    assert isinstance(r, dict) and r.get('ok'), r

def grab():
    r = vc.call('screenshot')
    for c in r['content']:
        if c['type'] == 'image':
            return np.asarray(Image.open(io.BytesIO(base64.b64decode(c['data']))).convert('L'), dtype=np.int16)

def main(suffix, out, cell=2):
    tid, lid, L = target(suffix)
    vc.text('texture_export', target_id=tid, layer_id=lid, output_path=W + f'uvpass-{suffix}-orig.png')
    w, h = Image.open(W + f'uvpass-{suffix}-orig.png').size
    def solid(v):
        a = np.zeros((h, w, 4), np.uint8); a[..., :3] = v; a[..., 3] = 255; return a
    put(tid, lid, solid(255), 'uvpass-tmp.png'); white = grab()
    put(tid, lid, solid(0), 'uvpass-tmp.png'); black = grab()
    mask = (white - black) > 60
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
            put(tid, lid, a, 'uvpass-tmp.png')
            code |= ((grab() > mid).astype(np.int32) << k)
        b = code.copy(); s = code >> 1
        while s.any(): b ^= s; s >>= 1
        res.append(np.where(mask, b * cell + cell / 2, np.nan))
    np.savez_compressed(out, u=res[0].astype(np.float32), v=res[1].astype(np.float32), size=(w, h))
    # restore the layer as exported
    put(tid, lid, np.asarray(Image.open(W + f'uvpass-{suffix}-orig.png').convert('RGBA')), 'uvpass-tmp.png')
    print(suffix, (w, h), 'visible px', int(mask.sum()))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2)
