"""Compare stable Ivory renders and their material masks with the held-out reference."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from shared_style import patch
from style import RENDER, load
from surface_style import light
from transfer import digest, write


def stats(values):
    if not len(values):
        raise ValueError("Empty comparison region")
    return {
        "p05": round(float(np.percentile(values, 5)), 2),
        "median": round(float(np.median(values)), 2),
        "p95": round(float(np.percentile(values, 95)), 2),
        "nearWhite": round(float(np.mean(values >= 250)), 5),
    }


def compare(root, art):
    adapter = load(RENDER / "ivory-ink.json")
    if digest(art) != adapter["art"]:
        raise ValueError("Unexpected target reference")
    log = load(root / "transfer.json")
    if log["source"] not in adapter["models"].values() or log["adapter"] != digest(
        RENDER / "ivory-ink.json"
    ):
        raise ValueError("Unrecognized transfer")
    with Image.open(art) as im:
        ref = np.asarray(im.convert("RGBA"), float)

    def sample(*boxes):
        return stats(
            np.concatenate([light(patch(ref, box)[:, :, :3]).ravel() for box in boxes])
        )

    report = {
        "reference": {
            "bangs": sample([446, 47, 478, 105], [518, 42, 544, 99]),
            "vest": sample([539, 320, 628, 397]),
        }
    }
    iris = {}
    for name, key in [("Before", "source"), ("Styled", "result")]:
        file = name + ".vrm"
        if digest(root / file) != log[key]:
            raise ValueError("Model digest mismatch")
        labels = load(root / (file + ".labels.json"))
        report[name] = {}
        for view in ("art", "front", "half", "blink", "vest"):
            prefix = file + "." + view
            with Image.open(root / (prefix + ".ids.png")) as im:
                ids = np.array(im)[:, :, 0]
            with Image.open(root / (prefix + ".png")) as im:
                y = light(np.asarray(im.convert("RGB"), float))
            if ids.shape != y.shape or y.shape != (920, 840):
                raise ValueError("Unexpected render size")

            def mask(tag, labels=labels, ids=ids):
                (ident,) = [i for i, label in enumerate(labels, 1) if tag in label]
                return ids == ident

            eye = mask("_EyeIris_")
            white = mask("_EyeWhite_")
            row = {
                "iris": int(eye.sum()),
                "sclera": int(white.sum()),
                "liner": int(mask("_FaceEyeline_").sum()),
            }
            if view == "blink" and (eye.any() or white.any()):
                raise ValueError("Eye visible on blink")
            if view != "blink" and not eye.any():
                raise ValueError("Iris not found")
            if name == "Before":
                iris[view] = eye
            else:
                row["irisMaskDelta"] = int((iris[view] != eye).sum())
                if view in ("front", "half", "blink") and row["irisMaskDelta"]:
                    raise ValueError("Iris coverage regression")
            if view == "art":
                row["bangs"] = stats(y[mask("_Ivory_Fringe")])
            if view == "vest":
                row["vest"] = stats(y[mask("_Breastplate")])
            report[name][view] = row
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("art", type=Path)
    args = p.parse_args()
    write(args.folder / "comparison.json", compare(args.folder, args.art))
