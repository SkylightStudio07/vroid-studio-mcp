"""Bake a portable skin and hair finish on an Ivory fringe copy."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from cel import indexed
from fit_reference import Glb
from lines import apply, raw, rgba, slots, verify
from style import RENDER, load
from surface_style import plain_uv0
from transfer import digest, write

HAIR = {
    "silkCrown": (
        "02_Ivory_Fringe",
        "03_Cheek_Bunches",
        "04_Round_Crown",
        "05_Silk_Tips",
    ),
    "silkLength": tuple(
        f"{number}_{side}_{kind}"
        for number, kind in [(18, "Cascade"), (19, "Filament"), (20, "Nape_Locks")]
        for side in ("Centre", "East", "West")
    ),
    "silkPlait": ("22_Front_Plait",),
}


def controls(cfg, sha):
    if cfg["version"] != 1 or sha not in cfg["source"].values():
        raise ValueError("Expected a reviewed Ivory fringe build")
    gains = {k: cfg[k] for k in ("rose", "lip", "sheen")}
    if any(not 0 <= v <= 1 for v in gains.values()):
        raise ValueError("Invalid surface controls")
    return gains


def prepare(m, root):
    mats = m.json["materials"]
    groups = {2: "silkSkin"}
    for group, names in HAIR.items():
        for name in names:
            (i,) = [
                i for i, mat in enumerate(mats) if mat["name"] == "FaceBridge_" + name
            ]
            groups[i] = group
    jobs = {}
    for i, group in groups.items():
        refs = slots(mats[i], group)
        idx = refs[0]["index"]
        if any(r["index"] != idx or not plain_uv0(r) for r in refs):
            raise ValueError("Expected shared base and shade on UV0")
        if idx not in jobs:
            data = raw(m, idx)
            expected = {"silkSkin": (1024, 1024), "silkCrown": (768, 900)}.get(
                group, (768, 180)
            )
            if rgba(data).shape[:2] != expected:
                raise ValueError("Unexpected atlas")
            (root / f"{i}.png").write_bytes(data)
            jobs[idx] = {"group": group, "indices": [], "original": idx, "uniforms": {}}
        job = jobs[idx]
        if group != job["group"]:
            raise ValueError("Conflicting atlas use")
        job["indices"].append(i)
        if group == "silkSkin":
            (p,) = [
                p
                for mesh in m.json["meshes"]
                for p in mesh["primitives"]
                if p["material"] == i
            ]
            xyz, uv = indexed(m, p)
            job.update(points=xyz.ravel().tolist(), uv=uv.ravel().tolist())
    return list(jobs.values())


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    sha = digest(source)
    gains = controls(load(profile), sha)
    m = Glb(source)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        jobs = prepare(m, root)
        write(root / "jobs.json", {"controls": gains, "jobs": jobs})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=180
        )
        records = apply(m, root, jobs, {})
        result = root / "Silk.vrm"
        m.save(result)
        verify(Glb(source), Glb(result), records)
        if not all(r["changedPixels"] for r in records):
            raise ValueError("Empty finish")
        out.mkdir(parents=True)
        shutil.copyfile(result, out / result.name)
        write(
            out / "silk.json",
            {
                "source": sha,
                "result": digest(result),
                "profile": digest(profile),
                "layers": records,
                "controls": gains,
            },
        )
        print(out, [r["changedPixels"] for r in records])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "profile", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    build(args.source, args.profile, args.out)
