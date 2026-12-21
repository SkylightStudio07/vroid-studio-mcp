"""Run inside background Blender. Trace a deterministic cosine-weighted hemisphere."""

import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree


def trace(vertices, triangles, positions, normals, radius, samples):
    tree = BVHTree.FromPolygons(
        vertices.tolist(), triangles.tolist(), all_triangles=True
    )
    i = np.arange(samples) + 0.5
    angle = i * (np.pi * (3 - np.sqrt(5)))
    r = np.sqrt(i / samples)
    local = np.stack([r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - r * r)], axis=1)
    # Construct a stable orthonormal basis around each outward normal.
    n = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-8)
    axis = np.eye(3)[np.argmin(abs(n), axis=1)]
    u = np.cross(n, axis)
    u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-8)
    basis = np.stack([u, np.cross(n, u), n], axis=1)
    origin = positions + n * 0.0009
    # Bias a second set of rays toward overhead light to ground protruding pouches.
    up = local[:, [0, 2, 1]]
    up[:, 1] *= 2.0
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    result = np.zeros(len(n), dtype=np.float32)
    for start in range(0, len(n), 1024):
        rays = (local @ basis[start : start + 1024]).tolist()
        for j, directions in enumerate(rays, start):
            point = origin[j].tolist()
            total = 0
            for d in directions:
                distance = tree.ray_cast(point, d, radius)[3]
                if distance is not None:
                    total += (1 - distance / radius) ** 1.45
            ambient = total / samples
            y = positions[j, 1]
            waist = min(1.0, max(0.0, (y - 0.73) / 0.10), max(0.0, (1.28 - y) / 0.09))
            if waist:
                high = up[::2] + 0.48 * n[j]
                high /= np.linalg.norm(high, axis=1, keepdims=True)
                valid = high[high @ n[j] > 0.025]
                shadow = 0.0
                for direction in valid.tolist():
                    distance = tree.ray_cast(point, direction, 2 * radius)[3]
                    if distance is not None:
                        shadow += 1 - distance / (2 * radius)
                ambient += waist * 0.66 * (1 - ambient) * shadow / len(high)
            result[j] = ambient
    return result


if __name__ == "__main__":
    folder = Path(sys.argv[sys.argv.index("--") + 1])
    with np.load(folder / "scene.npz", allow_pickle=False) as data:
        values = trace(
            data["vertices"],
            data["triangles"],
            data["positions"],
            data["normals"],
            float(data["radius"]),
            int(data["samples"]),
        )
    np.save(folder / "visibility.npy", values, allow_pickle=False)
