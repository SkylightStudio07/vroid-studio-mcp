"""Validate the two Headset builds and compare their material-ID and Unity captures."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from style import load
from transfer import digest, write


def pixels(f):
    with Image.open(f) as im:
        return np.array(im.convert("RGB"))


def occlusion(a, b, eyes, hair):
    if a.shape != b.shape or a.ndim != 2:
        raise ValueError("Input dimensions")
    moved = (a != b) & (np.isin(a, eyes) | np.isin(b, eyes))
    if (moved & ~(np.isin(a, hair) | np.isin(b, hair))).any():
        raise ValueError("Eye change outside hair overlap")
    return int(moved.sum())


def report(root):
    for d in (root / "Unity", root / "Portable"):
        manifest = load(d / "contour.json")
        for name, field in [("Before", "source"), ("Contour", "result")]:
            if digest(d / (name + ".vrm")) != manifest[field]:
                raise ValueError("Build mismatch")
    d = root / "Portable"
    before, after = "Before.vrm", "Contour.vrm"
    labels = load(d / (before + ".labels.json"))
    if labels != load(d / (after + ".labels.json")):
        raise ValueError("Material set")
    for name in (before, after):
        if labels != load(root / "Guard" / (name + ".labels.json")):
            raise ValueError("Control material order")
    eyes = [
        i + 1
        for i, n in enumerate(labels)
        if any(
            s in n for s in ("_EyeIris_", "_EyeWhite_", "_FaceBrow_", "_FaceEyeline_")
        )
    ]
    hair = [
        i + 1
        for i, n in enumerate(labels)
        if n.startswith(
            ("FaceBridge_01_", "FaceBridge_02_", "FaceBridge_03_", "FaceBridge_04_")
        )
    ]
    if len(eyes) != 4 or len(hair) != 4:
        raise ValueError("Missing eye or hair slots")
    views = {}
    camera = load(root / "camera.json")
    guard = load(root / "Guard" / "guard.json")
    if guard.pop("omitForTest") != [labels[i - 1] for i in hair] or guard != camera:
        raise ValueError("Control camera mismatch")
    if len(camera["labelViews"]) != 13 or set(camera["labelViews"]) != set(
        camera["views"]
    ):
        raise ValueError("Expected all Headset views")
    for view in camera["labelViews"]:
        a, b = [pixels(d / f"{n}.{view}.ids.png")[:, :, 0] for n in (before, after)]
        delta = occlusion(a, b, eyes, hair)
        a0, b0 = [
            pixels(root / "Guard" / f"{n}.{view}.ids.png")[:, :, 0]
            for n in (before, after)
        ]
        if np.isin(a0, hair).any() or np.isin(b0, hair).any():
            raise ValueError("Control hair still visible")
        occlusion(a0, b0, eyes, [])
        if view == "front" and not all((b0 == key).any() for key in eyes):
            raise ValueError("Missing visible control eyes")
        if view == "blink" and np.isin(b, eyes[:2]).any():
            raise ValueError("Incomplete blink")
        views[view] = {
            "hairOverlapPx": delta,
            "irisWhiteChanges": int(
                ((a != b) & (np.isin(a, eyes[:2]) | np.isin(b, eyes[:2]))).sum()
            ),
        }
    unity = {}
    for view in (
        "Front",
        "Turn",
        "Side",
        "High",
        "Rear",
        "Near",
        "Far",
        "Backlight",
        "Left",
        "Right",
        "CelFront",
        "CelTurn",
    ):
        old, off, on = [
            pixels(root / "Unity" / f"{n}{view}.png").astype(np.int16)
            for n in ("Before", "Contour", "Live")
        ]
        if not old.shape == off.shape == on.shape == (820, 1100, 3):
            raise ValueError("Unity size")

        def count(a, b):
            return int((np.max(np.abs(a - b), axis=2) > 3).sum())

        unity[view] = {"staticPx": count(old, off), "runtimePx": count(off, on)}
        if not all(unity[view].values()):
            raise ValueError("No visible response")
    return {"views": views, "unity": unity}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    write(root / "checks.json", report(root))
