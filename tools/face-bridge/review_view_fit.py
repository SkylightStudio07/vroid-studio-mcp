"""Check stage 19 model provenance, eye closure and paired captures."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import find_objects, label
from style import load
from transfer import digest, write
from view_fit import SOURCES


def image(path):
    with Image.open(path) as im:
        return np.array(im.convert("RGB"))


def span(ids):
    areas, _n = label(np.isin(ids, (2, 4)))
    counts = np.bincount(areas.ravel())
    eyes = [
        x.stop - x.start
        for i, (_, x) in enumerate(find_objects(areas), 1)
        if counts[i] > 100
    ]
    if len(eyes) != 2:
        raise ValueError("Expected two visible eyes")
    return min(eyes)


def report(root):
    portable = root / "Portable"
    unity = root / "Unity"
    for folder in (portable, unity):
        meta = load(folder / "Model/view.json")
        if (
            meta["source"] not in SOURCES
            or digest(folder / "Before.vrm") != meta["source"]
            or digest(folder / "Model/View.vrm") != meta["result"]
        ):
            raise ValueError("Model mismatch")
    if (
        digest(root / "Original.png")
        != "85d446e4f8456bbc77c447c1d650447d4418f4b496090a5316bd0257cda286c4"
    ):
        raise ValueError("Original reference mismatch")
    camera = load(root / "camera.json")
    if not camera.pop("viewFit") or camera != load(root / "baseline.json"):
        raise ValueError("Camera mismatch")
    names = load(portable / "Before.vrm.labels.json")
    if (
        names != load(portable / "Model/View.vrm.labels.json")
        or "_EyeIris_" not in names[1]
        or "_EyeWhite_" not in names[3]
    ):
        raise ValueError("Unexpected eye labels")
    views = {}
    for v in camera["labelViews"]:
        a, b = [
            image(portable / f"{f}.vrm.{v}.ids.png")[:, :, 0]
            for f in ("Before", "Model/View")
        ]
        delta = int((a != b).sum())
        if (v in ("front", "half", "blink")) != (delta == 0):
            raise ValueError("Unexpected response " + v)
        if v in ("blink", "blinkHigh") and np.isin(b, (2, 4)).any():
            raise ValueError("Incomplete closure")
        if v == "open" and (b == 1).sum() < 0.95 * (a == 1).sum():
            raise ValueError("Mouth lost")
        views[v] = {"changedLabels": delta, "eyePixels": int(np.isin(b, (2, 4)).sum())}
        if v in ("turn", "right", "left"):
            views[v]["farEyeSpan"] = [span(a), span(b)]
            if span(a) >= span(b):
                raise ValueError("Far eye did not widen")
    angles = {}
    for v in [
        "Front",
        "Art",
        "Turn",
        "Mirror",
        "Oblique",
        "Side",
        "Profile",
        "High",
        "Low",
        "Blink",
        "Half",
        "BlinkHigh",
        "Speak",
        "Smile",
        "Wink",
        "Gaze",
        "Perspective",
    ]:
        a, b, c = [image(unity / f"{f}{v}.png") for f in ("Before", "Off", "On")]
        if not a.shape == b.shape == c.shape == (820, 1100, 3):
            raise ValueError("Unexpected Unity dimensions")
        noise = int(np.any(a != b, axis=2).sum())
        moved = int(np.any(b != c, axis=2).sum())
        if noise > 4 or (v == "Front") != (moved == 0):
            raise ValueError("Unexpected Unity change " + v)
        angles[v] = {"inactiveDelta": noise, "correctedDelta": moved}
    return {"portable": views, "unity": angles}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    write(folder / "checks.json", report(folder))
