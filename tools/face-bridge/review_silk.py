"""Verify stable Ivory material captures and isolated skin and hair lighting."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from style import RENDER, load
from transfer import digest, write


def read(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def delta(a, b):
    if a.shape != b.shape or a.ndim != 3 or a.shape[2] != 3:
        raise ValueError("Unpaired images")
    return np.max(np.abs(a.astype(np.int16) - b), axis=2)


def coverage(a, b, eye_ids):
    if a.shape != b.shape or a.shape != (680, 1100):
        raise ValueError("Unexpected camera dimensions")
    if any(not np.array_equal(a == key, b == key) for key in eye_ids):
        raise ValueError("Eye coverage changed")
    if np.count_nonzero(a != b) > 2:
        raise ValueError("Unexpected geometry or material change")
    return int(np.count_nonzero(a != b))


def report(folder):
    manifest = load(folder / "silk.json")
    labels = load(folder / "Before.vrm.labels.json")
    for key, basename in [("source", "Before"), ("result", "Silk")]:
        if digest(folder / (basename + ".vrm")) != manifest[key]:
            raise ValueError("Model mismatch")
    if labels != load(folder / "Silk.vrm.labels.json"):
        raise ValueError("Unexpected material change")
    eye = [
        labels.index(name) + 1 for name in load(RENDER / "ivory-eyes.json")["materials"]
    ]
    views = {}
    for name in load(RENDER / "ivory-lid-camera.json")["labelViews"]:
        before, after = [
            read(folder / f"{model}.vrm.{name}.ids.png")[:, :, 0]
            for model in ("Before", "Silk")
        ]
        changes = coverage(before, after, eye)
        if (
            name in ("blink", "blinkHigh", "smile", "smileAngle", "joy")
            and np.isin(after, eye[:2]).any()
        ):
            raise ValueError("Closure changed")
        views[name] = {"labelDelta": changes, "irisPx": int((after == eye[0]).sum())}
    lighting = {}
    for key in [f"{i:02d}" for i in range(13)] + ["Angle-41", "Angle41", "Angle142"]:
        base, skin, lit = [
            read(folder / "Unity" / f"{m}{key}.png") for m in ("Base", "Skin", "Light")
        ]
        skin_px = int(np.count_nonzero(delta(base, skin) > 2))
        hair = delta(skin, lit)
        hair_px = int(np.count_nonzero(hair > 2))
        if not hair_px or (key != "Angle142" and not skin_px):
            raise ValueError(f"Missing response at {key}")
        lighting[key] = {
            "skinPx": skin_px,
            "hairPx": hair_px,
            "hairPeak": int(hair.max()),
        }
    return {"views": views, "lighting": lighting}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    d = parser.parse_args().folder
    write(d / "silk-check.json", report(d))
