"""Measure eye coverage, gaze and contrast on paired stable material renders."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from style import RENDER, load
from surface_style import light
from transfer import digest, write


def coverage(before, after, materials):
    if before.shape != after.shape or before.shape != (680, 1100):
        raise ValueError("Unexpected camera size")
    for i in materials:
        if not np.array_equal(before == i, after == i):
            raise ValueError("Eye material boundaries changed")
    return int(np.count_nonzero(before != after))


def centers(eye):
    _y, x = np.where(eye)
    if not (np.any(x < 550) and np.any(x >= 550)):
        raise ValueError("Expected both eyes")
    return [round(float(np.mean(x[x < 550])), 2), round(float(np.mean(x[x >= 550])), 2)]


def report(folder):
    cfg = load(RENDER / "ivory-eye-camera.json")
    manifest = load(folder / "eyes.json")
    output = {}
    for model, key in [("Before.vrm", "source"), ("Eyes.vrm", "result")]:
        if digest(folder / model) != manifest[key]:
            raise ValueError("Mismatched VRM")
    labels = load(folder / "Before.vrm.labels.json")
    if labels != load(folder / "Eyes.vrm.labels.json"):
        raise ValueError("Changed material list")
    iris, white, liner = [
        labels.index(n) + 1 for n in load(RENDER / "ivory-eyes.json")["materials"]
    ]
    for name in cfg["labelViews"]:

        def read(model, suffix, n=name):
            with Image.open(folder / f"{model}.vrm.{n}.{suffix}") as im:
                return np.array(im.convert("RGB"))

        ids = read("Before", "ids.png")[:, :, 0]
        outside = coverage(ids, read("Eyes", "ids.png")[:, :, 0], (iris, white, liner))
        eye = ids == iris
        row = {
            "otherMaterialDeltaPx": outside,
            "iris": int(eye.sum()),
            "sclera": int((ids == white).sum()),
            "liner": int((ids == liner).sum()),
        }
        if name in ("blink", "smile"):
            if eye.any():
                raise ValueError("Visible iris at closure")
        else:
            row["centers"] = centers(eye)
            for model in ["Before", "Eyes"]:
                values = light(read(model, "png")[eye])
                lo, med, hi = np.percentile(values, [10, 50, 90])
                row[model] = {
                    "median": round(float(med), 2),
                    "p90MinusP10": round(float(hi - lo), 2),
                }
        output[name] = row
    motion = np.subtract(output["lookL"]["centers"], output["lookR"]["centers"])
    if not (motion > 25).all():
        raise ValueError("Insufficient horizontal travel")
    output["horizontalTravelPx"] = motion.round(2).tolist()
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    write(args.folder / "eye-check.json", report(args.folder))
