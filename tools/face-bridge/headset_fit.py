"""Resculpt verified Headset copies or rebalance the stage 20 jaw."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from jaw import boundary, crosses
from lines import raw
from style import load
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


def controls(cfg):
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


def apply(m, data):
    def push(v, bounds):
        return m.accessor(v, "VEC3", 5126, bounds, 34962)

    attrs = {"POSITION": push(data["xyz"], True), "NORMAL": push(data["normal"], False)}
    targets = [
        {"POSITION": push(p, True), "NORMAL": push(n, False)}
        for p, n in zip(data["dp"], data["dn"], strict=True)
    ]
    for p in m.json["meshes"][0]["primitives"]:
        p["attributes"].update(attrs)
        p["targets"] = targets


def verify(old, new, data):
    if not new.bin.startswith(old.bin):
        raise ValueError("Changed source buffer")
    doc = copy.deepcopy(new.json)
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
    if sha not in parents:
        raise ValueError(f"Expected Headset stage {stage}")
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
        np.savez(root / "source.npz", **before, tri=tri, uv=m.view(attrs["TEXCOORD_0"]))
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
        checks = validate(before, data, tri, triangles[2])
        if jaw:
            protected = np.unique(np.concatenate(triangles[:2] + triangles[3:]))
            if not np.array_equal(before["dp"], data["dp"]) or any(
                not np.array_equal(
                    before[k][..., protected, :], data[k][..., protected, :]
                )
                for k in ("xyz", "normal", "dn")
            ):
                raise ValueError("Unexpected expression, mouth or eye change")
        # Source NumPy views still pin the imported buffer.
        output = Glb(source)
        apply(output, data)
        result = root / "Portrait.vrm"
        output.save(result)
        verify(m, Glb(result), data)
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
