"""Back-project a paint-over of the bare-eye render onto the Eyeline texture.
Usage: project_paint.py <paintover image> <out_texture.png> <preview.png> [x0 y0 x1 y1 of the crop in the full render]"""
import sys, numpy as np, cv2, scipy.ndimage as nd
from scipy.interpolate import griddata
from scipy.spatial import cKDTree
from PIL import Image
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])

def main(paint, out_tex, out_prev, x0=450, y0=603, x1=1950, y1=1447, bare='review/bare.png', uvnpz='eyes/uv-eyeline.npz', base=None):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    B = np.asarray(Image.open(bare).convert('RGB')).astype(np.float32)
    P = np.asarray(Image.open(paint).convert('RGB').resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32)
    S = B[y0:y1, x0:x1]
    # registration check on the whole crop (translation only)
    g = lambda a: cv2.GaussianBlur(a.mean(2), (0, 0), 2)
    (dx, dy), resp = cv2.phaseCorrelate(g(S), g(P)); print('paint-over shift px', round(dx, 2), round(dy, 2), 'resp', round(resp, 3))
    if abs(dx) > 0.5 or abs(dy) > 0.5:
        P = cv2.warpAffine(P, np.float32([[1, 0, -dx], [0, 1, -dy]]), (P.shape[1], P.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    P += np.median((S - P).reshape(-1, 3), axis=0)           # global tone offset from regeneration
    diff = cv2.GaussianBlur(np.abs(P - S).max(2), (0, 0), 0.8)
    A = np.clip((diff - 22) / (70 - 22), 0, 1)
    A = np.maximum(A, nd.grey_closing(A, size=(3, 3)))
    full = np.zeros(B.shape[:2] + (4,), np.float32)
    full[y0:y1, x0:x1, :3] = P; full[y0:y1, x0:x1, 3] = A * 255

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
    tex[valid] = np.stack([nd.map_coordinates(full[..., c], [sy[valid], sx[valid]], order=1, mode='nearest') for c in range(4)], 1)
    tex = tex.reshape(th, tw, 4)
    vm = valid.reshape(th, tw)
    for _ in range(0 if base else 10):
        grow = ~vm[1:] & vm[:-1]; grow[int(th * 0.55):] = False
        tex[1:][grow] = tex[:-1][grow]; vm[1:][grow] = True
    if base:   # composite over an existing layer instead of replacing it
        b = np.asarray(Image.open(base).convert('RGBA')).astype(np.float32); a = tex[..., 3:] / 255
        b[..., :3] = b[..., :3] * (1 - a) + tex[..., :3] * a; b[..., 3:] = np.maximum(b[..., 3:], tex[..., 3:]); tex = b
    from defringe import defringe   # edge texels must carry the line colour, or closed eyes show a light rim
    Image.fromarray(defringe(np.clip(tex, 0, 255).astype(np.uint8))[0], 'RGBA').save(out_tex)
    mu = np.nan_to_num(U, nan=-10).astype(np.float32) - 0.5; mv = np.nan_to_num(V, nan=-10).astype(np.float32) - 0.5
    smp = cv2.remap(tex, mu, mv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    a = smp[..., 3:] / 255
    Image.fromarray((B * (1 - a) + smp[..., :3] * a).astype(np.uint8)).crop((450, 750, 1950, 1300)).save(out_prev)

if __name__ == '__main__':
    main(*sys.argv[1:])
