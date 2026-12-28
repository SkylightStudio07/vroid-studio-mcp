"""Bridge the fringe and side curls on the verified Headset 44/45 exports."""

import argparse
from pathlib import Path

import numpy as np

from headset_inner import Glb, digest, install, sweep
from headset_guard import preserved

SOURCES = {'53652270393da6c8b8a697d305b0fb57a72123b19cdd0531a5618ad9a21d6843',
           '4eedf5525ed9933e6f9ababd074c5f5b6a060a2933e952c209369a34cc543a7c'}

# Height, distance from centre, forward offset, radii (mm), depth slope.
GUIDES = [
    [(1570,65,58,4,2,-.45), (1541,75,59,10,6,-.4), (1522,81,54,10,5,-.45),
     (1508,82.5,48.5,10.5,4,-.53), (1492,80,49,9.5,5,-.58), (1478,75,50,8.5,4,-.64),
     (1469,68,52,5.5,3,-.68), (1462,57,54,.14,.12,-.6)],
    [(1564,77,41,5,2,-.6), (1530,86,30,14,9,-.65), (1500,84,27,14,8,-.6),
     (1480,80,24,18,11,-.47), (1464,78,21,17,9,-.43), (1456,73,18,12,7,-.5),
     (1448,58,14,.24,.17,-.65)],
    [(1536,82,53,1,1,-.48), (1510,78,54,3,2.3,-.45), (1490,74,56.5,2.5,1.5,-.5),
     (1475,68,58,1.8,1.2,-.6), (1467,59,58,1.25,.8,-.62), (1465,54,58,.14,.13,-.6)]
]


def temple(guide, side, index, group):
    if index != 1:
        guide = np.array(guide, dtype=float)
        guide[:, 0] += side * np.clip((1492-guide[:, 0])/10, 0, 3)
    v, normal, width, y, t = sweep(guide, side, across_face=True)
    u = (.52 if index == 0 else .37) + .10*width
    uv = np.stack(np.broadcast_arrays(u, (1650-y[:, None])/325), -1)
    return v, normal, uv.reshape(-1, 2), t


def build(source, output):
    if digest(source) not in SOURCES:
        raise ValueError('Expected verified Headset 44/45')
    if output.exists():
        raise FileExistsError(output)
    model = Glb(source)
    meta = install(model, {2: GUIDES}, temple, 'templeLocks')
    model.save(output)
    check = Glb(output)
    if check.json != model.json or check.bin != model.bin:
        raise ValueError('Unexpected VRM readback')
    preserved(Glb(source), check, temple=True)
    return meta


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(build(args.source, args.output))
