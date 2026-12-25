"""Fit the Headset 25e jaw to one illustration with multi-angle drift constraints."""

import argparse
import json
from pathlib import Path

import numpy as np
from headset_fit import (
    RENDER,
    Glb,
    arrays,
    check_poses,
    digest,
    load,
    orientation,
    verify,
)
from headset_jaw_preview import fair, preview, ramp, turning
from jaw import boundary, normals
from review_view_fit import image
from scipy.spatial import cKDTree

GUARDS = [(0, 0), (32, 0), (-32, 0), (80, 0), (0, 23), (0, -15), (0, -30), (32, -25)]


def camera(yaw, pitch, roll=0):
    a, b, c = np.deg2rad([yaw, pitch, roll])
    right = np.array([np.cos(a), 0.0, -np.sin(a)])
    up = np.array([-np.sin(a) * np.sin(b), np.cos(b), -np.cos(a) * np.sin(b)])
    return np.array(
        [right * np.cos(c) - up * np.sin(c), -right * np.sin(c) - up * np.cos(c)]
    )


def view_delta(data, yaw, pitch):
    # The seven VertexView keys in 25e, evaluated with eyes open.
    a, t = abs(yaw), abs(pitch)
    power = (1 - ramp(92, 120, a)) * (1 - ramp(48, 75, t))
    side = ramp(37, 78, a)
    vertical = ramp(4, 28, t)
    turn = ramp(4, 32, a) * (1 - side) * (1 - vertical)
    i = int(yaw >= 0)
    dp = data["dp"]
    return (
        1000
        * power
        * (
            (dp[69 + i] + dp[71 + i]) * turn
            + dp[73] * side * (1 - vertical)
            + dp[74 + int(pitch <= 0)] * vertical
        )
    )


def project(p, data, source):
    yaw, pitch, _, _, scale, cx, cy, _, roll, _ = source
    basis = camera(yaw, pitch, roll) * scale / 5000
    frame = p + view_delta(data, yaw, pitch) - [0, 1465, 35]
    return frame @ basis.T + np.array([410 + cx / 5, 120 + cy / 5]), basis


def edges(tri):
    return np.unique(
        np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1),
        axis=0,
    )


def outline(xy, links, at, axis, sign):
    # Intersections of a scanline with mesh edges. Keep the outermost point.
    x, y = xy[:, [axis, 1 - axis]].T
    a, b = links.T
    sel = (
        (np.maximum(x[a], x[b]) >= min(at))
        & (np.minimum(x[a], x[b]) <= max(at))
        & (x[a] != x[b])
    )
    a, b = links[sel].T
    if not len(a):
        raise ValueError("Missing contour intersection")
    t = (at[:, None] - x[a]) / (x[b] - x[a])
    v = np.where((t >= 0) & (t <= 1), sign * (y[a] + t * (y[b] - y[a])), -np.inf)
    i = np.arange(len(at))
    j = np.argmax(v, axis=1)
    if not np.isfinite(v[i, j]).all():
        raise ValueError("Missing contour intersection")
    return sign * v[i, j], a[j], b[j], t[i, j]


def art_marks(art):
    if (
        digest(art)
        != "85d446e4f8456bbc77c447c1d650447d4418f4b496090a5316bd0257cda286c4"
    ):
        raise ValueError("Expected the original Headset illustration")
    r, g, b = image(art).transpose(2, 0, 1)
    skin = (r > 226) & (g > 186) & (b > 162)
    # Search outward from inside the face. Avoid locks, the mouth and the
    # headset. The first dark pixel can be the ink at the outer boundary.
    left = 478 - np.argmax(~skin[222:243, 445:478][:, ::-1], axis=1)
    lower = 242 + np.argmax(~skin[242:267, 475:519], axis=0)
    right = 225 + np.argmax(~skin[225:264, 519:545], axis=0)
    return [
        (1, -1, np.arange(222.5, 243), left),
        (0, 1, np.arange(475.5, 545), np.r_[lower, right]),
    ]


def field(points, ids, tri):
    x, y, z = points.T
    ax = np.abs(x)
    # Keep the neck join, mouth opening and eyelids outside the fit.
    d = cKDTree(points[boundary(tri)]).query(points)[0]
    allowed = ramp(0, 13, d) * ramp(1484, 1466, y) * ramp(-9, 18, z)
    allowed *= np.maximum(ramp(1439, 1426, y), ramp(29, 49, ax))
    keep = np.zeros(len(points))
    keep[ids] = allowed[ids]
    fields = []
    for cx, cy, cz, rx, ry, rz in [
        (0, 1411, 52, 20, 17, 23),
        (20, 1418, 47, 22, 17, 22),
        (39, 1433, 37, 24, 21, 25),
        (53, 1448, 33, 21, 21, 26),
        (66, 1467, 27, 25, 22, 26),
        (32, 1421, 17, 26, 17, 23),
    ]:
        w = keep * np.exp(
            -(((ax - cx) / rx) ** 2) - ((y - cy) / ry) ** 2 - ((z - cz) / rz) ** 2
        )
        for axis in range(3):
            v = np.zeros_like(points)
            v[:, axis] = w * (np.tanh(x / 14) if axis == 0 else 1)
            fields.append(v)
    return np.stack(fields, axis=-1), keep


def constraints(data, base, links):
    # Other views constrain drift. Their contours are not additional photos.
    for yaw, pitch in GUARDS:
        basis = camera(yaw, pitch)
        offset = view_delta(data, yaw, pitch) - [0, 1410, 50]
        xy = (base + offset) @ basis.T
        at = np.arange(-63.0, -5.0, 3.0)
        for sign in (-1, 1):
            target = outline(xy, links, at, 1, sign)[0]
            yield basis, offset, sign, at, target


def linearize(links, fields, xy, basis, axis, sign, at, target, weight):
    pred, a, b, t = outline(xy, links, at, axis, sign)
    # Differentiate the scanline intersection, including motion of
    # its two endpoints parallel to the sampled coordinate axis.
    direction = xy[b] - xy[a]
    slope = direction[:, 1 - axis] / direction[:, axis]
    normal = basis[1 - axis] - slope[:, None] * basis[axis]
    coeff = (1 - t[:, None, None]) * fields[a] + t[:, None, None] * fields[b]
    jac = np.einsum("na,nab->nb", normal, coeff)
    scale = weight / np.sqrt(1 + slope * slope)
    return jac * scale[:, None], (target - pred) * scale


def solve(data, tri, marks, views, amount):
    original = data["xyz"].astype(float) * 1000
    ids = np.unique(tri)
    links = edges(tri)
    fields, mask = field(original, ids, tri)
    fairing = fair(fair(original, ids), ids) - original
    fairing /= np.maximum(1, np.linalg.norm(fairing, axis=1, keepdims=True) / 1.2)
    baseline = original + fairing * ramp(0, 0.55, mask[:, None])
    guards = list(constraints(data, baseline, links))
    weights = np.zeros(fields.shape[-1])
    for _ in range(7):
        current = baseline + fields @ weights
        rows = []

        for name, w in [("y13", 0.22), ("y16", 1.0), ("y20", 0.75)]:
            xy, basis = project(current, data, views[name])
            for axis, sign, at, target in marks:
                rows.append(
                    linearize(links, fields, xy, basis, axis, sign, at, target, w)
                )
        for basis, offset, sign, at, target in guards:
            rows.append(
                linearize(
                    links,
                    fields,
                    (current + offset) @ basis.T,
                    basis,
                    1,
                    sign,
                    at,
                    target,
                    0.34,
                )
            )
        matrices, errors = zip(*rows, strict=True)
        design = np.vstack(matrices)
        residual = np.concatenate(errors)
        penalty = np.eye(len(weights)) * 1.2
        # Resist changes to chin height and to the handles on its flanks.
        penalty[:6, :6] += np.diag([0, 18, 0, 6, 6, 3])
        step = np.linalg.solve(
            design.T @ design + penalty, design.T @ residual - penalty @ weights
        )
        weights += 0.72 * step
    result = baseline + amount * (fields @ weights)
    return result + 0.85 * ramp(0, 0.65, mask[:, None]) * (fair(result, ids) - result)


def scores(points, data, tri, marks, views):
    result = {}
    links = edges(tri)
    for name, source in views.items():
        xy, _ = project(points, data, source)
        residual = []
        for axis, sign, at, target in marks:
            pred = outline(xy, links, at, axis, sign)[0]
            residual.extend(
                abs(pred - target) / np.hypot(1, np.gradient(target.astype(float)))
            )
        result[name] = round(float(np.mean(residual)), 3)
    return result


def build(source, art, dest, sidecar):
    if dest.exists() or sidecar.exists() or dest.resolve() == sidecar.resolve():
        raise ValueError("Use new paths for the portrait and review data")
    marks = art_marks(art)
    previous = preview(source)
    old = Glb(source)
    data = arrays(old)
    parts = old.json["meshes"][0]["primitives"]
    tri = old.view(parts[2]["indices"]).reshape(-1, 3)
    views = load(RENDER / "headset-reference-20c.json")["views"]
    original = data["xyz"].astype(float) * 1000
    points = solve(data, tri, marks, views, 0.82)
    xyz = (points * 0.001).astype(np.float32)
    final = xyz.astype(float) * 1000
    normal = normals(original, tri, final, data["normal"]).astype(np.float32)
    new = dict(data, xyz=xyz, normal=normal)
    moved = np.flatnonzero(np.any(xyz != data["xyz"], axis=1))
    rim = boundary(tri)
    protected = np.unique(
        np.concatenate(
            [
                rim,
                *[old.view(p["indices"]).ravel() for p in parts if p is not parts[2]],
            ]
        )
    )
    if np.intersect1d(protected, moved).size or not np.isfinite(final).all():
        raise ValueError("Face seam or another primitive moved")
    checks = check_poses(data, new, tri)
    if checks["peakMm"] > 2.6 or checks["minAreaRatio"] < 0.5:
        raise ValueError("Unsafe fit")
    checks["pinnedBoundaryVertices"] = len(rim)
    checks["views"] = []
    for yaw, pitch in GUARDS:
        delta = view_delta(data, yaw, pitch)
        ratio = orientation(original + delta, final + delta, tri)
        checks["views"].append({"yaw": yaw, "pitch": pitch, "minAreaRatio": ratio})
    prior = original.copy()
    for i, *pos in previous["positions"]:
        prior[i] = np.asarray(pos) * 1000
    links = edges(tri)
    cases = {"25e": original, "28": prior, "29": final}
    score = {key: scores(p, data, tri, marks, views) for key, p in cases.items()}
    turns = {
        yaw: {
            key: [turning(p, links, yaw, sign) for sign in (-1, 1)]
            for key, p in cases.items()
        }
        for yaw in (0, 14, 25, 35, 45)
    }
    # The fitting arrays still reference the source buffer.
    model = Glb(source)
    parts = model.json["meshes"][0]["primitives"]
    attributes = {
        "POSITION": model.accessor(xyz, "VEC3", 5126, True, 34962),
        "NORMAL": model.accessor(normal, "VEC3", 5126, False, 34962),
    }
    for part in parts:
        part["attributes"].update(attributes)
    model.save(dest)
    reloaded = Glb(dest)
    verify(old, reloaded, new)
    if any(
        p["targets"] != q["targets"]
        for p, q in zip(
            old.json["meshes"][0]["primitives"],
            reloaded.json["meshes"][0]["primitives"],
            strict=True,
        )
    ):
        raise ValueError("Changed morph target accessors")
    report = {
        "stage": 29,
        "sha256": previous["sha256"],
        "candidate": digest(dest),
        "art": digest(art),
        "checks": checks,
        "sourcePixels": score,
        "heldOutCamera": "y23",
        "neutralTurnRmsDeg": turns,
        "positions": [[int(i), *xyz[i].tolist()] for i in moved],
        "normals": [[int(i), *normal[i].tolist()] for i in moved],
        "previous": previous["positions"],
    }
    with sidecar.open("x", encoding="utf8") as f:
        json.dump(report, f, allow_nan=False)
    print(checks, score)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "art", "dest", "sidecar"):
        cli.add_argument(key, type=Path)
    args = cli.parse_args()
    build(**vars(args))
