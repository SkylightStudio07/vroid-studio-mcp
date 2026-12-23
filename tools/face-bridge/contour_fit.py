"""Add pressure-sensitive MToon width maps to a verified Headset line pass."""

import argparse
import copy
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from lines import TOON, raw, rgba
from style import RENDER, load
from transfer import digest, write

# Material numbers and root-to-tip UV ranges belong to these two releases.
GROUPS = (
    ("face", (2,), 1.0, None),
    ("fringe", (10,), 0.88, 0.502),
    ("fringe", (11,), 0.77, 0.991),
    ("locks", (12,), 1.24, 0.991),
    ("locks", (13,), 1.15, 0.606),
    ("locks", (14,), 1.12, None),
    ("locks", (24, 25, 26, 27, 28, 29), 1.24, 0.995),
    ("frame", (19, 20, 40, 43), 1.22, None),
    ("frame", (21, 22), 0.39, None),
    ("ears", (16,), 1.19, None),
)
MAP = "outlineWidthMultiplyTexture"
WIDTH = "outlineWidthFactor"
COLOR = "outlineColorFactor"
CLAMP = {"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}


def settings(cfg, sha):
    if cfg["version"] != 1 or sha not in cfg["source"].values():
        raise ValueError("Expected a reviewed Headset Lines.vrm")
    for name in ("face", "fringe", "locks", "frame"):
        rgb = cfg["ink"][name]
        if len(rgb) != 3 or not all(0 <= n <= 1 for n in rgb):
            raise ValueError("Invalid outline color")
    if not (
        0.4 <= cfg["jaw"] <= 1
        and 0 <= cfg["center"] <= cfg["jaw"]
        and 0.1 <= cfg["tip"] <= 0.9
    ):
        raise ValueError("Invalid pressure controls")
    return {k: cfg[k] for k in ("jaw", "center", "tip")}


def verify(before, after, records):
    doc = copy.deepcopy(after.json)
    if not after.bin.startswith(before.bin):
        raise ValueError("Modified source data")
    for rec in records:
        for i in rec["materials"]:
            dst = doc["materials"][i]["extensions"][TOON]
            src = before.json["materials"][i]["extensions"][TOON]
            if dst[WIDTH] != rec["widths"][str(i)] or dst[COLOR] != rec["color"]:
                raise ValueError("Unexpected outline")
            dst[WIDTH] = src[WIDTH]
            dst[COLOR] = src[COLOR]
            if rec["map"] is not None:
                if dst.pop(MAP) != {"index": rec["map"]}:
                    raise ValueError("Wrong map binding")
                data = rgba(raw(after, rec["map"]))
                if data.shape != (256, 256, 4):
                    raise ValueError("Unexpected size")
                if MAP in src:
                    dst[MAP] = src[MAP]
                    a = rgba(raw(before, src[MAP]["index"]))
                    if (
                        not np.array_equal(a[:150], data[:150])
                        or not np.any(data[:, :, 1] < a[:, :, 1])
                        or np.any(data[:, :, 1] > a[:, :, 1])
                    ):
                        raise ValueError("Facial mask drift")
                elif data[round(rec["end"] * 255), 128, 1] >= data[64, 128, 1]:
                    raise ValueError("Missing tip taper")
    if CLAMP not in before.json["samplers"] and doc["samplers"].pop() != CLAMP:
        raise ValueError("Expected a clamped sampler")
    for key in ("textures", "images", "bufferViews"):
        doc[key] = doc[key][: len(before.json[key])]
    doc["buffers"] = before.json["buffers"]
    if doc != before.json:
        raise ValueError("Unrelated model change")


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    sha = digest(source)
    controls = settings(cfg, sha)
    m = Glb(source)
    mats = m.json["materials"]
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "2.png").write_bytes(raw(m, mats[2]["extensions"][TOON][MAP]["index"]))
        jobs = [{"group": "penFace", "indices": [2]}]
        for _, ids, _, end in GROUPS:
            if end:
                jobs.append(
                    {
                        "group": "penHair",
                        "indices": [-ids[0]],
                        "uniforms": {"endV": end},
                    }
                )
        write(root / "jobs.json", {"jobs": jobs, "controls": controls})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=180
        )
        for name, ids, scale, end in GROUPS:
            tex = None
            if end or name == "face":
                idx = -ids[0] if end else 2
                tex = m.texture((root / f"out{idx}.png").read_bytes())
                # Keep the two ends of a stroke from wrapping into one another.
                sampler = CLAMP
                samplers = m.json["samplers"]
                if sampler not in samplers:
                    samplers.append(sampler)
                m.json["textures"][tex]["sampler"] = samplers.index(sampler)
            widths = {}
            for i in ids:
                toon = mats[i]["extensions"][TOON]
                toon[WIDTH] *= scale
                widths[str(i)] = toon[WIDTH]
                if name != "ears":
                    toon[COLOR] = cfg["ink"][name]
                if tex is not None:
                    toon[MAP] = {"index": tex}
            records.append(
                {
                    "materials": ids,
                    "widths": widths,
                    "color": toon[COLOR],
                    "map": tex,
                    "end": end,
                }
            )
        result = root / "Contour.vrm"
        m.save(result)
        verify(Glb(source), Glb(result), records)
        out.mkdir(parents=True)
        (out / result.name).write_bytes(result.read_bytes())
        write(
            out / "contour.json",
            {
                "source": sha,
                "result": digest(result),
                "profile": digest(profile),
                "layers": records,
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("source", "profile", "out"):
        parser.add_argument(k, type=Path)
    args = parser.parse_args()
    build(args.source, args.profile, args.out)
