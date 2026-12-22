"""Bake a shared illustration profile on a reviewed target with the Ivory UV layout."""

import argparse
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from cel import eye_guard, fringe_projection, indexed
from fit_reference import Glb
from lines import TOON, apply, raw, rgba, slots, verify
from PIL import Image
from reference_camera import skeleton
from shared_style import SCHEMA, consensus
from style import RENDER, load
from surface_style import plain_uv0
from transfer import digest, write

# Soft upper bounds in normalized reference units, before agreement weighting.
LIMITS = {
    "irisGradient": 0.7,
    "irisDarkShare": 0.45,
    "lidContrast": 0.8,
    "cheekRed": 0.07,
    "skinSpread": 0.04,
    "glintSpan": 0.24,
    "glintContrast": 0.16,
    "hairInk": 0.045,
    "strandContrast": 0.12,
    "fabricInk": 0.055,
    "fabricContrast": 0.6,
    "fabricDetail": 0.24,
    "armorInk": 0.075,
    "armorContrast": 1.1,
    "armorDetail": 0.31,
}


def controls(profile, target, source):
    if target["version"] != 1 or source not in target["models"].values():
        raise ValueError("Unapproved input or already styled")
    if profile["schema"] != SCHEMA or any(
        d["art"] == target["art"] for d in profile["donors"]
    ):
        raise ValueError("Invalid profile or target present among donors")
    shared = consensus(profile["donors"])
    if shared != profile["shared"] or not LIMITS.keys() <= shared.keys():
        raise ValueError("Inconsistent profile")
    return {
        k: round(
            float(np.clip(shared[k]["value"] / v, 0, 1)) * shared[k]["agreement"], 6
        )
        for k, v in LIMITS.items()
    }


def prepare(m, cfg, gains, blender, root):
    mats = m.json["materials"]
    by_name = {mat["name"]: i for i, mat in enumerate(mats)}
    if len(by_name) != len(mats):
        raise ValueError("Ambiguous target materials")

    def surface(name):
        i = by_name[name]
        (part,) = [
            p
            for mesh in m.json["meshes"]
            for p in mesh["primitives"]
            if p.get("material") == i
        ]
        return indexed(m, part)

    jobs = []
    seen = set()
    for layer in cfg["groups"]:
        group = layer["group"]
        ids = [by_name[name] for name in layer["materials"]]
        if (
            group not in ("skinInk", "irisInk", "hairInk", "fabricInk", "armorInk")
            or seen.intersection(ids)
            or len(ids) != len(set(ids))
        ):
            raise ValueError("Invalid group or duplicate binding")
        seen.update(ids)
        refs = [ref for i in ids for ref in slots(mats[i], group)]
        idx = refs[0]["index"]
        if any(ref["index"] != idx or not plain_uv0(ref) for ref in refs):
            raise ValueError("Expected one shared UV0 texture per layer")
        data = raw(m, idx)
        with Image.open(BytesIO(data)) as image:
            if list(image.size) != layer["size"]:
                raise ValueError("Unrecognized atlas dimensions")
        job = {"group": group, "indices": ids, "original": idx, "uniforms": {}}
        if group == "skinInk":
            hair = np.concatenate([surface(n)[0] for n in cfg["casters"]])
            eye = skeleton(m)[0]["leftEye"][1]
            xyz, uv = surface(layer["materials"][0])
            xyz, uv, weights = fringe_projection(
                xyz, uv, hair, eye, [0.29, 0.78, 1.0], blender, root
            )
            job.update(
                uv=uv.ravel().tolist(),
                points=xyz.ravel().tolist(),
                light=weights,
                uniforms={"eyeY": float(eye) * 1000},
            )
        (root / f"{ids[0]}.png").write_bytes(data)
        jobs.append(job)
    write(root / "jobs.json", {"jobs": jobs, "controls": gains})
    return jobs


def tune(m, records, gains):
    edits = []
    for rec in records:
        group = rec["group"]
        if group not in ("hairInk", "fabricInk", "armorInk"):
            continue
        for i in rec["materials"]:
            toon = m.json["materials"][i]["extensions"][TOON]
            factor = gains[group]
            old = toon["shadingToonyFactor"]
            changes = {
                "outlineWidthFactor": toon["outlineWidthFactor"] * (1 + 0.16 * factor),
                "shadingToonyFactor": old + (1 - old) * 0.54 * factor,
            }
            for k, v in changes.items():
                edits.append([i, k, toon[k], v])
                toon[k] = v
    return edits


def check(before, after, records, edits):
    for i, k, old, new in edits:
        toon = after.json["materials"][i]["extensions"][TOON]
        if toon[k] != new:
            raise ValueError("MToon setting did not persist")
        toon[k] = old
    verify(before, after, records)
    for rec in records:
        if rec["group"] == "skinInk":
            a, b = rgba(raw(before, rec["old"])), rgba(raw(after, rec["new"]))
            eye_guard(a, b)
            if not np.array_equal(a[517:610], b[517:610]) or not np.array_equal(
                a[675:], b[675:]
            ):
                raise ValueError("Protected eye or lower face texel changed")


def build(source, profile, adapter, output, blender):
    if output.exists():
        raise FileExistsError(output)
    cfg = load(adapter)
    sha = digest(source)
    gains = controls(load(profile), cfg, sha)
    m = Glb(source)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        jobs = prepare(m, cfg, gains, blender, root)
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=240
        )
        records = apply(m, root, jobs, {})
        edits = tune(m, records, gains)
        result = root / "Styled.vrm"
        m.save(result)
        check(Glb(source), Glb(result), records, edits)
        output.mkdir(parents=True)
        (output / result.name).write_bytes(result.read_bytes())
    write(
        output / "transfer.json",
        {
            "source": sha,
            "profile": digest(profile),
            "adapter": digest(adapter),
            "result": digest(output / result.name),
            "controls": gains,
            "layers": records,
            "mtoon": edits,
        },
    )
    print(output, [(r["group"], r["changedPixels"]) for r in records])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "profile", "adapter", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--blender", default="blender")
    args = p.parse_args()
    build(args.source, args.profile, args.adapter, args.output, args.blender)
