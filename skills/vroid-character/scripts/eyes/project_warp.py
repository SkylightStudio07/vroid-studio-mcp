"""Carry a paint-over made on one eye shape over to a changed eye shape: warp it by the eye-opening outline
(old bare render -> new bare render) and back-project onto the Eyeline texture.
Usage: project_warp.py <paintover> <old_bare.png> <out_texture.png> <preview.png>"""
import sys, numpy as np, cv2, scipy.ndimage as nd
from scipy.interpolate import RBFInterpolator, griddata
from scipy.spatial import cKDTree
from PIL import Image
sys.path.insert(0, __file__.rsplit('project_warp.py', 1)[0])
from contours import model_openings
from project import resample, model_outline
N = 16

def main(paint, old_bare, out_tex, out_prev, bare='review/bare.png', uvnpz='eyes/uv-eyeline.npz', box=(450, 603, 1950, 1447)):
    x0, y0, x1, y1 = box
    OB = np.asarray(Image.open(old_bare).convert('RGB')).astype(np.float32)
    B = np.asarray(Image.open(bare).convert('RGB')).astype(np.float32)
    P = np.asarray(Image.open(paint).convert('RGB').resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32)
    S = OB[y0:y1, x0:x1]
    P += np.median((S - P).reshape(-1, 3), axis=0)
    diff = cv2.GaussianBlur(np.abs(P - S).max(2), (0, 0), 0.8)
    A = np.clip((diff - 22) / (70 - 22), 0, 1)
    src = np.zeros(OB.shape[:2] + (4,), np.float32); src[y0:y1, x0:x1, :3] = P; src[y0:y1, x0:x1, 3] = A * 255
    old_ops, new_ops = model_openings(old_bare), model_openings(bare)
    for op in old_ops: src[nd.binary_erosion(op, iterations=2), 3] = 0       # nothing from inside the old opening
    tps = []
    for k, (oo, no) in enumerate(zip(old_ops, new_ops)):
        pts = []
        for op in (no, oo):
            up, lo = model_outline(op, k == 0); pts.append(np.r_[resample(up, N), resample(lo, N)[1:-1]])
        m, t = pts
        w = np.ptp(m[:, 0]); ang = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        far = np.c_[np.cos(ang), np.sin(ang)] * w * 1.5
        tps.append(RBFInterpolator(np.r_[m, far + m.mean(0)], np.r_[t, far + t.mean(0)], kernel='thin_plate_spline', smoothing=1.0))
    xmid = (np.where(new_ops[0])[1].max() + np.where(new_ops[1])[1].min()) / 2
    d = np.load(uvnpz); U, V = d['u'], d['v']; tw, th = [int(x) for x in d['size']]
    ok = ~np.isnan(U); ys, xs = np.where(ok)
    key = (np.floor(V[ok]).astype(np.int64) << 16) | np.floor(U[ok]).astype(np.int64)
    uq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    uv = np.c_[np.bincount(inv, U[ok]) / cnt, np.bincount(inv, V[ok]) / cnt]
    xs = np.bincount(inv, xs) / cnt; ys = np.bincount(inv, ys) / cnt
    gu, gv = np.meshgrid(np.arange(tw) + 0.5, np.arange(th) + 0.5); q = np.c_[gu.ravel(), gv.ravel()]
    dist, _ = cKDTree(uv).query(q)
    sx = griddata(uv, xs, q, method='linear'); sy = griddata(uv, ys, q, method='linear')
    valid = (dist < 3) & ~np.isnan(sx)
    tex = np.zeros((th * tw, 4), np.float32)
    for i, f in enumerate(tps):
        sel = valid & ((sx < xmid) if i == 0 else (sx >= xmid))
        tp = f(np.c_[sx[sel], sy[sel]])
        tex[sel] = np.stack([nd.map_coordinates(src[..., c], [tp[:, 1], tp[:, 0]], order=1, mode='nearest') for c in range(4)], 1)
    tex = tex.reshape(th, tw, 4)
    vm = valid.reshape(th, tw)
    for _ in range(10):
        grow = ~vm[1:] & vm[:-1]; grow[int(th * 0.55):] = False
        tex[1:][grow] = tex[:-1][grow]; vm[1:][grow] = True
    from defringe import defringe   # edge texels must carry the line colour, or closed eyes show a light rim
    Image.fromarray(defringe(np.clip(tex, 0, 255).astype(np.uint8))[0], 'RGBA').save(out_tex)
    mu = np.nan_to_num(U, nan=-10).astype(np.float32) - 0.5; mv = np.nan_to_num(V, nan=-10).astype(np.float32) - 0.5
    smp = cv2.remap(tex, mu, mv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT); a = smp[..., 3:] / 255
    Image.fromarray((B * (1 - a) + smp[..., :3] * a).astype(np.uint8)).crop((450, 750, 1950, 1300)).save(out_prev)

if __name__ == '__main__':
    main(*sys.argv[1:])
