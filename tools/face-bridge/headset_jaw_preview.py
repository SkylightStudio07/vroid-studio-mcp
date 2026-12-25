"""Build an optional position-only cheek and jaw comparison for Headset 25e."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_fit import Glb, arrays, check_poses, digest


def ramp(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def fair(points, skin):
    x, y, z = points.T
    mask = ramp(1411, 1419, y) * ramp(1486, 1467, y) * ramp(-12, 11, z)
    mask *= np.maximum(ramp(1438, 1426, y), ramp(32, 54, abs(x)))
    result = points.copy()
    # Fit a quadratic patch in a local tangent frame. Only the offset along
    # its normal is applied, with no tangential relaxation of the jawline.
    for i in skin[mask[skin] > 0]:
        diff = points[skin] - points[i]
        rr = np.sum(diff**2, axis=1) / 13**2
        keep = (rr < 4) & (z[skin] > -24)
        q = diff[keep]
        w = np.exp(-1.4 * rr[keep])
        w /= w.sum()
        centered = q - w @ q
        _, frame = np.linalg.eigh(centered.T @ (centered * w[:, None]))
        height, a, b = (q @ frame).T
        design = np.column_stack([np.ones_like(a), a, b, a*a, a*b, b*b])
        fit, _, rank, _ = np.linalg.lstsq(design * np.sqrt(w[:, None]), height * np.sqrt(w), rcond=1e-6)
        if rank == 6:
            result[i] += fit[0] * frame[:, 0] * mask[i]
    return result


def turning(points, edges, yaw, sign):
    angle = np.deg2rad(yaw)
    x = sign * (points[:, 0] * np.cos(angle) - points[:, 2] * np.sin(angle))
    y = points[:, 1]
    a, b = edges.T
    rows = np.arange(1410, 1496, .2)
    ok = (np.maximum(y[a], y[b]) >= rows[0]) & (np.minimum(y[a], y[b]) <= rows[-1]) & (y[a] != y[b])
    a, b = edges[ok].T
    t = (rows[:, None] - y[a]) / (y[b] - y[a])
    samples = x[a] + t * (x[b] - x[a])
    outer = np.where((t >= 0) & (t <= 1), samples, -np.inf).max(axis=1)
    if not np.isfinite(outer).all():
        raise ValueError("Open projected cheek")
    distance = np.cumsum(np.hypot(np.diff(outer, prepend=outer[0]), .2))
    steps = np.arange(distance[0], distance[-1], 1.)
    curve = np.column_stack([np.interp(steps, distance, v) for v in (outer, rows)])
    dx, dy = (curve[3:] - curve[:-3]).T
    turns = np.diff(np.unwrap(np.arctan2(dy, dx)))[8:-13]
    return round(float(np.rad2deg(np.sqrt(np.mean(turns**2)))), 3)


def preview(path):
    sha = digest(path)
    if sha not in {
        "dbae4adc63ef214d2cbb997eeb15be8437d5c29accbd477bd9894fc2d990366a",
        "5723d300b54f29d392a3c18af863cc3e36afc0e5d3c2f9282d7eb8eaeb0c5113",
    }:
        raise ValueError("Expected Headset 25e")
    model = Glb(path)
    data = arrays(model)
    skin = model.json["meshes"][0]["primitives"][2]
    tri = model.view(skin["indices"]).reshape(-1, 3)
    ids = np.unique(tri)
    before = data["xyz"].astype(float) * 1000
    delta = fair(fair(before, ids), ids) - before
    delta /= np.maximum(1, np.linalg.norm(delta, axis=1, keepdims=True) / 1.2)
    target = (data["xyz"] + delta / 1000).astype(np.float32)
    report = check_poses(data, dict(data, xyz=target), tri)
    if report["minAreaRatio"] < .5 or report["peakMm"] > 1.201:
        raise ValueError("Unexpected deformation")
    edges = np.unique(np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1), axis=0)
    turns = {}
    for yaw in (0, 14, 25, 35, 45):
        turns[yaw] = [[turning(p, edges, yaw, sign) for sign in (-1, 1)]
                      for p in (before, target.astype(float)*1000)]
    moved = np.flatnonzero(np.any(target != data["xyz"], axis=1))
    return dict(sha256=sha, checks=report, neutralTurnRmsDeg=turns,
                positions=[[int(i), *target[i].tolist()] for i in moved])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = preview(args.model)
    print(result["checks"], result["neutralTurnRmsDeg"])
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, allow_nan=False)
