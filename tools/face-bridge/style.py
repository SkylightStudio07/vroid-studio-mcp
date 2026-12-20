"""Compile an annotated portrait into an editable VRM face style, then apply it offline."""

import argparse
import json
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from fit_reference import Glb, find_face, measure, smooth
from ink import RENDER, bind, calibrate, shape
from PIL import Image
from search_fit import verify

VERSION = "vroid-face-style/1"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def extract(reference, marks, recipe, samples):
    metrics = measure(reference, marks["reference"])
    iris = calibrate(recipe, reference)
    with Image.open(reference) as image:
        rgb = np.asarray(image.convert("RGB"))

    def sample(key):
        x, y = samples[key]
        if not (2 <= x < image.width - 2 and 2 <= y < image.height - 2):
            raise ValueError("Outside portrait: " + key)
        return np.median(rgb[y - 2 : y + 3, x - 2 : x + 3], axis=(0, 1)).tolist()

    eye = max(metrics["eyes"], key=lambda e: e["iris"])
    ratio = eye["thickness"] / eye["opening"]
    iris["lashWeight"] = float(np.clip(ratio / 0.304, 0.8, 1.17))
    iris["creaseColor"] = (
        (np.array(sample("crease")) * [0.86, 0.75, 0.64]).round().tolist()
    )
    geometry = {key: value for key, value in recipe.items() if key.endswith("Mm")}
    geometry["medialDropMm"] *= float(
        np.clip(eye["medial"] / eye["opening"] / 0.22, 0.5, 1.5)
    )
    geometry["wingDropMm"] *= float(
        np.clip(1 + (eye["slope"] / eye["opening"] + 0.057), 0.65, 1.4)
    )
    return {
        "version": VERSION,
        "measurements": metrics,
        "iris": iris,
        "geometry": geometry,
        "edits": [],
        "skin": {
            "skinTone": metrics["skin"],
            "flush": sample("flush"),
            "shadow": sample("shadow"),
            "skinMix": 0.42,
            "rouge": 0.65,
            "nose": 0.58,
            "fringeShade": 0.43,
            "softness": 2.6,
        },
        "mtoon": {"shadingShiftFactor": 0.22, "shadingToonyFactor": 0.91},
    }


def layout(model):
    part, ids, mats = find_face(model)
    attr = part["attributes"]
    xyz = model.view(attr["POSITION"]).copy()
    uv = model.view(attr["TEXCOORD_0"]).copy()
    eyes = ids["EyeIris_"]
    liner = ids["FaceEyeline_"]
    center = np.median(np.abs(xyz[eyes]), axis=0)
    scale = float(center[0] / 0.044)
    if not 0.75 < scale < 1.25 or not 0.025 < center[2] < 0.09 or center[1] < 0.5:
        raise ValueError("Expected upright, metre-scale VRoid face")
    for tag, probes in [
        ("FaceEyeline_", [(0.55, 0.38), (0.715, 0.436), (0.80, 0.482), (0.69, 0.54)]),
        ("EyeIris_", [(0.75, 0.50), (0.72, 0.61)]),
    ]:
        if mats[tag].get("alphaMode") != "BLEND":
            raise ValueError("Expected alpha-blended " + tag)
        for sign in (-1, 1):
            points = ids[tag][sign * xyz[ids[tag], 0] > 0]
            for u, v in probes:
                anchor = np.array([0.5 + sign * (u - 0.5), v])
                if (
                    not len(points)
                    or np.min(np.linalg.norm(uv[points] - anchor, axis=1)) > 0.048
                ):
                    raise ValueError("Missing UV anchor on " + tag)
    if np.any((uv[liner, 0] - 0.5) * xyz[liner, 0] <= 0):
        raise ValueError("Unexpected mirrored eyeliner layout")
    origin = np.array(
        [0, center[1] - 1.4994 * scale, center[2] - 0.0539 * scale], dtype=np.float32
    )
    return (origin, scale), bool(uv[liner, 1].min() < 0.06)


def brush(model, edits):
    """Resolve per-side UV handles or native vertex IDs into fixed rest-space offsets."""
    p, ids, _ = find_face(model)
    xyz = model.view(p["attributes"]["POSITION"])
    uv = model.view(p["attributes"]["TEXCOORD_0"])
    shifts = np.zeros_like(xyz)
    allowed = np.union1d(ids["Face_"], ids["FaceEyeline_"])
    for edit in edits:
        side = {"left": 1, "right": -1, "both": 0}[edit["side"]]
        delta = np.asarray(edit["deltaMm"], float)
        radius = float(edit["radiusMm"])
        if delta.shape != (3,) or not 0 <= radius <= 20 or not np.isfinite(delta).all():
            raise ValueError("Invalid brush")
        for sign in [side] if side else [-1, 1]:
            if "vertex" in edit:
                anchor = edit["vertex"]
                if not side or anchor not in allowed or sign * xyz[anchor, 0] <= 0:
                    raise ValueError(
                        "Choose one side and a matching face or eyeliner vertex"
                    )
            else:
                u, v = edit["uv"]
                ribbon = ids["FaceEyeline_"]
                distance = np.linalg.norm(
                    uv[ribbon] - [0.5 + sign * (u - 0.5), v], axis=1
                )
                if not 0.5 < u <= 1 or not distance.min() <= 0.04:
                    raise ValueError("UV handle outside lash ribbon")
                anchor = ribbon[distance.argmin()]
            if (
                abs(xyz[anchor, 1] - np.median(xyz[ids["EyeIris_"], 1])) > 0.035
                or xyz[anchor, 2] < 0.02
            ):
                raise ValueError("Handle outside eye region")
            area = (
                allowed if edit.get("surface", "lid") == "lid" else ids["FaceEyeline_"]
            )
            if edit.get("surface", "lid") not in ("lid", "liner") or anchor not in area:
                raise ValueError("Invalid brush surface")
            if radius == 0:
                area, weight = np.array([anchor]), np.ones(1)
            else:
                area = area[sign * xyz[area, 0] > 0]
                weight = smooth(
                    1 - np.linalg.norm(xyz[area] - xyz[anchor], axis=1) * 1000 / radius
                )
            shifts[area] += weight[:, None] * delta * [sign * 0.001, 0.001, 0.001]
    if np.linalg.norm(shifts, axis=1).max() > 0.00401:
        raise ValueError("Combined displacement exceeds 4 mm")
    return shifts


def texture(model, mat):
    doc = model.json
    index = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
    image = doc["images"][doc["textures"][index]["source"]]
    view = doc["bufferViews"][image["bufferView"]]
    start = view.get("byteOffset", 0)
    return bytes(model.bin[start : start + view["byteLength"]])


def target_iris(model, iris):
    mat = find_face(model)[2]["EyeIris_"]
    with Image.open(BytesIO(texture(model, mat))) as image:
        pixels = np.asarray(image.convert("RGBA"))
    h, w = pixels.shape[:2]
    patch = pixels[int(0.58 * h) : int(0.65 * h), int(0.217 * w) : int(0.29 * w)]
    colors = patch[patch[:, :, 3] > 160, :3]
    if not len(colors):
        raise ValueError("Missing iris pigment")
    light = np.median(colors, axis=0)
    iris["honey"] = (light * 0.94).round().tolist()
    iris["sand"] = (light * 0.77).round().tolist()
    if light[2] > light[0]:
        iris.update(rim=[32, 30, 56], plum=[19, 16, 47])


def skin_data(model, frame, params):
    origin, scale = frame
    center = origin + np.array([0, 1.4994, 0.0539]) * scale
    skin = find_face(model)[2]["Face_"]
    data = {"params": params, "fringe": []}
    for mesh in model.json["meshes"]:
        for prim in mesh["primitives"]:
            mat = model.json["materials"][prim["material"]]
            if mat is not skin and "fringe" not in mat.get("name", "").lower():
                continue
            idx = model.view(prim["indices"]).ravel()
            attr = prim["attributes"]
            points = (model.view(attr["POSITION"])[idx] - center) / scale
            if mat is skin:
                data["points"] = points.ravel().tolist()
                data["uv"] = model.view(attr["TEXCOORD_0"])[idx].ravel().tolist()
            else:
                data["fringe"].extend(points.ravel().tolist())
    return data


def validate(style):
    if style["version"] != VERSION:
        raise ValueError("Unsupported style version")
    for key in (
        "wingDropMm",
        "lowerDropMm",
        "medialDropMm",
        "angularMm",
        "foldLiftMm",
        "faceOutlineMm",
        "hairOutlineMm",
    ):
        if not 0 <= style["geometry"][key] <= (8 if key == "foldLiftMm" else 3):
            raise ValueError("Invalid " + key)
    for section in ("iris", "skin", "mtoon"):
        for key, value in style[section].items():
            if isinstance(value, list):
                if len(value) != 3 or not all(0 <= v <= 255 for v in value):
                    raise ValueError("Invalid RGB " + key)
            elif not 0 <= value <= {"softness": 8, "lashWeight": 1.4}.get(key, 1):
                raise ValueError("Invalid " + key)
    if not set(style["mtoon"]) == {"shadingShiftFactor", "shadingToonyFactor"}:
        raise ValueError("Invalid MToon controls")
    if any(
        style["iris"][k] <= 0
        for k in ("radius", "pupilWidth", "pupilHeight", "lashWeight")
    ):
        raise ValueError("Positive eye dimensions required")


def apply_style(source, style, output, keep_color=False):
    validate(style)
    model = Glb(source)
    frame, stock = layout(model)
    iris = dict(style["iris"], stockLayout=float(stock))
    if keep_color:
        target_iris(model, iris)
    sculpt = brush(model, style["edits"])
    original = Glb(source)
    mats = shape(model, style["geometry"], frame=frame)
    part = find_face(model)[0]
    indices = [a["POSITION"] for a in [part["attributes"], *part["targets"]]]
    changes = {i: model.view(i) - original.view(i) for i in indices}
    for strength in (1.0, 0.85, 0.7, 0.55, 0.4, 0.25):
        for i in indices:
            rest = original.view(i)
            model.write(
                i, rest + changes[i] * strength + (sculpt if i == indices[0] else 0)
            )
        if verify(original, model):
            break
    else:
        raise ValueError(
            "Deformation flips a triangle. Reduce displacement or increase radius."
        )
    skin = mats["Face_"]
    data = skin_data(model, frame, style["skin"])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        palette = folder / "bake.json"
        palette.write_text(
            json.dumps({"iris": iris, "skin": data}, allow_nan=False), encoding="utf-8"
        )
        (folder / "albedo.png").write_bytes(texture(model, skin))
        subprocess.run(
            ["node", str(RENDER / "bake.mjs"), tmp, str(palette)],
            check=True,
            timeout=120,
        )
        index = model.texture((folder / "face.png").read_bytes())
        bind(model, mats, style["geometry"], folder)
        toon = skin["extensions"]["VRMC_materials_mtoon"]
        skin["pbrMetallicRoughness"]["baseColorTexture"]["index"] = index
        toon["shadeMultiplyTexture"]["index"] = index
        toon.update(style["mtoon"])
        save(model, output)
    return {
        "strength": strength,
        "frameScale": frame[1],
        "stockLayout": stock,
        "brushVertices": int(np.any(sculpt, axis=1).sum()),
        "fringeTriangles": len(data["fringe"]) // 9,
        "iris": iris["honey"],
    }


def save(model, output):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "result.vrm"
        model.save(path)
        with output.open("xb") as stream:
            stream.write(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    compile_style = commands.add_parser("extract")
    compile_style.add_argument("reference", type=Path)
    compile_style.add_argument("output", type=Path)
    for key, default in [
        ("marks", "headset"),
        ("recipe", "headset-ink"),
        ("samples", "style-samples"),
    ]:
        compile_style.add_argument(
            "--" + key, type=Path, default=RENDER / (default + ".json")
        )
    for name in ["apply", "sculpt"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("profile", type=Path)
        cmd.add_argument("output", type=Path)
        if name == "apply":
            cmd.add_argument("--keep-color", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output path")
    if args.action == "extract":
        profile = extract(
            args.reference, load(args.marks), load(args.recipe), load(args.samples)
        )
        validate(profile)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(profile, f, indent=2, allow_nan=False)
    elif args.output.suffix.lower() != ".vrm":
        parser.error("Use a .vrm output")
    elif args.action == "apply":
        print(
            json.dumps(
                apply_style(
                    args.source, load(args.profile), args.output, args.keep_color
                )
            )
        )
    else:
        original = Glb(args.source)
        model = Glb(args.source)
        part, _, _ = find_face(model)
        key = part["attributes"]["POSITION"]
        shifts = brush(model, load(args.profile)["edits"])
        model.write(key, model.view(key) + shifts)
        if not np.any(shifts) or not verify(original, model):
            raise ValueError("Empty edit or triangle flip")
        save(model, args.output)


if __name__ == "__main__":
    main()
