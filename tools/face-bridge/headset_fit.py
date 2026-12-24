"""Resculpt verified Headset copies or rebalance the stage 20 jaw."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from pathlib import Path

import lines
import numpy as np
from fit_reference import Glb
from headset_surface import low_jaw, neon_face, rear_cheek, round_cheek, sculpt_edge, upper_cheek
from jaw import boundary, crosses
from lines import raw
from style import RENDER, load
from transfer import digest, write

SOURCES = {
    "6ab02c14e2fb569415d70a78f758f504811798e87e61c9f22b01d508b95f5b4c",
    "30743f4f799f1e249f778dfa7784a83cb541f14673506cea72d5b5d34312920a",
}
JAW_SOURCES = {
    "121d07ffd4533dec689a37e2ae320ab18d0ceb254b54501cb9aa4a2d8c8c111e",
    "64216d3e137b415f9e669715a0ff93d922713a6b7df01f2119d6020ad2425091",
}
CONTOUR_SOURCES = {
    "c649e945eb91b18a7ad714e07494eeb3ec9cbda978c4863776dd5c7586c49b34",
    "4170c38d4727c3225f022eaa7b21dcbfcddf259d4283636a2e300322747abf95",
}
LIMITS = {"cheek": 5, "inset": 2.5, "lid": 1.8, "chin": 4, "nose": 3, "mouth": 0.13}
SMILE_SOURCES = {
    "97284e8fec13a26dc0f0afdf35c68dee1bff9b14245164c8f23336b539832ea3",
    "585131c12cfd87fc1367649fe96b2dc456fd89ded095b3077b266624c5f90087",
}
MANDIBLE_SOURCES = {
    "1246f156f177ace0b6f6a05b48fc93b602e99071955a9d99346465c1ec1b5fc5",
    "a00fa2f36badf665280bb9b884242d2561630872a6217aad5d68536a328b8a26",
}


CHEEK_SOURCES = {
    "69c0318a0809231fa651eb2616f8542167c2f402b07ae9628c7b7ec44d976771",
    "5d6a66169e2263bb3294f52a9340e9a04d24714f62ce9c98555d030f9c8db972",
}


ROUND_SOURCES = {
    "fb86b590b25e0cb1957fc5adc8feec6a3a6415b9c74a71571194dd19fcbe6285",
    "f302601a0cbe3db33afd86f099e80f762d23627eae14360af7408a1a73a40891",
}


EDGE_SOURCES = {
    "7d313837ce55a4e1719776d7c3e88ca0429127fe529b60bbfb1e52801d8f028e",
    "e670e3e3fdc3444a941fc55a480b852224739dfc50e37b84a2ad2b0fd0b816d6",
}


NEON_SOURCES = {
    "e4b438bb41394496a7653293e2fb758e82ada81865b055604111abb5a38dcc12",
    "caa0e580e42fe5eb5344a1c7e015dfacfdc5a489ceb36cffb4249cc5f49b9517",
}


UPPER_SOURCES = {
    "dbae4adc63ef214d2cbb997eeb15be8437d5c29accbd477bd9894fc2d990366a",
    "5723d300b54f29d392a3c18af863cc3e36afc0e5d3c2f9282d7eb8eaeb0c5113",
}


def controls(cfg):
    strengths = {8: "edgeStrength", 9: "neonStrength", 10: "upperStrength"}
    if cfg["version"] in strengths:
        key = strengths[cfg["version"]]
        if (
            set(cfg) != {"version", key}
            or type(cfg[key]) not in (int, float)
            or not 0.65 <= cfg[key] <= 1
        ):
            raise ValueError(f"Invalid {key} profile")
        return {key: cfg[key], "preposed": True}
    if cfg["version"] == 7:
        if (
            set(cfg) != {"version", "roundness"}
            or type(cfg["roundness"]) not in (int, float)
            or not 0.9 <= cfg["roundness"] <= 1.35
        ):
            raise ValueError("Invalid cheek curve profile")
        return {"roundness": cfg["roundness"], "preposed": True}
    if cfg["version"] == 6:
        if set(cfg) != {"version", "rearPull"} or not 0.9 <= cfg["rearPull"] <= 1.05:
            raise ValueError("Invalid rear cheek profile")
        return {"rearPull": cfg["rearPull"], "preposed": True}
    if cfg["version"] == 5:
        if (
            set(cfg) != {"version", "jawTaper", "underLift", "lowDegrees"}
            or not 2 <= cfg["jawTaper"] <= 4
            or not 1 <= cfg["underLift"] <= 4
            or not 8 <= cfg["lowDegrees"] <= 11
        ):
            raise ValueError("Invalid mandible profile")
        return {k: cfg[k] for k in ("jawTaper", "underLift", "lowDegrees")}
    if cfg["version"] == 4:
        if (
            set(cfg) != {"version", "lipShift", "centerLift", "cornerTilt"}
            or not 1.1 <= cfg["lipShift"] <= 2.2
            or not 0.45 <= cfg["centerLift"] <= 1.4
            or not 0.1 <= cfg["cornerTilt"] <= 0.85
        ):
            raise ValueError("Invalid lip profile")
        return {k: cfg[k] for k in ("lipShift", "centerLift", "cornerTilt")}
    if cfg["version"] == 3:
        if (
            set(cfg) != {"version", "cheekTrim", "chinDrop"}
            or not 2 <= cfg["cheekTrim"] <= 4
            or not 1 <= cfg["chinDrop"] <= 1.8
        ):
            raise ValueError("Invalid cheek profile")
        return {key: cfg[key] for key in ("cheekTrim", "chinDrop")}
    if cfg["version"] == 2:
        if set(cfg) != {"version", "jawFill"} or not 0.5 <= cfg["jawFill"] <= 1.1:
            raise ValueError("Invalid jaw profile")
        return {"jawFill": cfg["jawFill"]}
    if cfg["version"] != 1 or any(
        not 0 <= cfg[k] <= limit for k, limit in LIMITS.items()
    ):
        raise ValueError("Invalid sculpt profile")
    return {k: cfg[k] for k in LIMITS}


def arrays(m):
    parts = m.json["meshes"][0]["primitives"]
    p = parts[0]
    if len(parts) != 6 or any(
        q["attributes"] != p["attributes"] or q["targets"] != p["targets"]
        for q in parts
    ):
        raise ValueError("Expected shared face streams")
    xyz = m.view(p["attributes"]["POSITION"])

    def extract(field):
        return np.stack(
            [
                m.view(q[field]) if field in q else np.zeros_like(xyz)
                for q in p["targets"]
            ]
        )

    return {
        "xyz": xyz,
        "normal": m.view(p["attributes"]["NORMAL"]),
        "dp": extract("POSITION"),
        "dn": extract("NORMAL"),
    }


def orientation(a, b, tri):
    old, new = crosses(a, tri), crosses(b, tri)
    norm = np.linalg.norm(old, axis=1)
    valid = norm > 1e-3
    ratio = (old[valid] * new[valid]).sum(1) / norm[valid] ** 2
    if ratio.min() <= 0:
        raise ValueError(
            f"Triangle inversion {ratio.min():.3f} at {np.flatnonzero(valid)[ratio.argmin()]}"
        )
    return float(ratio.min())


def validate(a, b, tri, skin):
    old, new = [v["xyz"].astype(float) * 1000 for v in (a, b)]
    delta = np.linalg.norm(new - old, axis=1)
    if not 1 < delta.max() < 6 or not all(np.isfinite(v).all() for v in b.values()):
        raise ValueError("Invalid motion or normals")
    rim = boundary(skin)
    pinned = rim[old[rim, 2] <= 20]
    if (
        not len(pinned)
        or delta[pinned].max() > 1e-4
        or delta[old[:, 2] <= -12].max() > 1e-4
    ):
        raise ValueError("Neck or back moved")
    return check_poses(a, b, tri)


def check_poses(a, b, tri):
    old, new = [v["xyz"].astype(float) * 1000 for v in (a, b)]
    delta = np.linalg.norm(new - old, axis=1)
    if not np.allclose(np.linalg.norm(b["normal"], axis=1), 1, atol=1e-5):
        raise ValueError("Bad normals")
    ratios = [orientation(old, new, tri)]
    for i, (da, db) in enumerate(zip(a["dp"], b["dp"], strict=True)):
        try:
            ratios.append(
                orientation(
                    old + da.astype(float) * 1000, new + db.astype(float) * 1000, tri
                )
            )
        except ValueError as exc:
            raise ValueError(f"Target {i}: {exc}") from exc
    return {
        "peakMm": float(delta.max()),
        "movedVertices": int((delta > 0.01).sum()),
        "minAreaRatio": min(ratios),
        "testedPoses": len(ratios),
    }


def apply(m, data, low=None):
    def push(v, bounds):
        return m.accessor(v, "VEC3", 5126, bounds, 34962)

    attrs = {"POSITION": push(data["xyz"], True), "NORMAL": push(data["normal"], False)}
    if low is not None:
        target = push(data["dp"][low], True)
        for p in m.json["meshes"][0]["primitives"]:
            p["attributes"].update(attrs)
            p["targets"][low]["POSITION"] = target
        return
    targets = [
        {"POSITION": push(p, True), "NORMAL": push(n, False)}
        for p, n in zip(data["dp"], data["dn"], strict=True)
    ]
    for p in m.json["meshes"][0]["primitives"]:
        p["attributes"].update(attrs)
        p["targets"] = targets


def verify(old, new, data, body=None):
    if not new.bin.startswith(old.bin):
        raise ValueError("Changed source buffer")
    doc = copy.deepcopy(new.json)
    if body is not None:
        for i, points in enumerate([data["xyz"], body]):
            for p, q in zip(
                doc["meshes"][i]["primitives"], old.json["meshes"][i]["primitives"], strict=True
            ):
                if not np.array_equal(new.view(p["attributes"]["POSITION"]), points):
                    raise ValueError("Reloaded cheek position mismatch")
                p["attributes"]["POSITION"] = q["attributes"]["POSITION"]
                if p != q:
                    raise ValueError("Unexpected edit outside cheek positions")
    for k, v in arrays(new).items():
        if not np.array_equal(data[k], v):
            raise ValueError("Reloaded geometry mismatch")
    for p, q in zip(
        doc["meshes"][0]["primitives"], old.json["meshes"][0]["primitives"], strict=True
    ):
        for key in ("POSITION", "NORMAL"):
            p["attributes"][key] = q["attributes"][key]
        p["targets"] = q["targets"]
    for field in ("accessors", "bufferViews"):
        doc[field] = doc[field][: len(old.json[field])]
    doc["buffers"] = old.json["buffers"]
    if doc != old.json:
        raise ValueError("Unexpected edit beyond the face streams")


def shape_cheek(points, settings):
    if "upperStrength" in settings:
        return upper_cheek(points, settings["upperStrength"])
    if "neonStrength" in settings:
        return neon_face(points, settings["neonStrength"])
    if "edgeStrength" in settings:
        return sculpt_edge(points, settings["edgeStrength"])
    if "roundness" in settings:
        return round_cheek(points, settings["roundness"])
    return rear_cheek(points, settings["rearPull"])


def join_cheek(model, before, after, triangles, settings):
    from scipy.spatial import cKDTree

    parts = model.json["meshes"][1]["primitives"]
    (pos,) = {p["attributes"]["POSITION"] for p in parts}
    body = model.view(pos).astype(float) * 1000
    fitted = shape_cheek(body, settings)
    faces = [model.view(p["indices"]).reshape(-1, 3) for p in parts]
    clothing = np.concatenate([faces[1], faces[3]])
    if not np.array_equal(body[clothing], fitted[clothing]):
        raise ValueError("Outfit moved")
    old, new = [item["xyz"].astype(float) * 1000 for item in (before, after)]
    seam = boundary(triangles[2])
    dist, match = cKDTree(body).query(old[seam])
    joined = (dist < 0.1) & (np.linalg.norm(new[seam] - old[seam], axis=1) > 0.01)
    gaps = np.linalg.norm(new[seam[joined]] - fitted[match[joined]], axis=1)
    if not len(gaps) or gaps.max() > 0.1:
        raise ValueError("Broken cheek seam")
    checks = check_poses(before, after, np.concatenate(triangles))
    checks["minBodyRatio"] = min(orientation(body, fitted, t) for t in faces)
    checks["seamPairs"] = len(gaps)
    checks["maxSeamGapMm"] = float(gaps.max())
    return (fitted * 0.001).astype("f"), checks


def validate_smile(before, after, tri, names):
    old, new = [a["xyz"].astype(float) * 1000 for a in (before, after)]
    x, y, z = old.T
    fixed = (abs(x) >= 40) | (y <= 1428) | (y >= 1460) | (z <= 43)
    if not np.array_equal(old[fixed], new[fixed]) or not np.array_equal(
        before["dp"], after["dp"]
    ):
        raise ValueError("Non-local smile or expression change")
    ratios = {}
    for name in [
        "Signature",
        "Smirk",
        "Pout",
        "Laugh",
        "TalkWarm",
        *["Fcl_MTH_" + c for c in "AIUEO"],
    ]:
        dp = before["dp"][names.index(name)].astype(float) * 1000
        if name == "TalkWarm":
            dp += 480 * before["dp"][names.index("Fcl_MTH_A")]
        ratios[name] = [
            orientation(old + w * dp, new + w * dp, tri) for w in (0.25, 0.5, 0.75, 1)
        ]
    return ratios


def bake_smile(source, root):
    model = Glb(source)
    mat = model.json["materials"][2]
    (idx,) = {s["index"] for s in lines.slots(mat, "smile")}
    jobs = [{"group": "smile", "indices": [2], "uniforms": {}, "original": idx}]
    (root / "2.png").write_bytes(raw(model, idx))
    write(root / "jobs.json", {"controls": {}, "jobs": jobs})
    subprocess.run(
        ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=180
    )
    layers = lines.apply(model, root, jobs, {})
    result = root / "skin.vrm"
    model.save(result)
    lines.verify(Glb(source), Glb(result), layers)
    old, new = [lines.rgba(raw(model, i)) for i in (idx, layers[0]["new"])]
    y, x = np.nonzero(np.any(old != new, axis=2))
    if not len(x) or (abs(x - 511.5) > 69).any() or (abs(y - 777) > 17).any():
        raise ValueError("Unexpected lip mask")
    return result, {"layers": layers, "shader": digest(RENDER / "smile.frag")}


def build(source, profile, out, blender):
    if out.exists():
        raise FileExistsError(out)
    sha = digest(source)
    settings = controls(load(profile))
    jaw = "jawFill" in settings or "cheekTrim" in settings
    parents, stage = (
        (CONTOUR_SOURCES, "20b")
        if "cheekTrim" in settings
        else (JAW_SOURCES, "20")
        if jaw
        else (SOURCES, "19")
    )
    smile = "lipShift" in settings
    if "jawTaper" in settings:
        parents, stage, jaw = MANDIBLE_SOURCES, "23", True
    if "rearPull" in settings:
        parents, stage, jaw = CHEEK_SOURCES, "25", True
    if "roundness" in settings:
        parents, stage, jaw = ROUND_SOURCES, "25b", True
    if "edgeStrength" in settings:
        parents, stage, jaw = EDGE_SOURCES, "25c", True
    if "neonStrength" in settings:
        parents, stage, jaw = NEON_SOURCES, "25d", True
    if "upperStrength" in settings:
        parents, stage, jaw = UPPER_SOURCES, "25e", True
    if smile:
        parents, stage = SMILE_SOURCES, "21"
    if sha not in parents:
        raise ValueError(f"Expected Headset stage {stage}")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source, extra = bake_smile(source, root) if smile else (source, {})
        fit(source, profile, out, blender, settings, sha, extra, jaw, smile)


def fit(source, profile, out, blender, settings, sha, extra, jaw, smile):
    m = Glb(source)
    mesh = m.json["meshes"][0]
    attrs = mesh["primitives"][0]["attributes"]
    names = mesh["extras"]["targetNames"]
    before = arrays(m)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        parts = []
        triangles = []
        for i, p in enumerate(mesh["primitives"]):
            mat = m.json["materials"][p["material"]]
            tri = m.view(p["indices"]).reshape(-1, 3)
            triangles.append(tri)
            parts.append([mat["name"], len(tri)])
            (root / f"{i}.png").write_bytes(
                raw(m, mat["pbrMetallicRoughness"]["baseColorTexture"]["index"])
            )
        tri = np.concatenate(triangles)
        prepared = before.copy()
        check_low = bool(
            {"roundness", "edgeStrength", "neonStrength", "upperStrength"} & settings.keys()
        )
        cheek = "rearPull" in settings or check_low
        if cheek:
            points = shape_cheek(before["xyz"].astype(float) * 1000, settings)
            prepared["xyz"] = (points * 0.001).astype("f")
        low = None
        if "jawTaper" in settings:
            low = names.index("VertexViewLow")
            delta = low_jaw(before["xyz"].astype(float) * 1000, settings["lowDegrees"])
            if np.any(delta[boundary(triangles[2])]):
                raise ValueError("Low camera moved neck seam")
            prepared["dp"] = before["dp"].copy()
            prepared["dp"][low] += delta * 0.001
        np.savez(root / "source.npz", **prepared, tri=tri, uv=m.view(attrs["TEXCOORD_0"]))
        write(
            root / "input.json",
            {"names": names, "parts": parts, "controls": settings},
        )
        script = Path(__file__).with_name("headset_blender.py").resolve()
        subprocess.run(
            [
                blender,
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(script),
                "--",
                str(root),
            ],
            check=True,
            timeout=240,
        )
        with np.load(root / "fitted.npz") as z:
            data = dict(z)
        body = None
        if cheek:
            if any(not np.array_equal(data[k], v) for k, v in prepared.items()):
                raise ValueError("Cheek changed during Blender round trip")
            body, checks = join_cheek(m, before, data, triangles, settings)
            if "upperStrength" in settings:
                fixed = before["xyz"][:, 1] <= 1.44
                if not np.array_equal(data["xyz"][fixed], before["xyz"][fixed]):
                    raise ValueError("Changed the 25e lower jaw")
        else:
            checks = validate(before, data, tri, triangles[2])
        if smile:
            checks["lipSweep"] = validate_smile(before, data, tri, names)
        if jaw or smile:
            protected = np.unique(
                np.concatenate(
                    triangles[1:2] + triangles[3:]
                    if smile
                    else triangles[:2] + triangles[3:]
                )
            )
            if not np.array_equal(prepared["dp"], data["dp"]) or any(
                not np.array_equal(
                    before[k][..., protected, :], data[k][..., protected, :]
                )
                for k in ("xyz", "normal", "dn", "dp")
            ):
                raise ValueError("Unexpected expression, mouth or eye change")
        # Source NumPy views still pin the imported buffer.
        output = Glb(source)
        if low is not None:
            rim = boundary(triangles[2])
            if not np.array_equal(before["dn"], data["dn"]) or not np.array_equal(
                before["xyz"][rim], data["xyz"][rim]
            ):
                raise ValueError("Changed jaw boundary or morph normals")
            checks["maxLowCorrectionMm"] = float(np.linalg.norm(delta, axis=1).max())
        if low is not None or check_low:
            low_index = names.index("VertexViewLow")
            checks["minLowAreaRatio"] = min(
                orientation(
                    (before["xyz"] + weight * before["dp"][low_index] + pose).astype(float) * 1000,
                    (data["xyz"] + weight * data["dp"][low_index] + pose).astype(float) * 1000,
                    triangles[2],
                )
                for weight in (0.25, 0.5, 0.75, 1)
                for name, pose in zip(names, before["dp"], strict=True)
                if not name.startswith("VertexView")
            )
        if body is None:
            apply(output, data, low)
        else:
            for i, points in enumerate([data["xyz"], body]):
                pos = output.accessor(points, "VEC3", 5126, True, 34962)
                for part in output.json["meshes"][i]["primitives"]:
                    part["attributes"]["POSITION"] = pos
        result = root / "Portrait.vrm"
        output.save(result)
        verify(m, Glb(result), data, body)
        out.mkdir(parents=True)
        for f in (result, root / "Portrait.blend"):
            shutil.copyfile(f, out / f.name)
        write(
            out / "sculpt.json",
            {
                "source": sha,
                "result": digest(result),
                "profile": digest(profile),
                "surface": digest(script.with_name("headset_surface.py")),
                "blender": digest(script),
                "geometry": checks,
                **extra,
            },
        )
        print(checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "profile", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    build(args.source, args.profile, args.out, args.blender)
