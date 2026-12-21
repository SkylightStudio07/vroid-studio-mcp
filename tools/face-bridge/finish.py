"""Bake strand highlights, fabric folds and topstitching onto a VRM 1.0 copy."""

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
from search_fit import render
from style import load, save, texture

HAIR = ("silk", "crown", "tail")
RINGS = {"sleeve": 46, "cuff": 17}
GROUPS = (*HAIR, *RINGS, "top", "denim")
CONTROLS = ("fringe", "streaks", "matcap", "folds", "stitches")


def panels(model):
    for mesh in model.json["meshes"]:
        yield from mesh["primitives"]


def data(model, p):
    ii = model.view(p["indices"]).ravel()
    return {k: model.view(a)[ii] for k, a in p["attributes"].items()}


def unfold(model, p, rows):
    """Open a closed grid at both wrap edges, preserving the indexed corner order."""
    if p.get("targets") or p.get("mode", 4) != 4:
        raise ValueError("Expected an unmorphed triangle grid")
    idx = model.view(p["indices"]).ravel().copy()
    count = rows * 36 * 6
    faces = idx[:count].reshape(rows, 36, 6)
    grid = faces[:, :, 0]
    if len(np.unique(grid)) != grid.size:
        raise ValueError("Incomplete ring grid")
    new = np.arange((rows + 1) * 37).reshape(rows + 1, 37)
    corners = np.stack(
        [new[:-1, :-1], new[:-1, 1:], new[1:, :-1], new[1:, 1:]], axis=-1
    )
    expanded = np.pad(grid, ((0, 1), (0, 1)), mode="wrap").ravel()
    for order in ([0, 3, 1, 0, 2, 3], [0, 1, 3, 0, 3, 2]):
        remap = corners[:, :, order]
        if np.array_equal(expanded[remap], faces):
            break
    else:
        raise ValueError("This is not a supported Face Bridge ring topology")
    rest, rev = np.unique(idx[count:], return_inverse=True)
    old = np.concatenate([expanded, rest])
    keys = np.concatenate([remap.ravel(), rev.ravel() + len(expanded)])
    if not np.array_equal(old[keys], idx):
        raise ValueError("Panel mapping changed")
    attrs = p["attributes"]
    tex = model.view(attrs["TEXCOORD_0"])[old]
    if not np.allclose(tex[: len(expanded), 1], 0.0625):
        raise ValueError("Expected the original sleeve palette")
    # Reserve the bottom 128 rows for the original palette used by trim and lining.
    r, c = np.indices(new.shape)
    atlas = tex.copy()
    atlas[: len(expanded)] = np.stack(
        [(8 + 1008 * r / rows) / 1024, (8 + 1008 * c / 36) / 1152], axis=-1
    ).reshape(-1, 2)
    atlas[len(expanded) :, 1] = (1024 + 128 * tex[len(expanded) :, 1]) / 1152
    for k, i in list(attrs.items()):
        spec = model.json["accessors"][i]
        if spec.get("normalized"):
            raise ValueError("Unexpected normalized attribute")
        values = atlas if k == "TEXCOORD_0" else model.view(i)[old]
        attrs[k] = model.accessor(
            values, spec["type"], spec["componentType"], k == "POSITION", 34962
        )
    p["indices"] = model.accessor(keys, "SCALAR", 5125, target=34963)
    return {
        "uv": atlas[keys[:count]].ravel().tolist(),
        "source": tex[keys[:count]].ravel().tolist(),
        "points": model.view(attrs["POSITION"])[keys[:count]].ravel().tolist(),
    }


def prepare(model, cfg, root):
    groups = cfg["materials"]
    if not groups or not set(groups) <= set(GROUPS):
        raise ValueError("Unknown material group")
    controls = {k: cfg[k] for k in CONTROLS}
    if not all(type(v) in (int, float) and 0 <= v <= 1 for v in controls.values()):
        raise ValueError("Expected controls in 0..1")
    mats = model.json["materials"]
    jobs = []
    seen = set()
    for group, names in groups.items():
        if not isinstance(names, list) or not names:
            raise ValueError("Expected material names")
        for name in names:
            (i,) = [j for j, m in enumerate(mats) if m["name"] == name]
            if (
                i in seen
                or (group in (*HAIR, *RINGS) and not name.startswith("FaceBridge_"))
                or (group in ("top", "denim") and "_CLOTH" not in name)
            ):
                raise ValueError("Check the material list")
            seen.add(i)
            material = mats[i]
            toon = material["extensions"]["VRMC_materials_mtoon"]
            src = material["pbrMetallicRoughness"]["baseColorTexture"]
            shade = toon["shadeMultiplyTexture"]
            if {"texCoord": 0, **src} != {"texCoord": 0, **shade} or src.get(
                "texCoord", 0
            ) != 0:
                raise ValueError("Expected a shared base and shade texture on UV0")
            if group in HAIR:
                if "matcapTexture" in toon:
                    raise ValueError("Existing hair matcap would be replaced")
                found = next(
                    (
                        j
                        for j in jobs
                        if j["group"] == group and j["original"] == src["index"]
                    ),
                    None,
                )
                if found:
                    found["indices"].append(i)
                    continue
                geo = {}
            else:
                (p,) = [p for p in panels(model) if p["material"] == i]
                if group in RINGS:
                    geo = unfold(model, p, RINGS[group])
                else:
                    raw = data(model, p)
                    geo = {
                        "uv": raw["TEXCOORD_0"].ravel().tolist(),
                        "points": raw["POSITION"].ravel().tolist(),
                    }
            (root / f"{i}.png").write_bytes(texture(model, material))
            jobs.append(dict(group=group, indices=[i], original=src["index"], **geo))
    if not seen:
        raise ValueError("Select at least one material")
    if any(k in groups for k in HAIR):
        jobs.append({"group": "matcap", "indices": [-1]})
    (root / "jobs.json").write_text(
        json.dumps({"controls": controls, "jobs": jobs}, allow_nan=False),
        encoding="utf8",
    )
    return jobs


def verify(before, after, jobs):
    for key in ["skins", "nodes", "extensions", "animations", "scenes"]:
        if before.json.get(key) != after.json.get(key):
            raise ValueError("Changed " + key)
    if not after.bin.startswith(before.bin):
        raise ValueError("Original binary changed")
    for key in ("accessors", "textures", "images", "bufferViews", "samplers"):
        old = before.json.get(key, [])
        if after.json.get(key, [])[: len(old)] != old:
            raise ValueError("Original metadata changed: " + key)
    for job in jobs:
        if job["group"] in RINGS or job["group"] == "matcap":
            continue
        i = job["indices"][0]

        def alpha(model, i=i):
            with Image.open(BytesIO(texture(model, model.json["materials"][i]))) as im:
                return np.asarray(im.convert("RGBA"))[:, :, 3]

        if not np.array_equal(alpha(before), alpha(after)):
            raise ValueError("Unexpected opacity change")
    groups = {i: j["group"] for j in jobs for i in j["indices"] if i >= 0}
    for i, (a, b) in enumerate(
        zip(before.json["materials"], after.json["materials"], strict=True)
    ):
        test = copy.deepcopy(b)
        if i in groups:
            idx = test["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            if idx != test["extensions"]["VRMC_materials_mtoon"][
                "shadeMultiplyTexture"
            ]["index"] or idx < len(before.json["textures"]):
                raise ValueError("Missing new texture")
            test["pbrMetallicRoughness"]["baseColorTexture"]["index"] = a[
                "pbrMetallicRoughness"
            ]["baseColorTexture"]["index"]
            toon = test["extensions"]["VRMC_materials_mtoon"]
            prev = a["extensions"]["VRMC_materials_mtoon"]
            toon["shadeMultiplyTexture"]["index"] = prev["shadeMultiplyTexture"][
                "index"
            ]
            if groups[i] in HAIR:
                for key in ["matcapFactor", "matcapTexture"]:
                    toon.pop(key, None)
                    if key in prev:
                        toon[key] = prev[key]
        if test != a:
            raise ValueError("Unexpected material change")
    triangles = 0
    for a, b in zip(panels(before), panels(after), strict=True):
        if groups.get(a["material"]) in RINGS:
            x, y = data(before, a), data(after, b)
            for key in x:
                if key != "TEXCOORD_0" and not np.array_equal(x[key], y[key]):
                    raise ValueError("Panel mismatch: " + key)
            uv = y["TEXCOORD_0"]
            if not ((uv >= 0) & (uv <= 1)).all():
                raise ValueError("UV bounds")
            triangles += len(uv) // 3
        elif a != b:
            raise ValueError("Changed unrelated primitive")
    return triangles


def finish(source, folder, cfg):
    model = Glb(source)
    if "VRMC_vrm" not in model.json["extensions"]:
        raise ValueError("Expected VRM 1.0")
    folder.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        jobs = prepare(model, cfg, root)
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), tmp], check=True, timeout=180
        )
        mats = model.json["materials"]
        samplers = model.json.setdefault("samplers", [])
        linear_mips = len(samplers)
        samplers.append(
            {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}
        )
        for j in reversed(jobs):
            idx = model.texture((root / f"out{j['indices'][0]}.png").read_bytes())
            if j["group"] in HAIR:
                model.json["textures"][idx]["sampler"] = linear_mips
            if j["group"] == "matcap":
                cap = idx
                continue
            for i in j["indices"]:
                mat = mats[i]
                toon = mat["extensions"]["VRMC_materials_mtoon"]
                mat["pbrMetallicRoughness"]["baseColorTexture"]["index"] = idx
                toon["shadeMultiplyTexture"]["index"] = idx
                if j["group"] in HAIR:
                    toon.update(
                        matcapTexture={"index": cap}, matcapFactor=[cfg["matcap"]] * 3
                    )
    result = folder / "Finish.vrm"
    save(model, result)
    triangles = verify(Glb(source), Glb(result), jobs)
    profile = cfg["camera"]
    render(profile, folder, "camera", [result], profile["views"])
    report = {
        "profile": cfg,
        "verifiedPanelTriangles": triangles,
        "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "sha256": hashlib.sha256(result.read_bytes()).hexdigest(),
    }
    (folder / "checks.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(result, triangles, "panel triangles checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--profile", type=Path, default=RENDER / "headset-finish.json")
    args = parser.parse_args()
    finish(args.source, args.output, load(args.profile))
