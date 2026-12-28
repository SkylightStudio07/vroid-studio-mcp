"""Bake linear detail tiles and a GGX-prefiltered studio for the Headset runtime."""
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[1]/'engine-handoff/unity-runtime/Runtime/Resources'


def packed(a):
    return np.rint(np.clip(a, 0, 1)*255).astype('u1').tobytes()


def tiles():
    rng = np.random.default_rng(47)
    y, x = np.mgrid[:128, :128]*np.pi/4

    def grain(width):
        a = gaussian_filter(rng.standard_normal(x.shape), width, mode='wrap')
        return np.tanh(a/a.std())

    warp = np.cos(2*x) * (.5+.5*np.cos(x-y))
    weft = np.cos(2*y) * (.5-.5*np.cos(x-y))
    for height, rough, metal, spread in [
            (grain((.6, 10))*.06, .235, .96, .052),
            (grain(.65)*.04, .38, 0, .026),
            (grain(1.2)*.10, .61, 0, .055),
            (grain(2.5)*.32+grain(.8)*.075, .405, 0, .075),
            ((warp+weft)*.29+grain(.5)*.04, .66, 0, .10),
            (grain((12, 1.1))*.11, .4, 0, .06)]:
        dy, dx = [np.roll(height, 1, i)-np.roll(height, -1, i) for i in [0, 1]]
        variation = .7*height/np.max(abs(height))+.3*grain(2)
        yield packed(np.stack([.5+dx*.5, .5+dy*.5, rough+spread*variation,
                               np.full_like(x, metal)], -1))


def studio(v):
    x, y, z = np.moveaxis(v, -1, 0)
    up = np.clip(y*1.8+.4, 0, 1)[..., None]
    rgb = (1-up)*[.066, .045, .052]+up*[.22, .30, .45]
    for center, span, color in [
            ((-.85,.3,.39), (.22,.65,.22), (2.65,3.12,3.52)),
            ((.46,.48,.72), (.48,.11,.43), (2.9,2.45,1.94)),
            ((.62,.1,-.76), (.14,.7,.13), (1.45,2.0,3.1))]:
        box = np.max(np.abs((v-center)/span), -1)
        rgb += np.clip((1.1-box)*5., 0, 1)[..., None]*color
    return rgb


def environment():
    # Normalized cosine-weighted GGX importance sampling at V=N.
    i = np.arange(256)
    u = (i+.5)/len(i)
    phi = 2*np.pi*np.array([int(f'{k:08b}'[::-1], 2)/256 for k in i])
    for level in range(9):
        w, h = 256 >> level, max(1, 128 >> level)
        y, x = np.mgrid[:h, :w]
        yaw, pitch = ((x+.5)/w-.5)*2*np.pi, ((y+.5)/h-.5)*np.pi
        n = np.stack([np.sin(yaw)*np.cos(pitch), np.sin(pitch), np.cos(yaw)*np.cos(pitch)], -1)
        if level == 0:
            rgb = studio(n)
        else:
            t = np.stack([np.cos(yaw), np.zeros_like(yaw), -np.sin(yaw)], -1)
            b = np.cross(n, t)
            z = 2*(1-u)/(1+((level/8)**4-1)*u)-1
            r = np.sqrt(1-z*z)
            rgb = np.zeros_like(n)
            for a, c, weight in zip(r*np.cos(phi), r*np.sin(phi), z):
                if weight > 0:
                    rgb += weight*studio(t*a+b*c+n*weight)
            rgb /= np.maximum(z, 0).sum()
        yield packed(np.concatenate([rgb/4, np.ones((h,w,1))], -1))


if __name__ == '__main__':
    (ROOT/'VertexHybridMaps.bytes').write_bytes(b''.join(tiles())+b''.join(environment()))
