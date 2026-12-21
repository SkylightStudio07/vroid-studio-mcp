"""Measure illustration palettes and classify named VRM surfaces conservatively."""

import hashlib
import re
from io import BytesIO

import numpy as np
from fit_reference import region
from PIL import Image

VERSION = "vertex-surface-style/1"
CLASSES = ("hair", "fabric", "denim", "armor", "leather", "metal", "rubber")
RULES = (
    ("metal", r"silver|metal|steel|buckle|carabiner|brass|rails|toothed top zip"),
    ("rubber", r"rubber|tread"),
    ("leather", r"leather|glove|boots?|shoes?|field belt|slant belt"),
    ("denim", r"denim|jeans"),
    ("armor", r"breastplate|knee guard|elbow|armou?r|waistcoat|rear panel"),
    (
        "hair",
        r"hair|fringe|curtain|tuck|bob|veil tips|nape lining|temple curls|locks over cups|wrapped crown|windfall|undercurl|breeze",
    ),
    (
        "fabric",
        r"cloth|sleeve|cuff|collar|jacket|canvas|pouches|pocket|ripstop|straps|webbing|harness|cummerbund|arm panels|zipper tape",
    ),
)
LOCKED = r"skin|face|body|eyes?|iris|pupils?|eyeline|eyeliner|eyelash(?:es)?|eyebrows?|brows?|mouth|lips?|ears?|auricle|plume|parting|emblem|badge|tail|hand|forearm|nightstick|pearl dots"


def words(name):
    name = re.sub(r"^FaceBridge_\d+_", "", name)
    return " ".join(
        re.findall(r"[a-z]+", re.sub("([a-z])([A-Z])", r"\1 \2", name).lower())
    )


def classify(name, exceptions):
    text = words(name)
    if re.search(r"\b(" + LOCKED + r")\b", text):
        return "locked", "protected"
    if name in exceptions:
        kind = exceptions[name]
        if kind not in (*CLASSES, "skip"):
            raise ValueError("Unknown override")
        return kind, "override"
    for kind, pattern in RULES:
        match = re.search(r"\b(" + pattern + r")\b", text)
        if match:
            return kind, match[0]
    return "skip", "no matching label"


def plain_uv0(binding):
    t = binding.get("extensions", {}).get("KHR_texture_transform", {})
    return (
        t.get("texCoord", binding.get("texCoord", 0)) == 0
        and t.get("offset", [0, 0]) == [0, 0]
        and t.get("scale", [1, 1]) == [1, 1]
        and t.get("rotation", 0) == 0
    )


def inventory(model, exceptions):
    mats = model.json["materials"]
    if not exceptions.keys() <= {m.get("name", "") for m in mats}:
        raise ValueError("Unmatched override")
    result = []
    for i, m in enumerate(mats):
        name = m.get("name", "")
        kind, reason = classify(name, exceptions)
        base = m.get("pbrMetallicRoughness", {}).get("baseColorTexture", {})
        toon = m.get("extensions", {}).get("VRMC_materials_mtoon", {})
        shade = toon.get("shadeMultiplyTexture", {})
        if kind in CLASSES and (
            not base
            or not plain_uv0(base)
            or not plain_uv0(shade)
            or shade.get("index") != base["index"]
        ):
            kind, reason = "skip", "unsupported map binding"
        result.append({"id": i, "name": name, "class": kind, "reason": reason})
    return result


def light(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def palette(pixels):
    if len(pixels) < 48:
        raise ValueError("Not enough opaque reference samples")
    rgb = pixels[np.argsort(light(pixels))]

    def tone(q):
        return np.median(
            rgb[int(len(rgb) * (q - 0.01)) : max(1, int(len(rgb) * (q + 0.01)))], axis=0
        ).tolist()

    return [tone(q) for q in (0.04, 0.21, 0.50, 0.83, 0.98)]


def ink_width(image):
    # Dark local minima bounded by brighter pixels on both sides.
    lengths = []
    for axis in [image, image.transpose(1, 0, 2)]:
        value = light(axis[:, :, :3].astype(float))
        for row, opaque in zip(value, axis[:, :, 3] > 240, strict=True):
            black = (row < np.quantile(row, 0.21)) & opaque
            changes = np.flatnonzero(np.diff(np.r_[False, black, False]))
            for a, b in changes.reshape(-1, 2):
                if (
                    0 < a < b < len(row)
                    and opaque[a - 1]
                    and opaque[b]
                    and min(row[a - 1], row[b]) - row[a:b].min() > 15
                ):
                    lengths.append(b - a)
    return float(np.median(lengths)) if lengths else None


def extract(path, samples):
    with Image.open(path) as im:
        image = np.array(im.convert("RGBA"))
    result = {}
    if not samples or not samples.keys() <= set(CLASSES):
        raise ValueError("Invalid sample group")
    for key, rects in samples.items():
        areas = [region(image, box) for box in rects]
        pixels = np.concatenate([a[a[:, :, 3] > 240, :3] for a in areas]).astype(float)
        tones = palette(pixels)
        y = light(np.array(tones))
        widths = [w for a in areas if (w := ink_width(a)) is not None]
        result[key] = {
            "tones": tones,
            "linePx": float(np.median(widths)) if widths else None,
            "contrast": round(float((y[-1] - y[0]) / max(y[2], 30)), 4),
            "samples": len(pixels),
        }
    return {
        "version": VERSION,
        "size": list(image.shape[:2][::-1]),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "classes": result,
    }


def controls(style, target, kind):
    if style.get("version") != VERSION or target.get("version") != VERSION:
        raise ValueError("Unsupported profile")
    family = {"denim": "fabric", "rubber": "leather"}.get(kind, kind)
    palette_entry = target["classes"].get(kind) or target["classes"].get(family)
    if not palette_entry:
        return None
    reference = (
        style["classes"].get(kind) or style["classes"].get(family) or palette_entry
    )
    tones = np.asarray(palette_entry["tones"], float)
    if tones.shape != (5, 3) or not ((tones >= 0) & (tones <= 255)).all():
        raise ValueError("Invalid palette")
    contrast = float(
        np.clip(
            0.65 * palette_entry["contrast"] + 0.35 * reference["contrast"], 0.12, 2.3
        )
    )
    weight = reference["linePx"]
    line = (
        1.0
        if weight is None
        else float(np.clip(weight * 1536 / style["size"][1] / 2.0, 0.7, 1.35))
    )
    return {"tones": tones.tolist(), "contrast": contrast, "line": line}


def sampled_range(model, index, raw):
    with Image.open(BytesIO(raw)) as im:
        rgb = np.array(im.convert("RGBA"))
    # A palette atlas can have most of its pixels unused. Read only the assigned triangles.
    pixels = []
    for mesh in model.json["meshes"]:
        for p in mesh["primitives"]:
            if p.get("material") != index:
                continue
            if (
                "TEXCOORD_0" not in p["attributes"]
                or p.get("mode", 4) != 4
                or "indices" not in p
            ):
                return None
            attr = p["attributes"]["TEXCOORD_0"]
            uv = model.view(attr)[model.view(p["indices"]).ravel()].reshape(-1, 3, 2)
            coords = np.vstack([uv[:, 0], uv.mean(1)])
            x, y = (
                (np.clip(coords, 0, 0.999999) * [rgb.shape[1], rgb.shape[0]])
                .astype(int)
                .T
            )
            pixels.append(rgb[y, x])
    if not pixels:
        return None
    data = np.concatenate(pixels)
    data = data[data[:, 3] > 160, :3].astype(float)
    if len(data) < 12:
        return None
    levels = np.percentile(light(data), [3, 50, 98])
    if levels[-1] - levels[0] < 5:
        return None
    return levels.tolist()
