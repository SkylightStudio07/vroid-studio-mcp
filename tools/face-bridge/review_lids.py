"""Check Ivory aperture closure and lid movement using paired material-ID captures."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from style import RENDER, load
from transfer import digest, write


def measure(ids, materials, closed):
    iris, white, lash = materials
    if ids.shape != (680, 1100) or not np.any(ids == lash):
        raise ValueError("Invalid lid capture")
    if closed and np.any((ids == white) | (ids == iris)):
        raise ValueError("Exposed sclera or iris")
    return {
        "iris": int((ids == iris).sum()),
        "white": int((ids == white).sum()),
        "linerY": round(float(np.where(ids == lash)[0].mean()), 2),
    }


def report(folder):
    output = {}
    manifest = load(folder / "lids.json")
    labels = load(folder / "Before.vrm.labels.json")
    if labels != load(folder / "Portrait.vrm.labels.json"):
        raise ValueError("Changed material list")
    materials = [
        labels.index(n) + 1 for n in load(RENDER / "ivory-eyes.json")["materials"]
    ]
    for model, key in [("Before", "source"), ("Portrait", "result")]:
        if digest(folder / (model + ".vrm")) != manifest[key]:
            raise ValueError("Model mismatch")
        for name in load(RENDER / "ivory-lid-camera.json")["labelViews"]:
            with Image.open(folder / f"{model}.vrm.{name}.ids.png") as im:
                ids = np.array(im.convert("RGB"))[:, :, 0]
            closed = name in ("blink", "blinkHigh", "smile", "smileAngle", "joy")
            row = measure(ids, materials, closed and model == "Portrait")
            if name == "wink":
                open_eye = np.isin(ids, materials[:2])
                if open_eye[:, :550].any() == open_eye[:, 550:].any():
                    raise ValueError("Expected exactly one open eye")
            output.setdefault(name, {})[key] = row
    for key in ("iris", "white"):
        if output["eyes"]["source"][key] != output["eyes"]["result"][key]:
            raise ValueError("Neutral aperture changed")
    up, neutral, down = [output[k]["result"]["linerY"] for k in ("up", "eyes", "down")]
    if not up + 3 < neutral < down - 3:
        raise ValueError("Incorrect lid pitch")
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    d = p.parse_args().folder
    write(d / "portrait-check.json", report(d))
