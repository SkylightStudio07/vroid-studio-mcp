"""Trace a small area light against the actual fringe triangles in Blender."""

import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree


def trace(data):
    tree = BVHTree.FromPolygons(
        data["hair"].tolist(), data["faces"].tolist(), all_triangles=True
    )
    positions = data["positions"]
    rays = (
        np.array([[x, y, 0] for x in (-1, 0, 1) for y in (-1, 0, 1)]) * 0.085
        + data["light"]
    )
    rays = (rays / np.linalg.norm(rays, axis=1)[:, None]).tolist()
    values = np.zeros(len(positions), np.float32)
    for index in np.flatnonzero(
        (positions[:, 2] > 0.005) & (positions[:, 1] > data["eye"] - 0.04)
    ):
        p = positions[index].tolist()
        total = 0.0
        for direction in rays:
            d = tree.ray_cast(p, direction, 0.065)[3]
            if d is not None:
                total += min(1.0, (0.065 - d) / 0.032)
        values[index] = total / len(rays)
    return values


if __name__ == "__main__":
    root = Path(sys.argv[sys.argv.index("--") + 1])
    with np.load(root / "fringe.npz", allow_pickle=False) as data:
        shadow = trace(data)
    np.save(root / "shadow.npy", shadow, allow_pickle=False)
