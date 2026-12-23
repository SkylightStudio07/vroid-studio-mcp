"""Append Blender-authored view correctives to a stage 18 Headset copy."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from style import load
from transfer import digest, write

SOURCES = {
    "ba8685f40afe870615b05db930b609460ee9cd7900a4320f85625072c2db991a",
    "64d24b553a35ba76c3024a847359d366e101b72f7660f24fa9c06cf61dee06de",
}
KEYS = ("OrbitPlus", "OrbitMinus", "TurnPlus", "TurnMinus", "Profile", "High", "Low")


def geometry(model):
    face = model.json["meshes"][0]
    parts = face["primitives"]
    if (
        len(face["extras"]["targetNames"]) != 69
        or len(parts) != 6
        or any(
            p["attributes"] != parts[0]["attributes"]
            or p["targets"] != parts[0]["targets"]
            for p in parts
        )
    ):
        raise ValueError("Expected the shared Headset face layout")
    attrs = parts[0]["attributes"]
    fs = [model.view(p["indices"]).reshape(-1, 3) for p in parts]
    return {
        "keys": KEYS,
        "points": model.view(attrs["POSITION"]).tolist(),
        "uv": model.view(attrs["TEXCOORD_0"]).tolist(),
        "triangles": np.concatenate(fs).tolist(),
        "parts": [
            [model.json["materials"][p["material"]]["name"], len(f)]
            for p, f in zip(parts, fs, strict=True)
        ],
    }


def validate(delta, xyz, tri):
    if delta.shape != xyz.shape or not np.isfinite(delta).all():
        raise ValueError("Invalid key geometry")
    peak = float(np.linalg.norm(delta, axis=1).max() * 1000)
    if not 0.1 < peak <= 2:
        raise ValueError("Out of view-fit range")

    def normals(points):
        a, b, c = points[tri].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    old, new = normals(xyz), normals(xyz + delta)
    if np.any((np.linalg.norm(old, axis=1) > 1e-10) & ((old * new).sum(1) <= 0)):
        raise ValueError("Inverted face")
    return peak


def verify(before, after, keys):
    doc = copy.deepcopy(after.json)
    if not after.bin.startswith(before.bin):
        raise ValueError("Original buffer changed")
    face = doc["meshes"][0]
    for name in reversed(KEYS):
        if face["extras"]["targetNames"].pop() != "VertexView" + name:
            raise ValueError("Incorrect shape order")
        for p in face["primitives"]:
            target = p["targets"].pop()
            if set(target) != {"POSITION"} or not np.array_equal(
                after.view(target["POSITION"]), keys[name]
            ):
                raise ValueError("Shape buffer mismatch")
    for field in ("bufferViews", "accessors"):
        doc[field] = doc[field][: -len(KEYS)]
    doc["buffers"] = before.json["buffers"]
    if doc != before.json:
        raise ValueError("Unexpected edit")


def build(source, out, blender):
    if out.exists():
        raise FileExistsError(out)
    sha = digest(source)
    if sha not in SOURCES:
        raise ValueError("Expected Headset Contour.vrm")
    model = Glb(source)
    geo = geometry(model)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write(root / "input.json", geo)
        script = Path(__file__).with_name("view_blender.py").resolve()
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
            timeout=180,
        )
        keys = {
            k: np.asarray(v, dtype=np.float32)
            for k, v in load(root / "keys.json").items()
        }
        face = model.json["meshes"][0]
        xyz = np.array(geo["points"])
        tri = np.array(geo["triangles"])
        peaks = {}
        for name in KEYS:
            d = keys[name]
            peaks[name] = validate(d, xyz, tri)
            ix = model.accessor(d, "VEC3", 5126, True, 34962)
            for p in face["primitives"]:
                p["targets"].append({"POSITION": ix})
            face["extras"]["targetNames"].append("VertexView" + name)
        for suffix in ("Plus", "Minus"):
            validate(keys["Turn" + suffix] + keys["Orbit" + suffix], xyz, tri)
        result = root / "View.vrm"
        model.save(result)
        verify(Glb(source), Glb(result), keys)
        out.mkdir(parents=True)
        for f in (result, root / "HeadsetView.blend"):
            shutil.copyfile(f, out / f.name)
        write(
            out / "view.json",
            {
                "source": sha,
                "result": digest(result),
                "peakMm": peaks,
                "blender": digest(script),
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    build(args.source, args.out, args.blender)
