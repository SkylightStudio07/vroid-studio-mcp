"""Extract, audit and apply a reusable VRM 1.0 surface profile."""

import argparse
import copy
import hashlib
import json
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from fit_reference import Glb
from ink import RENDER
from PIL import Image
from reference_camera import fit, verify
from search_fit import render
from style import load, save, texture
from surface_style import CLASSES, controls, extract, inventory, sampled_range

# Reflection lobe, MToon strength, palette blend and outline multiplier.
SETTINGS = {
    "hair": (0, 0.058, 0.68, 1.20),
    "fabric": (4, 0.0, 0.43, 1.12),
    "denim": (4, 0.0, 0.38, 1.12),
    "armor": (1, 0.12, 0.69, 1.22),
    "leather": (2, 0.19, 0.74, 1.15),
    "metal": (3, 0.82, 0.86, 1.04),
    "rubber": (4, 0.0, 0.14, 1.02),
}


def write(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(model, style, target, exceptions, amount, root):
    jobs = []
    entries = inventory(model, exceptions)
    caps = {}
    choices = {}
    for row in entries:
        kind, i = row["class"], row["id"]
        if kind not in CLASSES:
            continue
        params = controls(style, target, kind)
        if params is None:
            row["skipped"] = "no target palette"
            continue
        m = model.json["materials"][i]
        raw = texture(model, m)
        levels = sampled_range(model, i, raw)
        if not levels:
            row["skipped"] = "insufficient visible tone range"
            continue
        lobe, cap, blend, line = SETTINGS[kind]
        # Keep shared maps shared. The same material family uses a pooled tonal range.
        old = m["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        key = (old, kind)
        if key not in choices:
            data = {
                "levels": levels,
                "tones": params["tones"],
                "contrast": params["contrast"],
                "surface": lobe,
                "strength": blend * amount,
            }
            job = {"group": "transfer", "indices": [], "uniforms": data}
            jobs.append(job)
            choices[key] = job
            (root / f"{i}.png").write_bytes(raw)
        job = choices[key]
        job["indices"].append(i)
        row["levels"] = levels
        row["outline"] = 1 + amount * (line * params["line"] - 1)
        row["contrast"] = params["contrast"]
        if cap and "matcapTexture" not in m["extensions"]["VRMC_materials_mtoon"]:
            row["reflection"] = lobe
            row["shine"] = cap * amount
            caps[lobe] = {
                "group": "reflection",
                "indices": [-1 - lobe],
                "uniforms": {"surface": lobe},
            }
    if not jobs:
        raise ValueError("No compatible material")
    for job in jobs:
        levels = np.array([entries[i]["levels"] for i in job["indices"]])
        job["uniforms"]["levels"] = [
            levels[:, 0].min(),
            np.median(levels[:, 1]),
            levels[:, 2].max(),
        ]
    write(root / "jobs.json", {"jobs": [*jobs, *caps.values()], "controls": {}})
    return jobs, caps, entries


def apply(model, style, target, exceptions, amount):
    if not 0 < amount <= 1:
        raise ValueError("Strength must be in (0,1]")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        jobs, caps, entries = plan(model, style, target, exceptions, amount, root)
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), tmp], check=True, timeout=180
        )

        def append(job):
            raw = (root / f"out{job['indices'][0]}.png").read_bytes()
            return model.texture(raw)

        matcaps = {key: append(job) for key, job in caps.items()}
        for job in jobs:
            idx = append(job)
            for i in job["indices"]:
                row = entries[i]
                mat = model.json["materials"][i]
                base = mat["pbrMetallicRoughness"]["baseColorTexture"]
                original = model.json["textures"][base["index"]]
                if "sampler" in original:
                    model.json["textures"][idx]["sampler"] = original["sampler"]
                base["index"] = idx
                toon = mat["extensions"]["VRMC_materials_mtoon"]
                toon["shadeMultiplyTexture"]["index"] = idx
                if "reflection" in row:
                    toon["matcapTexture"] = {"index": matcaps[row["reflection"]]}
                    toon["matcapFactor"] = [row["shine"]] * 3
                if "outlineWidthFactor" in toon:
                    toon["outlineWidthFactor"] *= row["outline"]
                shift = 0.18 * amount * min(1.0, row["contrast"])
                if "shadingToonyFactor" in toon:
                    toon["shadingToonyFactor"] += (
                        1 - toon["shadingToonyFactor"]
                    ) * shift
                if "shadeColorFactor" in toon:
                    toon["shadeColorFactor"] = [
                        v * (1 - 0.36 * shift) for v in toon["shadeColorFactor"]
                    ]
                row["outputTexture"] = idx
    return entries


def validate(before, after, entries):
    if not after.bin.startswith(before.bin):
        raise ValueError("Original buffers changed")
    for k, v in before.json.items():
        if k in ("materials", "buffers"):
            continue
        new = after.json[k]
        if k in ("textures", "images", "bufferViews"):
            new = new[: len(v)]
        if new != v:
            raise ValueError("Changed " + k)
    changed = set()
    for entry, old, new in zip(
        entries, before.json["materials"], after.json["materials"], strict=True
    ):
        if "outputTexture" not in entry or entry["class"] not in CLASSES:
            if old != new:
                raise ValueError("Protected material changed")
            continue
        idx = entry["outputTexture"]
        toon = new["extensions"]["VRMC_materials_mtoon"]
        if (
            idx < len(before.json["textures"])
            or new["pbrMetallicRoughness"]["baseColorTexture"]["index"] != idx
            or toon["shadeMultiplyTexture"]["index"] != idx
        ):
            raise ValueError("Texture mismatch")
        test = copy.deepcopy(new)
        test["pbrMetallicRoughness"]["baseColorTexture"]["index"] = old[
            "pbrMetallicRoughness"
        ]["baseColorTexture"]["index"]
        t = test["extensions"]["VRMC_materials_mtoon"]
        prev = old["extensions"]["VRMC_materials_mtoon"]
        t["shadeMultiplyTexture"]["index"] = prev["shadeMultiplyTexture"]["index"]
        keys = ["shadeColorFactor", "shadingToonyFactor", "outlineWidthFactor"]
        if "reflection" in entry:
            keys += ["matcapTexture", "matcapFactor"]
        for k in keys:
            t.pop(k, None)
            if k in prev:
                t[k] = prev[k]
        if test != old:
            raise ValueError("Unexpected material property")
        if idx in changed:
            continue
        with (
            Image.open(BytesIO(texture(before, old))) as a,
            Image.open(BytesIO(texture(after, new))) as b,
        ):
            aa = np.array(a.convert("RGBA"))
            bb = np.array(b.convert("RGBA"))
            if not np.array_equal(aa[:, :, 3], bb[:, :, 3]):
                raise ValueError("Opacity changed: " + entry["name"])
        changed.add(idx)
    return len(changed)


def run(args):
    model = Glb(args.model)
    if "VRMC_vrm" not in model.json["extensions"]:
        raise ValueError("Expected VRM 1.0")
    style = load(args.style)
    target = load(args.palette)
    marks = load(args.marks)
    if target["size"] != marks["size"]:
        raise ValueError("Camera and palette size mismatch")
    folder = args.output
    folder.mkdir(parents=True, exist_ok=False)
    settings = load(args.overrides) if args.overrides else {}
    camera = fit(model, marks)
    rows = apply(model, style, target, settings, args.strength)
    path = folder / "Styled.vrm"
    save(model, path)
    count = validate(Glb(args.model), Glb(path), rows)
    write(folder / "materials.json", rows)
    write(folder / "aligned.json", camera)
    w, h = camera["size"]
    scale = h / 1.88
    camera["views"]["front"] = [0, 0, "", 1, scale, w / 2, 0.44 * h, 0, 0, "relaxed"]
    camera["views"]["back"] = [165, 0, "", 1, scale, w / 2, 0.44 * h, 0, 0, "relaxed"]
    render(camera, folder, "review", [path], camera["views"])
    report = verify(path, marks, camera)
    report.update(
        source=digest(args.model),
        output=digest(path),
        style=digest(args.style),
        palette=digest(args.palette),
        strength=args.strength,
        initialPx=camera["initialPx"],
        changedMaps=count,
        applied=sum("outputTexture" in r for r in rows),
    )
    write(folder / "checks.json", report)
    print(report["applied"], "materials", count, "maps", report["meanPx"], "px")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name, fields in [
        ("extract", "art samples output"),
        ("audit", "model output"),
        ("apply", "model style palette marks output"),
    ]:
        cmd = sub.add_parser(name)
        for field in fields.split():
            cmd.add_argument(field, type=Path)
        if name != "extract":
            cmd.add_argument("--overrides", type=Path)
        if name == "apply":
            cmd.add_argument("--strength", type=float, default=1.0)
    args = parser.parse_args()
    if args.action == "extract":
        write(args.output, extract(args.art, load(args.samples)))
    elif args.action == "audit":
        write(
            args.output,
            inventory(Glb(args.model), load(args.overrides) if args.overrides else {}),
        )
    else:
        run(args)
