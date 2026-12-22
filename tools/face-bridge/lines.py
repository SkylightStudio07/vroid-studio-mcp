"""Bake localized ink and color into a copy of a reviewed jaw-fit VRM."""

import argparse
import copy
import hashlib
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from cel import BODY, FACE, eye_guard, indexed, inspect
from fit_reference import Glb
from PIL import Image
from style import RENDER, load
from surface_style import plain_uv0
from transfer import digest, write

CONTROLS = ("jaw", "ear", "tip", "cheeks", "nose", "lip", "neckShade", "hair")
TOON = "VRMC_materials_mtoon"


def settings(cfg, key):
    if cfg["version"] != 1 or cfg["name"] != key:
        raise ValueError("Mismatched profile")
    controls = {k: cfg[k] for k in CONTROLS}
    if (
        not all(0 <= v <= 1 for v in controls.values())
        or min(cfg[k] for k in ("jaw", "tip", "ear")) < 0.4
    ):
        raise ValueError("Invalid line controls")
    if (
        not 0.55 <= cfg["hairWidth"] <= 1
        or len(cfg["hairInk"]) != 3
        or not all(0 <= x <= 1 for x in cfg["hairInk"])
    ):
        raise ValueError("Invalid hair ink")
    return controls


def slots(mat, group):
    t = mat["extensions"][TOON]
    if group == "contour":
        return [t["outlineWidthMultiplyTexture"]]
    return [mat["pbrMetallicRoughness"]["baseColorTexture"], t["shadeMultiplyTexture"]]


def raw(model, idx):
    doc = model.json
    tex = doc["textures"][idx]
    im = doc["images"][tex["source"]]
    view = doc["bufferViews"][im["bufferView"]]
    start = view.get("byteOffset", 0)
    return bytes(model.bin[start : start + view["byteLength"]])


def rgba(data):
    with Image.open(BytesIO(data)) as im:
        return np.array(im.convert("RGBA"))


def prepare(m, cfg, root):
    groups, key, _ = inspect(m)
    controls = settings(cfg, key)
    face = groups[FACE][1]
    pos = m.view(face["attributes"]["POSITION"])
    if hashlib.sha256(pos.tobytes()).hexdigest() != cfg["position"]:
        raise ValueError("Unexpected jaw geometry")
    uv = m.view(face["attributes"]["TEXCOORD_0"])
    if hashlib.sha256(uv.tobytes()).hexdigest() != cfg["faceUV"]:
        raise ValueError("Unexpected face UV layout")
    controls.update(chin=float(pos[:, 1].min()) * 1000, warm=int(key == "Headset"))
    layout = load(RENDER / (key.lower() + "-illustration.json"))
    jobs = []
    mats = m.json["materials"]

    def queue(group, names, size, **uniforms):
        indices = [groups[n][0] for n in names]
        pointers = [s for i in indices for s in slots(mats[i], group)]
        idx = pointers[0]["index"]
        if any(s["index"] != idx or not plain_uv0(s) for s in pointers):
            raise ValueError("Expected shared UV0 atlas")
        data = raw(m, idx)
        if group == "contour" and hashlib.sha256(data).hexdigest() != cfg["outline"]:
            raise ValueError("Unexpected or already processed outline texture")
        if list(Image.open(BytesIO(data)).size) != size:
            raise ValueError("Unexpected atlas size")
        job = {
            "group": group,
            "indices": indices,
            "uniforms": uniforms,
            "original": idx,
        }
        if group == "neck":
            xyz, uv = indexed(m, groups[BODY][1])
            job.update(points=xyz.ravel().tolist(), uv=uv.ravel().tolist())
        if group == "contour":
            job["indices"] = [indices[0] + 1000]
        (root / (str(job["indices"][0]) + ".png")).write_bytes(data)
        jobs.append(job)

    queue("portrait", [FACE], [1024, 1024])
    queue("contour", [FACE], [256, 256])
    queue("neck", [BODY], [2048, 2048])
    queue("strands", layout["hair"], layout["atlas"], lanes=5, band=layout["band"])
    if layout["ponytail"]:
        queue("strands", layout["ponytail"], layout["tailAtlas"], lanes=1, band=0.26)
    write(root / "jobs.json", {"jobs": jobs, "controls": controls})
    return jobs


def check_layer(group, old, new):
    if old.shape != new.shape or not np.array_equal(old[:, :, 3], new[:, :, 3]):
        raise ValueError("Coverage changed")
    if group == "portrait":
        eye_guard(old, new)
    if group in ("portrait", "contour"):
        h = len(old)
        if not np.array_equal(old[h // 4 : h * 59 // 100], new[h // 4 : h * 59 // 100]):
            raise ValueError("Protected eye region changed")
    if group == "neck" and not np.array_equal(old[410:], new[410:]):
        raise ValueError("Body outside neck changed")
    return int(np.count_nonzero(np.any(old != new, axis=2)))


def apply(m, root, jobs, cfg):
    records = []
    for job in jobs:
        group = job["group"]
        ids = job["indices"]
        raw_png = (root / f"out{ids[0]}.png").read_bytes()
        tex = m.texture(raw_png)
        old = job["original"]
        dest = m.json["textures"][tex]
        source = m.json["textures"][old]
        if "sampler" in source:
            dest["sampler"] = source["sampler"]
        else:
            dest.pop("sampler", None)
        indices = [ids[0] - 1000] if group == "contour" else ids
        for i in indices:
            mat = m.json["materials"][i]
            for ref in slots(mat, group):
                ref["index"] = tex
            if group == "strands":
                t = mat["extensions"][TOON]
                t["outlineWidthFactor"] *= cfg["hairWidth"]
                t["outlineColorFactor"] = cfg["hairInk"]
        records.append({"group": group, "materials": indices, "old": old, "new": tex})
    return records


def verify(before, after, records):
    doc = copy.deepcopy(after.json)
    if not after.bin.startswith(before.bin):
        raise ValueError("Original buffer changed")
    for rec in records:
        group = rec["group"]
        old, new = rec["old"], rec["new"]
        rec["changedPixels"] = check_layer(
            group, rgba(raw(before, old)), rgba(raw(after, new))
        )
        for i in rec["materials"]:
            mat = doc["materials"][i]
            for p in slots(mat, group):
                if p["index"] != new:
                    raise ValueError("Unexpected layer binding")
                p["index"] = old
            if group == "strands":
                for k in ("outlineWidthFactor", "outlineColorFactor"):
                    mat["extensions"][TOON][k] = before.json["materials"][i][
                        "extensions"
                    ][TOON][k]
    for key in ("textures", "images", "bufferViews"):
        doc[key] = doc[key][: len(before.json[key])]
    doc["buffers"] = before.json["buffers"]
    if doc != before.json:
        raise ValueError("Unrelated model edit")


def build(source, profile, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = load(profile)
    m = Glb(source)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        jobs = prepare(m, cfg, root)
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=240
        )
        records = apply(m, root, jobs, cfg)
        result = root / "Lines.vrm"
        m.save(result)
        verify(Glb(source), Glb(result), records)
        out.mkdir(parents=True)
        (out / result.name).write_bytes(result.read_bytes())
    write(
        out / "lines.json",
        {
            "source": digest(source),
            "result": digest(out / result.name),
            "profile": digest(profile),
            "layers": records,
        },
    )
    print(out, [(r["group"], r["changedPixels"]) for r in records])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "profile", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.source, args.profile, args.output)
