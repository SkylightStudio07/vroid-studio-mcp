"""Fit the lower silhouette of a reviewed VRM face to two visible ink edges."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from fit_reference import Glb, find_face, smooth
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.distance import cdist
from style import load
from transfer import digest, write


def reference(art, profile):
    if profile["version"] != 1 or digest(art) != profile["art"]:
        raise ValueError("Unexpected reference")
    with Image.open(art) as im:
        rgb = np.asarray(im.convert("RGB"), float)
    light = rgb @ np.array([0.213, 0.715, 0.072])
    tx, ty = profile["tip"]
    slopes, edges = [], {}
    for side, sign in (("left", -1), ("right", 1)):
        hits = []
        for x, y in profile[side]:
            if not (
                0 <= x < light.shape[1]
                and 4 <= y < len(light) - 4
                and (x - tx) * sign > 0
            ):
                raise ValueError("Invalid trace")
            d = -np.diff(light[y - 2 : y + 2, x])
            if d.max() < 30:
                raise ValueError("Missing reference edge")
            hits.append([x, y - 1 + int(d.argmax())])
        edges[side] = hits
        # Estimate the slope without forcing a rounded apex through the line.
        x, y = np.array(hits).T
        if len(x) < 4 or np.ptp(x) < 12 or np.any(y > ty + 2):
            raise ValueError("Insufficient trace span")
        slopes.append(float(-sign * np.polyfit(x, y, 1)[0]))
    slope = float(np.tan(np.mean(np.arctan(slopes))))
    if min(slopes) <= 0 or not 0.54 < slope < 0.88:
        raise ValueError("Unreviewed chin angle")
    return slope, edges


def envelope(points, faces, grid):
    # Intersect projected edges with vertical scanlines in bind space.
    edges = np.column_stack((faces.ravel(), np.roll(faces, 1, axis=1).ravel()))
    pairs = np.unique(np.sort(edges, axis=1), axis=0)
    a, b = points[pairs].transpose(1, 0, 2)
    reverse = a[:, 0] > b[:, 0]
    a[reverse], b[reverse] = b[reverse], a[reverse]
    result = np.full(len(grid), np.inf)
    for start, end in zip(a, b, strict=True):
        lo, hi = np.searchsorted(grid, [start[0], end[0]])
        if hi > lo:
            segment = start[1] + (grid[lo:hi] - start[0]) * (end[1] - start[1]) / (
                end[0] - start[0]
            )
            result[lo:hi] = np.minimum(result[lo:hi], segment)
    if not np.isfinite(result).all():
        raise ValueError("Incomplete jaw silhouette")
    return result - result[0]


def boundary(faces):
    edges = np.column_stack((faces.ravel(), np.roll(faces, 1, axis=1).ravel()))
    unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return np.unique(unique[counts == 1])


def fit(points, faces, slope, profile):
    narrow, lift, strength, radius = (
        profile[k] for k in ("narrow", "liftMm", "strength", "radiusMm")
    )
    if not (
        0 <= narrow <= 0.08
        and 0 <= lift <= 2.5
        and 0 < strength <= 1
        and 1 <= radius <= 4
    ):
        raise ValueError("Jaw limits exceeded")
    grid = np.arange(0, 72.25, 0.25)
    base = envelope(points, faces, grid)
    lateral = grid * narrow * smooth((75 - grid) / 35)
    target = slope * (np.hypot(grid - lateral, radius) - radius)
    correction = gaussian_filter1d((target - base) * smooth((60 - grid) / 24), 3)
    correction -= correction[0]
    x, y, z = points.T
    dx = np.abs(x)
    height = y - y[np.unique(faces)].min()
    floor = np.interp(dx, grid, base)
    weight = smooth((z + 20) / 27) * smooth((73 - dx) / 16) * smooth((64 - height) / 22)
    weight *= smooth((26 + floor - height) / 21)
    # Keep lips, oral cavity and eyelids outside the influence field.
    weight *= 1 - smooth((40 - dx) / 19) * smooth((height - 5) / 13) * smooth(
        (z - 42) / 15
    )
    skin = np.zeros(len(points), bool)
    skin[faces] = True
    weight[~skin] = 0
    # The separate neck mesh must meet the original open edge in every pose.
    rim = boundary(faces)
    if not len(rim):
        raise ValueError("Expected an open face mesh")
    distance = cdist(points[skin], points[rim]).min(1)
    weight[skin] *= smooth(distance / 15)
    delta = np.zeros_like(points)
    delta[:, 0] = -np.sign(x) * weight * np.interp(dx, grid, lateral)
    delta[:, 1] = weight * (
        strength * np.interp(dx, grid, correction)
        + lift * smooth((55 - dx) / 35)
        + 0.36 * np.exp(-((dx / 4.6) ** 2)) * smooth((z - 35) / 14)
    )
    # Smooth the displacement, never the authored geometry. Oblique views
    # also expose the transition from the front edge to the underside.
    active = weight > 0
    dist = cdist(points[active], points[skin], "sqeuclidean")
    kernel = np.exp(-dist / (2 * 6.5**2))
    blend = smooth((dx[active] - 6) / 14) * smooth(weight[active] / 0.35)
    averaged = kernel @ delta[skin] / kernel.sum(1, keepdims=True)
    delta[active] += blend[:, None] * (averaged - delta[active])
    new = points + delta
    after = envelope(new, faces, grid)
    probe = (grid >= 4) & (grid <= 32)
    goal = slope * (np.hypot(grid, radius) - radius)

    def measure(line):
        return {
            "slope": float(np.polyfit(grid[probe], line[probe], 1)[0]),
            "meanErrorMm": float(np.mean(np.abs(line[probe] - goal[probe]))),
        }

    return new, {"before": measure(base), "after": measure(after)}


def crosses(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def normals(points, faces, moved, old):
    def unit(v):
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)

    def summed(p):
        sums = np.zeros_like(p)
        np.add.at(sums, faces, crosses(p, faces)[:, None, :])
        return unit(sums)

    # Rotate authored shading by the local surface change.
    a, b = summed(points), summed(moved)
    axis = np.cross(a, b)
    t = np.cross(axis, old)
    out = unit(
        old
        + t
        + np.cross(axis, t) / np.maximum(1 + (a * b).sum(1, keepdims=True), 1e-8)
    )
    out[(points == moved).all(1)] = old[(points == moved).all(1)]
    return out


def validate(m, part, ids, points, new, faces):
    shift = np.linalg.norm(points - new, axis=1)
    touched = shift > 0
    if not touched.any() or not np.isfinite(new).all() or shift.max() > 7:
        raise ValueError("Invalid displacement")
    if touched[boundary(faces)].any():
        raise ValueError("Face boundary moved")
    for tag, ix in ids.items():
        if tag != "Face_" and touched[ix].any():
            raise ValueError("Protected feature moved")
    if np.any(points[touched, 1] >= points[ids["EyeWhite_"], 1].min() - 5):
        raise ValueError("Upper face moved")
    local = faces[touched[faces].any(1)]
    min_ratio = 1.0
    for target in [None, *part["targets"]]:
        delta = 0 if target is None else m.view(target["POSITION"]).astype(float) * 1000
        a, b = crosses(points + delta, local), crosses(new + delta, local)
        area = (a * a).sum(1)
        valid = area > 1e-9
        ratio = (a * b).sum(1)[valid] / area[valid]
        min_ratio = min(min_ratio, float(ratio.min()))
    if min_ratio < 0.25:
        raise ValueError(f"Face fold risk: {min_ratio}")
    return {
        "pinnedBoundary": len(boundary(faces)),
        "chinLiftMm": float(new[:, 1].min() - points[:, 1].min()),
        "vertices": int(touched.sum()),
        "maxMm": float(shift.max()),
        "minAreaProjection": min_ratio,
        "morphs": len(part["targets"]),
    }


def build(source, art, profile_path, out):
    profile = load(profile_path)
    slope, edges = reference(art, profile)
    m = Glb(source)
    part, ids, materials = find_face(m)
    attr = part["attributes"]
    pos, normal = attr["POSITION"], attr["NORMAL"]
    if hashlib.sha256(m.view(pos).tobytes()).hexdigest() != profile["position"]:
        raise ValueError("Unexpected baseline face positions")
    (skin,) = [
        p
        for mesh in m.json["meshes"]
        for p in mesh["primitives"]
        if m.json["materials"][p["material"]] is materials["Face_"]
    ]
    faces = m.view(skin["indices"]).reshape(-1, 3).astype(int)
    points = m.view(pos).astype(float) * 1000
    new, report = fit(points, faces, slope, profile)
    m.write(pos, new / 1000)
    new = m.view(pos).astype(float) * 1000
    report.update(validate(m, part, ids, points, new, faces))
    m.write(normal, normals(points, faces, new, m.view(normal).astype(float)))
    out.mkdir(exist_ok=False, parents=True)
    result = out / "Jaw.vrm"
    m.save(result)
    check = Glb(result)
    old = Glb(source)
    for index in (pos, normal):
        if not np.array_equal(check.view(index), m.view(index)):
            raise ValueError("Failed reopen")
        check.view(index)[:] = old.view(index)
        check.json["accessors"][index] = old.json["accessors"][index]
    if check.bin != old.bin or check.json != old.json:
        raise ValueError("Unexpected collateral edit")
    report.update(
        source=digest(source),
        result=digest(result),
        profile=digest(profile_path),
        art=digest(art),
        slope=slope,
        edges=edges,
    )
    write(out / "jaw.json", report)
    print(
        profile["name"],
        report["vertices"],
        report["maxMm"],
        report["before"],
        report["after"],
        slope,
        report["minAreaProjection"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "art", "profile", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.source, args.art, args.profile, args.output)
