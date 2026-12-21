"""Align an orthographic VRM portrait to reviewed screen-space humanoid landmarks."""

import argparse
import json
from pathlib import Path

import numpy as np
from fit_reference import Glb
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from search_fit import render
from style import load

ADJUST = (
    "spine",
    "upperChest",
    "neck",
    "head",
    "rightHand",
    "leftHand",
    "rightUpperArm",
    "leftUpperArm",
    "rightLowerArm",
    "leftLowerArm",
    "rightUpperLeg",
    "leftUpperLeg",
    "rightLowerLeg",
    "leftLowerLeg",
)


def skeleton(model):
    nodes = model.json["nodes"]
    parents = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    bones = {
        v["node"]: k
        for k, v in model.json["extensions"]["VRMC_vrm"]["humanoid"][
            "humanBones"
        ].items()
    }
    rest = {bones[i]: model.node_world(i, parents)[:3, 3] for i in bones}
    chain = {}

    def add(i):
        name = bones[i]
        if name in chain:
            return
        p = parents.get(i)
        while p is not None and p not in bones:
            p = parents.get(p)
        if p is not None:
            add(p)
        chain[name] = bones.get(p)

    for i in bones:
        add(i)
    return rest, chain


def fit(model, cfg):
    width, height = cfg["size"]
    if not all(type(v) is int and 64 <= v <= 4096 for v in cfg["size"]):
        raise ValueError("Invalid reference size")
    rest, parents = skeleton(model)
    pose = cfg.get("pose", {})
    if not pose.keys() <= parents.keys():
        raise ValueError("Unknown bone in pose")
    if not set(cfg.get("lock", [])) <= parents.keys():
        raise ValueError("Unknown bone in lock")
    if not np.isfinite(cfg.get("gaze", 0)):
        raise ValueError("Invalid gaze")
    if any(np.shape(q) != (4,) or not np.isfinite(q).all() for q in pose.values()):
        raise ValueError("Expected finite XYZW rotations")
    anchors = cfg.get("anchors", {})
    names = list(cfg["marks"])
    for key, (bone, offset) in anchors.items():
        if (
            key in parents
            or key not in names
            or bone not in parents
            or np.shape(offset) != (3,)
            or not np.linalg.norm(offset) < 1
        ):
            raise ValueError("Invalid bone-relative anchor")
    target = np.asarray(list(cfg["marks"].values()), float)
    if (
        len(names) < 6
        or not set(names) <= parents.keys() | anchors.keys()
        or target.shape != (len(names), 2)
        or not np.isfinite(target).all()
        or not ((target >= 0) & (target <= [width, height])).all()
        or np.linalg.matrix_rank(target - target.mean(0)) < 2
    ):
        raise ValueError("Supply six or more distributed humanoid landmarks")
    focus = rest["hips"].copy()
    active = [
        k
        for k in ADJUST
        if k in parents and cfg.get("adjust", True) and k not in cfg.get("lock", [])
    ]
    base = {
        k: Rotation.from_quat(pose.get(k, [0, 0, 0, 1])).as_matrix() for k in parents
    }

    def project(params):
        yaw, pitch, roll, scale, cx, cy = params[:6]
        local = base.copy()
        for k, d in zip(active, params[6:].reshape(-1, 3), strict=True):
            local[k] = base[k] @ Rotation.from_rotvec(d, degrees=True).as_matrix()
        points, world = {}, {}
        for k, p in parents.items():
            points[k] = (
                rest[k] if p is None else points[p] + world[p] @ (rest[k] - rest[p])
            )
            world[k] = local[k] if p is None else world[p] @ local[k]
        for key, (bone, offset) in anchors.items():
            points[key] = points[bone] + world[bone] @ offset
        view = Rotation.from_euler(
            "YXZ", [yaw, -pitch, -roll], degrees=True
        ).as_matrix()
        projected = (np.array([points[k] for k in names]) - focus) @ view
        return projected[:, :2] * [scale, -scale] + [cx, cy], local

    scale = height / 1.8
    initial = np.r_[
        0.0, 0.0, 0.0, scale, width / 2, height * 0.43, np.zeros(3 * len(active))
    ]

    def residual(params):
        error = (project(params)[0] - target) * 1536 / height
        return np.r_[error.ravel(), params[:3] * [3.4, 2.6, 2.4], params[6:] * 1.6]

    bounds = np.repeat(12.0, len(initial) - 6)
    solution = least_squares(
        residual,
        initial,
        loss="soft_l1",
        f_scale=16,
        max_nfev=100,
        bounds=(
            np.r_[-65, -28, -22, scale * 0.52, 0, 0, -bounds],
            np.r_[65, 28, 22, scale * 1.55, width, height, bounds],
        ),
    )
    if not solution.success:
        raise ValueError("Pose fitting did not converge")
    framed = solution.x.copy()
    # Add optional breathing room around the reference for cropped props and hair.
    margin = cfg.get("margin", 0)
    if not 0 <= margin < 0.25:
        raise ValueError("Invalid camera margin")
    framed[3:6] = framed[3:6] * (1 - 2 * margin) + np.array([0, width, height]) * margin
    yaw, pitch, roll, scale, cx, cy = framed[:6]
    final, rotations = project(framed)
    adjusted = {
        k: Rotation.from_matrix(rotations[k]).as_quat().tolist()
        for k in parents
        if k in pose or k in active
    }

    def error(p):
        return float(np.linalg.norm(p - target, axis=1).mean())

    return {
        "size": cfg["size"],
        "focus": focus.tolist(),
        "views": {
            "match": [
                yaw,
                pitch,
                "",
                1,
                scale,
                cx,
                cy,
                cfg.get("gaze", 0),
                roll,
                adjusted,
                anchors,
            ]
        },
        "initialPx": error(project(initial)[0]),
        "meanPx": error(final),
        "projected": dict(zip(names, final.tolist(), strict=True)),
    }


def verify(path, cfg, fit):
    actual = load(Path(str(path) + ".match.bones.json"))
    errors = {
        k: float(np.linalg.norm(np.subtract(actual[k], v)))
        for k, v in cfg["marks"].items()
    }
    drift = max(
        np.linalg.norm(np.subtract(actual[k], v)) for k, v in fit["projected"].items()
    )
    if not np.isfinite([drift, *errors.values()]).all() or drift > 0.5:
        raise ValueError(f"Pose projection mismatch: {drift:.3f}px")
    return {
        "meanPx": float(np.mean(list(errors.values()))),
        "byBonePx": errors,
        "projectionDriftPx": float(drift),
    }


if __name__ == "__main__":
    import shutil

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "marks", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cfg = load(args.marks)
    camera = fit(Glb(args.model), cfg)
    args.output.mkdir(parents=True, exist_ok=False)
    path = args.output / "Reference.vrm"
    shutil.copyfile(args.model, path)
    render(camera, args.output, "camera", [path], camera["views"])
    report = verify(path, cfg, camera)
    (args.output / "alignment.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )
    print(camera["initialPx"], report["meanPx"])
