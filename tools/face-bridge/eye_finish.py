"""Bake a graphic iris, sclera shadow and liner into an Ivory VRM copy."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from fit_reference import Glb
from lines import apply, raw, rgba, slots, verify
from style import RENDER, load
from surface_style import plain_uv0
from transfer import digest, write

GROUPS = {"eyeIris": (512, 1024), "eyeWhite": (512, 1024), "eyeLiner": (256, 1024)}


def controls(cfg, source):
    if cfg["version"] != 1 or source not in cfg["source"].values():
        raise ValueError("Expected a reviewed Ivory hair build")
    values = {k: cfg[k] for k in ("ink", "gloss", "irisLight", "facets", "scleraShade")}
    if not all(0 <= v <= 1 for v in values.values()):
        raise ValueError("Invalid eye control")
    return values


def prepare(m, cfg, root):
    jobs = []
    for name, (group, size) in zip(cfg["materials"], GROUPS.items(), strict=True):
        ((i, mat),) = [
            (i, v) for i, v in enumerate(m.json["materials"]) if v["name"] == name
        ]
        refs = slots(mat, group)
        idx = refs[0]["index"]
        if any(r["index"] != idx or not plain_uv0(r) for r in refs):
            raise ValueError("Expected a shared UV0 eye map")
        data = raw(m, idx)
        if rgba(data).shape[:2] != size:
            raise ValueError("Unexpected eye dimensions")
        (root / f"{i}.png").write_bytes(data)
        jobs.append({"group": group, "original": idx, "indices": [i], "uniforms": {}})
    return jobs


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    sha = digest(source)
    gains = controls(cfg, sha)
    m = Glb(source)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        jobs = prepare(m, cfg, root)
        write(root / "jobs.json", {"jobs": jobs, "controls": gains})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=160
        )
        records = apply(m, root, jobs, {})
        result = root / "Eyes.vrm"
        m.save(result)
        verify(Glb(source), Glb(result), records)
        if any(not r["changedPixels"] for r in records):
            raise ValueError("Empty layer")
        out.mkdir(parents=True)
        shutil.copyfile(result, out / result.name)
        write(
            out / "eyes.json",
            {
                "source": sha,
                "profile": digest(profile),
                "result": digest(result),
                "layers": records,
                "controls": gains,
            },
        )
        print(out, [r["changedPixels"] for r in records])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "profile", "out"):
        p.add_argument(name, type=Path)
    opts = p.parse_args()
    build(opts.source, opts.profile, opts.out)
