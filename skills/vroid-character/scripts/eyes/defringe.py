"""Remove the light matte fringe from a paint-over texture: edge texels keep their alpha but take the
colour of the line they belong to. Usage: defringe.py <in.png> <out.png> [skin r,g,b]"""
import sys, numpy as np, scipy.ndimage as nd
from PIL import Image

def defringe(a, skin=(253, 238, 233), reach=5):
    a = a.astype(np.float32); A = a[..., 3]; rgb = a[..., :3].copy()
    core = nd.binary_erosion(A >= 250, iterations=1)           # only the inside of a line keeps its painted colour
    edge = (A > 0) & ~core
    dist, (iy, ix) = nd.distance_transform_edt(~core, return_indices=True)
    near = edge & (dist <= reach); rgb[near] = a[..., :3][iy[near], ix[near]]
    far = edge & ~near; al = (A[far] / 255)[:, None]          # thin lines without a core: un-mix the skin
    rgb[far] = np.clip((a[..., :3][far] - (1 - al) * np.array(skin, np.float32)) / np.maximum(al, 0.15), 0, 255)
    _, (iy, ix) = nd.distance_transform_edt(A == 0, return_indices=True)       # edge padding: texture filtering
    clear = A == 0; rgb[clear] = rgb[iy[clear], ix[clear]]                      # mixes in the colour of transparent texels
    out = a.copy(); out[..., :3] = rgb
    return out.astype(np.uint8), int(near.sum()), int(far.sum())

if __name__ == '__main__':
    skin = tuple(int(x) for x in sys.argv[3].split(',')) if len(sys.argv) > 3 else (253, 238, 233)
    out, n, f = defringe(np.asarray(Image.open(sys.argv[1]).convert('RGBA')), skin)
    Image.fromarray(out, 'RGBA').save(sys.argv[2]); print('recoloured from core', n, 'un-mixed', f)
