"""Add Ivory lash relief, closure corrections and explicit vertical lid morphs."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from cel import indexed
from fit_reference import Glb
from lines import apply, raw, slots, verify
from merge_face import vertex_normals
from style import RENDER, load
from transfer import digest, write


def controls(cfg, sha):
    if cfg["version"] != 1 or sha not in cfg["source"].values():
        raise ValueError("Expected a reviewed Ivory eye build")
    for key, limit in {
        "depthMm": 2,
        "wetLine": 1,
        "warmth": 1,
        "down": 0.25,
        "up": 1,
    }.items():
        if not 0 <= cfg[key] <= limit:
            raise ValueError(key)
    return {k: cfg[k] for k in ("wetLine", "warmth")}


def smooth(x):
    a = np.clip(x, 0, 1)
    return a * a * (3 - 2 * a)


def sculpt(m, cfg):
    doc = m.json
    expressions = doc["extensions"]["VRMC_vrm"]["expressions"]
    node = expressions["preset"]["blink"]["morphTargetBinds"][0]["node"]
    face = doc["meshes"][doc["nodes"][node]["mesh"]]
    parts = {p["material"]: p for p in face["primitives"]}
    a = parts[5]["attributes"]
    targets = parts[5]["targets"]
    if not all(
        p["attributes"] == a and p["targets"] == targets for p in parts.values()
    ):
        raise ValueError("Expected shared face data")

    def append(data, position=True):
        if not np.isfinite(data).all():
            raise ValueError("Nonfinite morph")
        return m.accessor(data, "VEC3", 5126, position, 34962)

    def delta(i):
        return m.view(targets[i]["POSITION"]).copy()

    pos = m.view(a["POSITION"]).copy()
    uv = m.view(a["TEXCOORD_0"]).copy()
    tri = m.view(parts[5]["indices"]).reshape(-1, 3).copy()
    ids = np.unique(tri)
    lash = np.zeros(len(pos), bool)
    lash[ids] = True
    white = np.zeros(len(pos), bool)
    white[np.unique(m.view(parts[3]["indices"]))] = True
    x = np.abs(pos[:, 0]) * 1000
    y = pos[:, 1] * 1000 - 1510
    upper = lash & (uv[:, 1] < 0.455)
    relief = (
        upper
        * smooth((x - 18) / 12)
        * smooth((82 - x) / 15)
        * smooth((uv[:, 1] - 0.015) / 0.32)
        * cfg["depthMm"]
        * 0.001
    )
    pos[:, 2] += relief
    top = smooth((0.403 - uv[:, 1]) / 0.23) * upper * smooth((79 - x) / 15)
    pos[:, 1] -= top * 0.0011
    normals = m.view(a["NORMAL"]).copy()
    normals[ids] = vertex_normals(pos, tri)[ids]
    pidx, nidx = append(pos), append(normals, False)
    blink = delta(13)
    mask = (x > 13) & (x < 77) & (np.abs(y) < 24) & (pos[:, 2] > 0.031)
    for i in [3, 13, 14, 15, 17, 18, 19, 62, 63, 64]:
        d = delta(i)
        active = mask & (np.abs(d[:, 1]) > 0.00008)
        closing = active & (blink[:, 1] < -0.003)
        joy = i in (3, 17, 18, 19, 62)
        edge = smooth((x - 53) / 9) * smooth((73 - x) / 7)
        inner = smooth((34 - x) / 9) * smooth((x - 17) / 6)
        d[closing, 1] -= (inner * 0.00055 + edge * (0.00265 if joy else 0.00022))[
            closing
        ]
        if not joy:
            gap = closing & ~lash & ~white
            d[gap, 1] -= 0.00165 * smooth((41 - x[gap]) / 9) * smooth((x[gap] - 26) / 4)
        else:
            for sign in (-1, 1):
                side = white & (pos[:, 0] * sign > 0)
                if np.max(np.abs(d[side, 1])) > 0.006:
                    d[side, 0] += sign * inner[side] * 0.002
                    d[side, 2] -= inner[side] * 0.002
        lid = active & upper
        d[lid, 2] += (inner * 0.00185 - relief * 0.54)[lid]
        d[lid, 1] -= (top * 0.00205)[lid]
        # Keep the narrow inner hook tangent to the lash as the eyelid flattens.
        taper = lid * smooth((37 - x) / 10)
        pivot = (-10.6 if joy else -13.8) + (0.19 if joy else -0.14) * (x - 28)
        pivot += smooth((31 - x) / 7) * (1.1 if joy else 1.45)
        arc = pivot + (0.44 - uv[:, 1]) * 13
        d[:, 1] += taper * (0.001 * (arc - y) - d[:, 1])
        d[:, 0] -= taper * np.sign(pos[:, 0]) * 0.0033
        d[:, 2] += taper * 0.0031
        idx = append(d)
        for p in parts.values():
            p["targets"][i]["POSITION"] = idx
    for p in parts.values():
        p["attributes"].update(POSITION=pidx, NORMAL=nidx)

    names = face["extras"]["targetNames"]
    for label, move in [("Up", delta(21) * cfg["up"]), ("Down", blink * cfg["down"])]:
        move[~mask] = 0
        idx = append(move)
        for p in parts.values():
            p["targets"].append({"POSITION": idx})
        expressions["custom"]["lid" + label] = {
            "isBinary": False,
            "overrideBlink": "none",
            "overrideLookAt": "none",
            "overrideMouth": "none",
            "morphTargetBinds": [{"node": node, "index": len(names), "weight": 1.0}],
        }
        names.append("VertexLid" + label)
    return parts


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    sha = digest(source)
    gains = controls(cfg, sha)
    m = Glb(source)
    parts = sculpt(m, cfg)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        jobs = []
        for i, group in [(2, "lidSkin"), (5, "lidLine")]:
            refs = slots(m.json["materials"][i], group)
            original = refs[0]["index"]
            if any(r["index"] != original for r in refs):
                raise ValueError("Expected shared shade and base")
            (root / f"{i}.png").write_bytes(raw(m, original))
            job = {"group": group, "indices": [i], "original": original, "uniforms": {}}
            if i == 2:
                xyz, uv = indexed(m, parts[i])
                job.update(points=xyz.ravel().tolist(), uv=uv.ravel().tolist())
            jobs.append(job)
        write(root / "jobs.json", {"jobs": jobs, "controls": gains})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=160
        )
        records = apply(m, root, jobs, {})
        result = root / "Portrait.vrm"
        m.save(result)
        expected = Glb(source)
        sculpt(expected, cfg)
        verify(expected, Glb(result), records)
        out.mkdir(parents=True)
        shutil.copyfile(result, out / result.name)
        write(
            out / "lids.json",
            {
                "source": sha,
                "profile": digest(profile),
                "result": digest(result),
                "layers": records,
            },
        )
        print(out, [r["changedPixels"] for r in records])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "profile", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    build(args.source, args.profile, args.out)
