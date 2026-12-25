"""Refine the two vertical camera morphs of the verified Headset 29 VRMs."""

import argparse
import json
from pathlib import Path

import numpy as np
from headset_fit import Glb, arrays, check_poses, digest, orientation, verify
from headset_jaw_preview import ramp
from headset_multiview import camera, edges, outline, view_delta
from jaw import boundary, normals

SOURCES = {
    "004759c3535e0c14b64c3591005e42992141c00b1f505811c46ed0a2b75b77f8",
    "ccb30690e7d71726239203151c552db403221d9fda46cde5eaab857b077b36be",
}
HIGH, LOW = 74, 75


def correct(points, tri, index):
    ids = np.unique(tri)
    x, y, z = points.T
    ax = abs(x)
    shift = np.zeros_like(points)
    if index == HIGH:
        # Lift the apex and keep the slopes of the lateral jaw.
        w = 1.52 * np.exp(-((x / 3.55) ** 2)) - 0.12 * np.exp(-(((ax - 12) / 9) ** 2))
        w *= ramp(1432, 1416, y) * ramp(38, 51, z)
        shift[ids] = -camera(0, 23)[1] * w[ids, None]
    elif index == LOW:
        # In the low-angle projection the pinned rim shows through two
        # valleys. Fill them with the adjoining strip, fading toward the neck.
        row = camera(0, -30)[1]
        local = (points - [0, 1410, 50]) @ row
        target = 9.98 - 0.108 * ax - 0.00165 * x * x
        w = (
            np.maximum(0, target - local)
            * ramp(33, 21, z + 0.42 * ax - 5)
            * ramp(8, 14, z)
            * ramp(34, 24, ax)
        )
        w *= ramp(1437, 1427, y)
        shift[ids] = row * w[ids, None]
    else:
        raise ValueError("Expected a vertical view morph")
    shift[boundary(tri)] = 0
    return shift


def describe(data, tri):
    links = edges(tri)
    xyz = data["xyz"].astype(float) * 1000
    report = {}
    for pitch in (23, -15, -25, -30, -35):
        xy = (xyz + view_delta(data, 0, pitch) - [0, 1410, 50]) @ camera(0, pitch).T
        at = np.arange(0.0, 32.01, 0.25)
        profile = []
        for sign in (-1, 1):
            y = outline(xy, links, sign * at, 0, 1)[0]
            # A rise after a minimum appears as a second bump beside the chin.
            profile.append(
                {
                    "tipAbove6mm": float(y[0] - y[24]),
                    "reboundMm": float(np.max(y - np.minimum.accumulate(y))),
                }
            )
        report[str(pitch)] = profile
    return report


def revise(data, tri):
    result = dict(data, dp=data["dp"].copy(), dn=data["dn"].copy())
    report = {}
    for index in (HIGH, LOW):
        p = (data["xyz"].astype(float) + data["dp"][index]) * 1000
        shift = correct(p, tri, index)
        moved = np.any(shift != 0, axis=1)
        before = data["normal"].astype(float) + data["dn"][index]
        after = normals(p, tri, p + shift, before)
        result["dp"][index, moved] += shift[moved] / 1000
        result["dn"][index, moved] = after[moved] - data["normal"][moved]
        peak = float(np.linalg.norm(shift, axis=1).max())
        if peak <= 0 or peak > (1.9 if index == HIGH else 3.1):
            raise ValueError("Unexpected chin movement")
        report[str(index)] = {"peakMm": peak, "vertices": int(moved.sum())}
    return result, report


def validate(data, new, tri, protected):
    for key in ("dp", "dn"):
        if not np.isfinite(new[key]).all() or not np.array_equal(
            data[key][:, protected], new[key][:, protected]
        ):
            raise ValueError("Unexpected change outside the chin")
    checked = check_poses(data, new, tri)
    xyz = data["xyz"].astype(float) * 1000
    ratios = []
    for pitch in (23, 32, -15, -25, -30, -35):
        for yaw in (0, -32, 32, 60, 85):
            for expression in (None, 13, 76, 77, 78):
                p = xyz if expression is None else xyz + 1000 * data["dp"][expression]
                ratios.append(
                    orientation(
                        p + view_delta(data, yaw, pitch),
                        p + view_delta(new, yaw, pitch),
                        tri,
                    )
                )
    if min(checked["minAreaRatio"], min(ratios)) < 0.6:
        raise ValueError("Unsafe tilted view")
    old, after = describe(data, tri), describe(new, tri)
    for before, current in zip(old["23"], after["23"], strict=True):
        if not 0.9 < current["tipAbove6mm"] < before["tipAbove6mm"] - 0.5:
            raise ValueError("Check chin taper from above")
    if any(side["reboundMm"] > 0.08 for side in after["-30"]):
        raise ValueError("Check low view")
    return {
        "poses": checked["testedPoses"],
        "combined": len(ratios),
        "minAreaRatio": min(checked["minAreaRatio"], min(ratios)),
        "before": old,
        "after": after,
    }


def build(source, dest, report):
    if digest(source) not in SOURCES:
        raise ValueError("Expected Headset 29")
    if dest.exists() or report.exists() or dest.resolve() == report.resolve():
        raise ValueError("Use fresh output paths")
    original = Glb(source)
    data = arrays(original)
    parts = original.json["meshes"][0]["primitives"]
    tri = original.view(parts[2]["indices"]).reshape(-1, 3)
    protected = np.unique(
        np.concatenate(
            [
                boundary(tri),
                *[
                    original.view(p["indices"]).ravel()
                    for p in parts
                    if p is not parts[2]
                ],
            ]
        )
    )
    new, edits = revise(data, tri)
    checks = validate(data, new, tri, protected)
    model = Glb(source)
    for index in (HIGH, LOW):
        target = {
            "POSITION": model.accessor(new["dp"][index], "VEC3", 5126, True, 34962),
            "NORMAL": model.accessor(new["dn"][index], "VEC3", 5126, False, 34962),
        }
        for part in model.json["meshes"][0]["primitives"]:
            part["targets"][index] = target
    model.save(dest)
    saved = Glb(dest)
    verify(original, saved, new)
    for before, after in zip(parts, saved.json["meshes"][0]["primitives"], strict=True):
        if before["attributes"] != after["attributes"] or any(
            a != b
            for i, (a, b) in enumerate(
                zip(before["targets"], after["targets"], strict=True)
            )
            if i not in (HIGH, LOW)
        ):
            raise ValueError("Changed other face streams")
    with report.open("x", encoding="utf8") as f:
        json.dump(
            {
                "source": digest(source),
                "candidate": digest(dest),
                "morphs": edits,
                "checks": checks,
            },
            f,
            indent=2,
            allow_nan=False,
        )
    print(digest(dest), edits, checks["minAreaRatio"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("source", "dest", "report"):
        cli.add_argument(field, type=Path)
    build(**vars(cli.parse_args()))
