"""Fit Ivory's lash corners and crease, preparing the face for projected bangs."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from lines import apply, raw, rgba, slots
from merge_face import vertex_normals
from style import RENDER, load
from transfer import digest, write

# Corresponding eyelash control points on the reviewed shared face mesh.
ANCHORS = [
    [3345, 3344, 3348, 3352, 3359, 3365, 3370, 3375, 3381, 3382],
    [3400, 3401, 3404, 3409, 3415, 3421, 3426, 3431, 3437, 3438],
]
SWATCHES = [160, 480, 800]


def controls(cfg, sha):
    if cfg["version"] != 1 or sha not in cfg["source"].values():
        raise ValueError("Expected a reviewed Ivory portrait")
    for name, low, high in [
        ("tipMm", 4, 8),
        ("wingMm", 4, 10),
        ("creaseMm", 0.2, 0.72),
        ("staticShade", 0, 1),
    ]:
        if not low <= cfg[name] <= high:
            raise ValueError(name)


def strip(center, width):
    tangent = np.gradient(center[:, :2], axis=0)
    normal = np.c_[-tangent[:, 1], tangent[:, 0], np.zeros(len(center))]
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
    offset = normal * width[:, None] * 0.5
    return np.stack((center + offset, center - offset), axis=1).reshape(-1, 3)


def ribbons(pos, cfg):
    """Evaluate each strip on the deformed lash in its own local frame."""
    result = []
    for side, indices in zip((1, -1), ANCHORS, strict=True):
        scale = np.array([side, 1, 1])
        xyz = (pos[indices] * 1000 - [0, 1510, 0]) * scale
        inside, mid, *_, outer, corner = xyz
        closed = np.clip(-inside[1] / 11.0, 0.0, 1.0)
        t = np.linspace(0, 1, 10)
        root = (
            0.58 * inside
            + 0.42 * mid
            + [2.13 + 0.82 * closed, 1.33 - 1.62 * closed, -0.81 + 1.54 * closed]
        )
        tip = root + [
            -cfg["tipMm"] - 1.35 + 1.7 * closed,
            -8.10 + 9.78 * closed,
            2.09 + 0.49 * closed,
        ]
        center = root + (tip - root) * t[:, None]
        center[:, 1] += np.sin(t * np.pi) * (0.96 - 1.29 * closed)
        center[:, 2] += (-0.48 + 0.75 * closed) * np.sin(t * np.pi)
        center += (
            (1 - t[:, None]) ** 3 * np.array([1.45, 0.64, -0.55]) * (1 - 0.5 * closed)
        )
        center[:, 1] -= closed * (1.16 * (1 - t) ** 2 + 0.13 - 0.31 * np.sin(t * np.pi))
        width = (1 - t) ** 0.84 * (2.26 - 0.78 * closed)
        hook = strip(center, 0.06 + width * (1 - 0.46 * closed * (1 - t) ** 5))

        # Smooth the arc through six upper-row landmarks without overshooting.
        row = xyz[2:8].copy()
        row[:, 1] += np.array([-1.3, 0.33, 1.1, 1.0, 0.06, -1.68]) + closed * np.array(
            [1.65, 0.35, -0.46, -0.44, -0.18, 0]
        )
        row[:, 2] += 0.43
        t = np.linspace(0, 1, 31)
        for _ in range(2):
            row[1:-1] = 0.2 * row[:-2] + 0.6 * row[1:-1] + 0.2 * row[2:]
        center = np.stack(
            [np.interp(0.22 + t * 4.33, np.arange(6), a) for a in row.T], axis=1
        )
        center[1:-1] = 0.25 * center[:-2] + 0.5 * center[1:-1] + 0.25 * center[2:]
        fold = strip(center, 0.035 + cfg["creaseMm"] * np.sin(np.pi * t) ** 0.56)

        root = 0.65 * outer + 0.35 * corner + [-2.55, -0.28, 1.37]
        t = np.linspace(0, 1, 12)
        center = (
            root + np.c_[t * (cfg["wingMm"] + 2.25), t * (1.3 + 2.92 * t), -t * 2.65]
        )
        wing = strip(center, 0.055 + 1.96 * (1 - t) ** 1.17)
        for points in [hook, fold, wing]:
            result.append((points * scale + [0, 1510, 0]) * 0.001)
    return result


def topology(parts, start):
    faces = []
    uv = []
    for i, band in enumerate(parts):
        for j in range(0, len(band) - 2, 2):
            a = start + j
            faces.extend(
                [[a, a + 1, a + 2], [a + 1, a + 3, a + 2]]
                if i < 3
                else [[a, a + 2, a + 1], [a + 1, a + 2, a + 3]]
            )
        for s in np.linspace(-1, 1, len(band) // 2):
            uv.extend([[(SWATCHES[i % 3] + 96 * s) / 1024, 210 / 256]] * 2)
        start += len(band)
    return np.array(faces), np.array(uv)


def sculpt(m, cfg):
    doc = m.json
    node = doc["extensions"]["VRMC_vrm"]["expressions"]["preset"]["blink"][
        "morphTargetBinds"
    ][0]["node"]
    primitives = doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"]
    (liner,) = [p for p in primitives if p["material"] == 5]
    attrs = liner["attributes"]
    targets = liner["targets"]
    if any(p["attributes"] != attrs or p["targets"] != targets for p in primitives):
        raise ValueError("Expected shared face vertices")
    pos = m.view(attrs["POSITION"]).copy()
    if len(pos) != 4046 or len(targets) != 71:
        raise ValueError("Incorrect face layout")
    parts = ribbons(pos, cfg)
    triangles, uv = topology(parts, len(pos))
    appended = np.concatenate(parts)
    local = triangles - len(pos)
    normals = vertex_normals(appended, local)
    newidx = np.r_[m.view(liner["indices"]).ravel(), triangles.ravel()]
    liner["indices"] = m.accessor(newidx, "SCALAR", 5125, False, 34963)

    def extend(index, values, bounds=False):
        accessor = doc["accessors"][index]
        full = np.vstack((m.view(index), values))
        if not np.isfinite(full).all():
            raise ValueError("Invalid lash data")
        return m.accessor(
            full, accessor["type"], accessor["componentType"], bounds, 34962
        )

    updated = {
        "POSITION": extend(attrs["POSITION"], appended, True),
        "TEXCOORD_0": extend(attrs["TEXCOORD_0"], uv),
        "NORMAL": extend(attrs["NORMAL"], normals),
    }
    for key in ("JOINTS_0", "WEIGHTS_0"):
        skin = m.view(attrs[key])[np.array(ANCHORS).ravel()]
        if not np.all(skin == skin[0]):
            raise ValueError("Lash anchors require rigid head weights")
        updated[key] = extend(attrs[key], np.tile(skin[0], (len(uv), 1)))
    newtargets = []
    for target in targets:
        moved = pos + m.view(target["POSITION"])
        points = np.concatenate(ribbons(moved, cfg))
        new = {"POSITION": extend(target["POSITION"], points - appended, True)}
        if "NORMAL" in target:
            new["NORMAL"] = extend(
                target["NORMAL"], vertex_normals(points, local) - normals
            )
        newtargets.append(new)
    for p in primitives:
        p.update(attributes=updated, targets=newtargets)
    return {"vertices": len(uv), "triangles": len(triangles), "morphs": len(newtargets)}


def check_map(group, old, new):
    if old.shape != new.shape:
        raise ValueError("Unexpected atlas size")
    changed = np.any(old != new, axis=2)
    if group == "fringeSkin":
        if changed[575:].any() or np.any(old[:, :, 3] != new[:, :, 3]):
            raise ValueError("Unexpected skin or coverage edit")
    elif changed[118:180].any() or changed[242:].any():
        raise ValueError("Lower lash changed")
    if not changed.any():
        raise ValueError("Empty layer")
    return int(changed.sum())


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    sha = digest(source)
    controls(cfg, sha)
    m = Glb(source)
    stats = sculpt(m, cfg)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        jobs = []
        for i, group in [(2, "fringeSkin"), (5, "fringeLine")]:
            refs = slots(m.json["materials"][i], group)
            idx = refs[0]["index"]
            if any(r["index"] != idx for r in refs):
                raise ValueError("Expected shared color maps")
            (root / f"{i}.png").write_bytes(raw(m, idx))
            jobs.append(
                {"group": group, "indices": [i], "original": idx, "uniforms": {}}
            )
        (root / "clean.png").write_bytes(raw(m, 4))
        write(
            root / "jobs.json",
            {"jobs": jobs, "controls": {"staticShade": cfg["staticShade"]}},
        )
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=150
        )
        records = apply(m, root, jobs, {})
        result = root / "Fringe.vrm"
        m.save(result)
        reopened = Glb(result)
        if (
            reopened.json != m.json
            or not reopened.bin.startswith(m.bin)
            or not reopened.bin.startswith(Glb(source).bin)
        ):
            raise ValueError("Invalid round trip")
        for record in records:
            record["changedPixels"] = check_map(
                record["group"],
                rgba(raw(reopened, record["old"])),
                rgba(raw(reopened, record["new"])),
            )
        out.mkdir(parents=True)
        shutil.copyfile(result, out / result.name)
        write(
            out / "fringe.json",
            {
                "source": sha,
                "profile": digest(profile),
                "result": digest(result),
                "geometry": stats,
                "layers": records,
            },
        )
        print(out, stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "profile", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    build(args.source, args.profile, args.out)
