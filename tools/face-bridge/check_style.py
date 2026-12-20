"""Check a style transfer with an invisible-iris control in the same review camera."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb, find_face
from PIL import Image
from search_fit import render, verify_orientation


def structural(original, result):
    a, b = original.json, result.json
    for key in ["nodes", "meshes", "skins", "extensions"]:
        if a[key] != b[key]:
            raise ValueError("Unexpected change to " + key)
    for key in ["images", "textures", "bufferViews"]:
        if a[key] != b[key][:-3]:
            raise ValueError("Expected three appended " + key)
    part, ids, mats = find_face(result)
    for offset, tag in [(-3, "Face_"), (-2, "EyeIris_"), (-1, "FaceEyeline_")]:
        mat = mats[tag]
        expected = len(b["textures"]) + offset
        if (
            mat["pbrMetallicRoughness"]["baseColorTexture"]["index"] != expected
            or mat["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"][
                "index"
            ]
            != expected
        ):
            raise ValueError("Invalid texture binding on " + tag)
    edits = {item["POSITION"] for item in [part["attributes"], *part["targets"]]}
    for index in range(len(a["accessors"])):
        x, y = original.view(index), result.view(index)
        if index in edits:
            x, y = x[ids["EyeIris_"]], y[ids["EyeIris_"]]
        if not np.array_equal(x, y):
            raise ValueError(f"Unexpected change to accessor {index}")
    if not verify_orientation(original, result):
        raise ValueError("Flipped face triangle")
    return {
        "morphs": len(part["targets"]),
        "expressions": sum(
            map(len, b["extensions"]["VRMC_vrm"]["expressions"].values())
        ),
    }


def visibility(result, review):
    cfg = json.loads(review.read_text(encoding="utf-8"))
    names = ["front", "left", "right", "half", "closed", "gazeclose", "wink"]
    views = {k: cfg["views"][k] for k in names}
    model = Glb(result)
    iris = find_face(model)[2]["EyeIris_"]
    # Keep draw order, mesh count and materials identical to the test subject.
    iris["pbrMetallicRoughness"]["baseColorFactor"][3] = 0
    records = {}
    with tempfile.TemporaryDirectory() as tmp:
        control = Path(tmp) / "control.vrm"
        model.save(control)
        render(cfg, control.parent, "control", [control], views, stdout=sys.stderr)
        for view in views:

            def pixels(path, view=view):
                with Image.open(str(path) + "." + view + ".png") as image:
                    return np.asarray(image.convert("RGB"))

            mask = (pixels(result) != pixels(control)).any(axis=2)
            split = int(views[view][5])
            x = np.where(mask)[1]
            eyes = [x[x < split], x[x >= split]]
            records[view] = {
                "count": [len(y) for y in eyes],
                "center": [round(float(y.mean()), 2) if len(y) else None for y in eyes],
            }
    return records


def failures(views):
    errors = []
    for view in ("closed", "gazeclose"):
        if sum(views[view]["count"]):
            errors.append(view)
    if not views["wink"]["count"][0] or views["wink"]["count"][1]:
        errors.append("wink")
    for side in (0, 1):
        if not views["front"]["count"][side] > views["half"]["count"][side] > 0:
            errors.append("blink coverage")
        left, right = (views[k]["center"][side] for k in ("left", "right"))
        if left is None or right is None or right - left < 5:
            errors.append("gaze")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    report = structural(Glb(args.original), Glb(args.result))
    report["sha256"] = hashlib.sha256(args.result.read_bytes()).hexdigest()
    report["visibility"] = visibility(args.result, args.review)
    report["failures"] = failures(report["visibility"])
    print(json.dumps(report, indent=2))
    sys.exit(int(bool(report["failures"])))
