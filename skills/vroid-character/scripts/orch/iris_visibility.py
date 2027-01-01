"""Measure visible iris pixels in matched renders with and without the iris layers."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def read_frame(path):
    with Image.open(path) as im:
        if im.format != 'PNG' or im.mode not in ('RGB', 'RGBA'):
            raise ValueError(f'Expected an RGB or RGBA PNG: {path}')
        rgba = np.asarray(im.convert('RGBA'))
        if not np.all(rgba[:, :, 3] == 255):
            raise ValueError(f'Render both frames on the same opaque background: {path}')
        return rgba[:, :, :3].astype(np.int16)


def measure(delta, box, noise):
    left, top, right, bottom = box
    height, width = delta.shape
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f'Invalid box {box} for {width} x {height}')
    patch = delta[top:bottom, left:right]
    ids, count = ndimage.label(patch > noise, structure=np.ones((3, 3), dtype=bool))
    areas = np.bincount(ids.ravel(), minlength=count + 1)
    regions = []
    for index, (y, x) in enumerate(ndimage.find_objects(ids), 1):
        regions.append(dict(pixels=int(areas[index]),
                            box=[left + x.start, top + y.start, left + x.stop, top + y.stop]))
    regions.sort(key=lambda item: item['pixels'], reverse=True)
    return dict(box=box, raw_pixels=int(np.count_nonzero(patch)), peak=int(patch.max()),
                pixels=int(areas[1:].sum()), regions=regions)


def compare(shown, hidden, boxes=None, noise=0):
    if shown.samefile(hidden):
        raise ValueError('Supply two distinct renders')
    if not 0 <= noise < 255:
        raise ValueError('Noise must be between 0 and 254')
    a, b = read_frame(shown), read_frame(hidden)
    if a.shape != b.shape:
        raise ValueError('Frame sizes differ. Recapture both without resizing')
    delta = np.abs(a - b).max(axis=2)
    height, width = delta.shape
    windows = boxes or [[0, 0, width, height]]
    return dict(shown=str(shown), hidden=str(hidden), size=[width, height], noise=noise,
                windows=[measure(delta, box, noise) for box in windows])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shown', type=Path)
    parser.add_argument('hidden', type=Path)
    parser.add_argument('--box', type=int, nargs=4, action='append',
                        metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'),
                        help='Repeat for each eye. Right and bottom are exclusive.')
    parser.add_argument('--noise', type=int, default=0,
                        help='Ignore channel changes up to this value when grouping regions')
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.shown, args.hidden, args.box, args.noise), indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))
