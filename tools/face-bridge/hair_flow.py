"""Fit editable hair guides from an annotated reference to a signed Ivory VRM."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from merge_face import vertex_normals
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, shortest_path
from style import load
from transfer import digest, write


def trace(image, cfg):
    x, top = cfg["traceStart"]
    last = cfg["traceEnd"]
    if not (0 <= top < last < len(image) and 0 < x < image.shape[1]):
        raise ValueError("Invalid streak guide")
    path = []
    for y in range(top, last + 1):
        ink = (image[y, :, 1] < 125) & (image[y, :, 3] > 160)
        intervals = np.flatnonzero(np.diff(np.r_[False, ink, False])).reshape(-1, 2)
        options = [
            (l, r)
            for l, r in intervals
            if 1 <= r - l <= 18 and abs(0.5 * (l + r) - x) <= 3
        ]
        if options:
            l, r = min(options, key=lambda ab: abs(sum(ab) * 0.5 - x))
            x = (l + r) * 0.5
            path.append([x, y, r - l])
    if len(path) < 0.9 * (last - top + 1):
        raise ValueError("Lost graphite streak")
    path = np.asarray(path, float)
    path[:, [0, 2]] = gaussian_filter1d(path[:, [0, 2]], 1.8, axis=0)
    path[:, :2] = (path[:, :2] - cfg["anchor"]) * cfg["pixelScale"] + cfg[
        "renderAnchor"
    ]
    path[:, 2] *= cfg["pixelScale"]
    return path


def pieces(m, p):
    tri = m.view(p["indices"]).reshape(-1, 3)
    ids, loc = np.unique(tri, return_inverse=True)
    i = loc.reshape(-1, 3)
    count, l = connected_components(
        coo_matrix(
            (np.ones(i.size), (i.ravel(), np.roll(i, 1, axis=1).ravel())),
            shape=(len(ids),) * 2,
        ),
        directed=False,
    )
    for k in range(count):
        yield ids[l == k], tri[l[i[:, 0]] == k]


def rings(ids, tri):
    t = np.searchsorted(ids, tri)
    graph = coo_matrix(
        (np.ones(t.size), (t.ravel(), np.roll(t, 1, axis=1).ravel())),
        shape=(len(ids),) * 2,
    )
    g = shortest_path(
        graph, directed=False, unweighted=True, indices=len(ids) - 2
    ).astype(int)
    r = [ids[g == j] for j in range(1, g.max())]
    if g[-1] != g.max() or len(set(map(len, r))) != 1 or len(r) < 5:
        raise ValueError("Expected capped tubular strand")
    return np.stack(r)


def span_mm(image):
    # Shoulder-to-waist sample. Ignore fine, isolated flyaways in the outer 1%.
    band = image[270:640]
    columns = np.nonzero(
        (band[:, :, 0] > 146) & (band[:, :, 1] > 115) & (band[:, :, 3] > 128)
    )[1]
    if len(columns) < 5000:
        raise ValueError("Insufficient pale hair samples")
    left, right = np.percentile(columns, [1, 99])
    return [float(512 - left), float(right - 512)]


def project(points):
    # The trace camera in ivory-flow-camera.json, millimetres.
    yaw, pitch, roll = np.radians([19, 5, 12])
    c, s = np.cos(yaw), np.sin(yaw)
    right = np.array([c, 0, -s])
    up = np.array([-s * np.sin(pitch), np.cos(pitch), -c * np.sin(pitch)])
    basis = np.stack(
        [
            right * np.cos(roll) - up * np.sin(roll),
            -right * np.sin(roll) - up * np.cos(roll),
        ]
    )
    return (points - [0, 1484, 35]) @ basis.T * 2.6 + [420, 590]


def ramp(x, a=0, b=1):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3.0 - 2.0 * t)


def shape(key, i, c, cfg, trace_data):
    # Displacements are in the rig's rest frame. The pinned scalp is never translated.
    u = np.linspace(0, 1, len(c))
    out = c.copy()
    x, y, _z = c.T
    width = np.ones_like(u)
    f = ramp(u, 0.13, 0.86)
    end = ramp(u, 0.65, 1)
    if (key, i) in [(16, 0), (12, 0), (12, 1), (15, 0)]:
        sx, sy = project(c).T
        tx, ty, tw = trace_data.T
        # Keep both underlying pale pieces on either side of the dark strand.
        inset = {(16, 0): 0, (12, 0): -20, (12, 1): 19, (15, 0): -27}[key, i]
        goal = np.interp(sy, ty, tx) + inset * (1 - end)
        out[:, 0] += np.clip((goal - sx) * cfg["strokeGain"] / 2.49, -17, 28) * ramp(
            u, 0, 0.3
        )
        out[:, 0] -= ramp(u, 0.5, 1) * 9
        out[:, 1] += ramp(u, 0.33, 0.91) * (1495 - y[-1])
        out[:, 2] += f * (3.2 if key == 16 else 1)
        width *= 1.0 - 0.52 * ramp(u, 0.57, 0.95)
        if key == 16:
            width *= np.clip(np.interp(sy, ty, tw) / 33.0, 0.7, 1.13) * 0.95
        if key == 15:
            out[:, 0] = np.interp(u, [0, 0.4, 0.7, 1], [23, 22, 14, -4])
            out[:, 1] = np.interp(u, [0, 0.4, 0.7, 1], [1604, 1555, 1529, 1504])
            out[:, 2] -= 6 * (1 - f)
        if key == 12 and i == 1:
            width *= 1 - 0.25 * ramp(u, 0.42, 0.82)
            out[:, 0] -= ramp(u, 0.34, 0.77) * 5
        if key == 16:
            out[:, 2] += 1.6 * np.sin(u * np.pi) - ramp(u, 0.62, 1) * 5
            out[:, 0] += 4 * np.sin(np.pi * u) ** 2
            out[:, 1] += 2 * end
            width *= np.interp(
                u,
                [0, 0.19, 0.34, 0.49, 0.61, 0.72, 0.86, 1],
                [1, 0.76, 0.85, 1.18, 1.56, 1.71, 1.32, 1.05],
            )
            out[:, 0] += np.interp(
                u, [0, 0.13, 0.33, 0.64, 0.83, 1], [0, 2.7, 1.5, 2.2, 3.2, 1.4]
            )
    elif key in (12, 13, 15, 16):
        # Individual end targets keep clear of the upper lashes and respirator.
        moves = {
            (12, 2): (2, 4, 1, 0.79),
            (12, 3): (4, 5, 1, 0.93),
            (12, 4): (-3, 4, 3, 1.12),
            (13, 0): (3, 8, 2, 0.9),
            (13, 1): (5, -7, 2, 1.1),
            (13, 2): (6, 8, 2, 0.93),
            (15, 1): (-3, 4, 2, 0.7),
            (15, 2): (3, 1, 1, 0.72),
            (15, 3): (-6, 4, 1, 0.65),
            (15, 4): (-7, 3, 3, 0.7),
            (15, 5): (-2, 3, 2, 0.77),
            (15, 6): (5, 7, 1, 0.74),
            (15, 7): (-5, 6, 0, 0.7),
            (15, 8): (-9, 3, 0, 0.87),
            (15, 11): (9, 5, 0, 0.74),
            (16, 1): (-7, -4, 13, 1.15),
            (16, 2): (6, 6, 4, 0.87),
        }
        if (key, i) in moves:
            dx, dy, dz, w = moves[key, i]
            out += np.outer(0.64 * f + 0.36 * end, [dx, dy, dz])
            width *= 1 + (w - 1) * f - 0.22 * end
            if key == 12 and i == 4:
                out[:, 0] -= 6 * np.sin(u * np.pi) ** 2 + end * 3
                out[:, 1] += end * 4
    elif key == 32:
        if 1 <= i <= 3:
            out[:, 2] += np.sin(np.pi * u) ** 2 * 5.0
            width *= 1 - 0.135 * np.sin(np.pi * u)
        if i >= 4:
            out += np.outer(f, [(i - 5) * 2, 1, 3])
            width *= 1 - 0.24 * f
    else:
        # Separate alternating outer ribbons while keeping the skin weights and roots.
        a, b = cfg["flares"]
        side = np.sign(x)
        left, right = cfg["targetMm"]
        flare = np.where(
            x < 0, np.clip(left / 422 - 1, 0, a), np.clip(right / 465 - 1, 0, b)
        )
        reach = ramp(abs(x), 90, 320) * ramp(u, 0, 0.4)
        wave = np.sin(np.pi * u * 2.1 + i * 1.87) * f
        out[:, 0] += reach * (x * flare + side * wave * 19)
        out[:, 1] += reach * (16 + wave * 26 + end * (19 if i % 2 else -6))
        out[:, 2] -= f * (7 + wave * 7)
        width *= 1 - 0.16 * f - 0.25 * end
        if key == 24:
            out[:, 1] += np.sin(u * np.pi * 2.7) * ramp(u, 0.1, 0.4) * (18 + 4 * i)
            out[:, 2] -= 20 * np.sin(np.pi * u) ** 2
            width *= 1 - 0.12 * f
        if key in (23, 25):
            out[:, 2] -= end * ((i % 3) * 17)
            width *= 1 - 0.19 * end
    return out, width


def layers(model, cfg):
    mats = model.json["materials"]
    out = {}
    for mesh in model.json["meshes"]:
        for p in mesh["primitives"]:
            name = mats[p["material"]]["name"]
            for key, value in cfg["names"].items():
                if name == value:
                    if int(key) in out or p.get("targets") or p.get("mode", 4) != 4:
                        raise ValueError("Ambiguous hair mesh")
                    out[int(key)] = p
    if len(out) != len(cfg["names"]):
        raise ValueError("Missing hair surface")
    return out


def prepare(model, cfg, streak, root):
    jobs = []
    for key, p in layers(model, cfg).items():
        xyz = model.view(p["attributes"]["POSITION"]).astype(float) * 1000
        for i, (ids, tri) in enumerate(pieces(model, p)):
            loop = rings(ids, tri)
            c = xyz[loop].mean(1)
            target, w = shape(key, i, c, cfg, streak)
            if np.array_equal(target, c) and np.all(w == 1):
                continue
            offsets = xyz[loop] - c[:, None]
            # The local index order preserves the donor UV seam and cap winding.
            order = np.r_[loop.ravel(), ids[-2:]]
            order_map = np.empty(len(xyz), int)
            order_map[order] = np.arange(len(order))
            jobs.append(
                {
                    "name": f"Lock_{key}_{i:02}",
                    "key": key,
                    "ids": order.tolist(),
                    "original": c.tolist(),
                    "points": target.tolist(),
                    "radii": w.tolist(),
                    "offsets": offsets.tolist(),
                    "triangles": order_map[tri].tolist(),
                }
            )
            if key == 23 and i in (0, 2, 3, 5):
                u = np.linspace(0, 1, len(c))
                wing = c.copy()
                dx = {0: 123, 2: 76, 3: -3, 5: -99}[i]
                reach = ramp(u, 0, 0.51)
                wing[:, 0] = (
                    c[0, 0] + (dx - c[0, 0]) * reach + np.sin(u * 8 + i) * reach * 16
                )
                wing[:, 1] = np.interp(
                    u,
                    [0, 0.3, 0.6, 0.88, 1],
                    [c[0, 1], 1310, 1135, 985 + i * 6, 960 + i * 5],
                )
                wing[:, 2] = (
                    np.interp(
                        u, [0, 0.31, 0.62, 0.87, 1], [c[0, 2], -154, -148, -172, -154]
                    )
                    - i * 3
                )
                wing[:, 0] += ramp(u, 0.78, 1) * (39 if i < 3 else -26)
                jobs.append(
                    {
                        **jobs[-1],
                        "name": f"Lock_23_under{i}",
                        "points": wing.tolist(),
                        "radii": (1.36 - 0.66 * ramp(u, 0.53, 0.94)).tolist(),
                        "extra": True,
                    }
                )
            if key == 12 and i == 0:
                # An ivory underlayer closes the gap where the dark sweep moves sideways.
                u = np.linspace(0, 1, len(c))
                for j, (bend, tip, w, dz) in enumerate(
                    [(-4, 1521, 0.96, -1), (-15, 1533, 0.69, -4), (-32, 1540, 0.84, -7)]
                ):
                    wing = c.copy()
                    wing[:, 0] = np.interp(
                        u,
                        [0, 0.23, 0.54, 0.84, 1],
                        [-6, -4 - 6 * j, 1 + j * -13, bend - 3, bend - 10],
                    )
                    wing[:, 1] += ramp(u, 0.24, 0.9) * (tip - c[-1, 1])
                    wing[:, 2] += dz + 4 * np.sin(u * np.pi)
                    jobs.append(
                        {
                            **jobs[-1],
                            "name": f"Lock_12_inner{j}",
                            "points": wing.tolist(),
                            "radii": (w * (1 - 0.29 * ramp(u, 0.7, 1))).tolist(),
                            "extra": True,
                        }
                    )
            wisps = {
                (15, 2): [-7, 6, 2],
                (15, 5): [-14, -3, 0],
                (15, 6): [6, -7, 2],
                (15, 11): [-4, 14, 9],
                (27, 3): [-36, 44, -12],
                (28, 1): [22, 54, 16],
            }
            if (key, i) in wisps:
                wing = target + np.outer(
                    ramp(np.linspace(0, 1, len(c)), 0.05, 0.97), wisps[key, i]
                )
                jobs.append(
                    {
                        **jobs[-1],
                        "name": jobs[-1]["name"] + "_veil",
                        "points": wing.tolist(),
                        "radii": (w * 0.45).tolist(),
                        "extra": True,
                    }
                )
    write(root / "guides.json", jobs)
    return jobs


def install(model, cfg, jobs, root):
    groups = layers(model, cfg)
    records = []
    with np.load(root / "locks.npz", allow_pickle=False) as result:
        for key, p in groups.items():
            attrs = p["attributes"]
            tri = model.view(p["indices"]).astype(np.int32).reshape(-1, 3)
            ids, indices = np.unique(tri, return_inverse=True)
            tri = indices.reshape(-1, 3).astype(np.int32)
            data = {name: model.view(idx)[ids].copy() for name, idx in attrs.items()}
            total = len(ids)
            for job in jobs:
                if job["key"] != key:
                    continue
                loc = np.searchsorted(ids, job["ids"])
                values = result[job["name"]]
                if not np.isfinite(values).all():
                    raise ValueError("Non-finite hair")
                if job.get("extra"):
                    tri = np.vstack(
                        [tri, np.array(job["triangles"]) + len(data["POSITION"])]
                    )
                    for k, buf in data.items():
                        data[k] = np.vstack(
                            [buf, values if k == "POSITION" else buf[loc]]
                        )
                else:
                    data["POSITION"][loc] = values
            xyz = data["POSITION"]
            norms = vertex_normals(xyz, tri)
            data["NORMAL"] = norms
            if not np.isfinite(norms).all() or not np.allclose(
                data["WEIGHTS_0"].sum(1), 1, atol=0.0001
            ):
                raise ValueError("Broken strand weights or normals")
            for name, buf in data.items():
                old = model.json["accessors"][attrs[name]]
                attrs[name] = model.accessor(
                    buf, old["type"], old["componentType"], name == "POSITION", 34962
                )
            p["indices"] = model.accessor(tri.ravel(), "SCALAR", 5125, False, 34963)
            records.append(
                {
                    "group": key,
                    "sourceVertices": total,
                    "vertices": len(xyz),
                    "triangles": len(tri),
                }
            )
    return records


def tune(model, cfg):
    ext = model.json["extensions"]["VRMC_springBone"]
    changed = []
    for spring in ext["springs"]:
        if spring.get("name") not in cfg["chains"]:
            continue
        chain = spring["joints"][:-1]
        if not spring.get("colliderGroups") or len(chain) != 10:
            raise ValueError("Unrecognized spring")
        for j, u in zip(chain, np.linspace(0, 1, len(chain)), strict=True):
            j.update(
                stiffness=round(float(3.25 - 1.32 * u), 4),
                dragForce=round(float(0.66 - 0.19 * u), 4),
                hitRadius=round(float(0.021 - 0.008 * u), 5),
            )
        changed.append(spring["name"])
    if sorted(changed) != sorted(cfg["chains"]):
        raise ValueError("Missing spring")
    return changed


def verify(before, after, cfg):
    if not after.bin.startswith(before.bin):
        raise ValueError("Source binary changed")
    orig = layers(before, cfg)
    updated = layers(after, cfg)
    tune(before, cfg)
    for k, p in updated.items():
        xyz = after.view(p["attributes"]["POSITION"])
        ind = after.view(p["indices"]).ravel()
        if len(ind) % 3 or ind.max() >= len(xyz) or not np.isfinite(xyz).all():
            raise ValueError("Broken strand indices")
        if len(np.unique(ind)) != len(xyz):
            raise ValueError("Unused strand vertices")
        for field in ("attributes", "indices"):
            p[field] = copy.deepcopy(orig[k][field])
    for field in ("accessors", "bufferViews"):
        after.json[field] = after.json[field][: len(before.json[field])]
    after.json["buffers"] = before.json["buffers"]
    if after.json != before.json:
        raise ValueError("Unrelated change")


def build(source, art, profile, out, blender):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    if (
        cfg["version"] != 1
        or digest(source) not in cfg["models"].values()
        or digest(art) != cfg["art"]
    ):
        raise ValueError("Unreviewed reference or model")
    if not 0 <= cfg["strokeGain"] <= 1 or not all(0 <= f <= 0.2 for f in cfg["flares"]):
        raise ValueError("Unsafe fit strength")
    model = Glb(source)
    with Image.open(art) as image:
        rgba = np.array(image.convert("RGBA"))
        streak = trace(rgba, cfg)
        cfg["targetMm"] = span_mm(rgba)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        jobs = prepare(model, cfg, streak, root)
        subprocess.run(
            [
                blender,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python",
                str(Path(__file__).with_name("hair_blender.py").resolve()),
                "--",
                str(root),
            ],
            check=True,
            timeout=240,
        )
        records = install(model, cfg, jobs, root)
        chains = tune(model, cfg)
        result = root / "Hair.vrm"
        model.save(result)
        verify(Glb(source), Glb(result), cfg)
        out.mkdir(parents=True)
        for filename in ("Hair.blend", "Hair.vrm", "guides.json"):
            shutil.copyfile(root / filename, out / filename)
        write(
            out / "hair.json",
            {
                "art": digest(art),
                "source": digest(source),
                "result": digest(result),
                "profile": digest(profile),
                "layers": records,
                "springs": chains,
                "locks": len(jobs),
                "stroke": streak.round(3).tolist(),
                "targetMm": cfg["targetMm"],
            },
        )
        print(out, len(jobs), "Bezier guides")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "art", "profile", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--blender", default="blender")
    opts = parser.parse_args()
    build(opts.source, opts.art, opts.profile, opts.output, opts.blender)
