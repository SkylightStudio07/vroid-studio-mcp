"""Check streak fit, lateral hair extent, eye clearance and spring motion."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from style import load
from transfer import digest, write


def streak_error(mask, reference):
    rows = []
    for x, y, width in reference:
        # Exclude the temple inserts and use the connected central strip.
        stripe = mask[round(y), 275:477]
        runs = np.flatnonzero(np.diff(np.r_[False, stripe, False])).reshape(-1, 2)
        if len(runs):
            l, r = max(runs, key=lambda ab: ab[1] - ab[0])
            rows.append([abs(x - (275 + (l + r) / 2)), abs(width - (r - l))])
    if len(rows) < len(reference) * 0.9:
        raise ValueError("Missing central streak")
    dx, dw = np.mean(rows, axis=0)
    return {
        "sampledRows": len(rows),
        "centerErrorPx": round(float(dx), 3),
        "widthErrorPx": round(float(dw), 3),
    }


def review(folder):
    report = load(folder / "hair.json")
    results = {}
    baseline = {}
    for name, key in [("Before", "source"), ("Hair", "result")]:
        path = folder / (name + ".vrm")
        if digest(path) != report[key]:
            raise ValueError("Unexpected model")
        labels = load(folder / (path.name + ".labels.json"))
        row = {}
        for view in ("front", "trace", "high", "half", "blink", "fall"):
            with Image.open(folder / (path.name + "." + view + ".ids.png")) as image:
                ids = np.asarray(image)[:, :, 0]
            if ids.shape != (920, 840):
                raise ValueError("Unexpected frame")

            def mask(tag, ids=ids, labels=labels):
                (i,) = [i for i, n in enumerate(labels, 1) if tag in n]
                return ids == i

            eye = mask("_EyeIris_")
            white = mask("_EyeWhite_")
            if name == "Before":
                baseline[view] = eye
            lost = int((baseline[view] & ~eye).sum())
            if lost or (view == "blink" and (eye.any() or white.any())):
                raise ValueError(f"Eye coverage regression in {view}: {lost}")
            row[view] = {
                "iris": int(eye.sum()),
                "occludedIris": lost,
                "sclera": int(white.sum()),
                "liner": int(mask("_FaceEyeline_").sum()),
            }
            if view == "trace":
                row["streak"] = streak_error(mask("_Graphite_Ribbon"), report["stroke"])
            if view == "fall":
                _y, x = np.where(
                    np.isin(
                        ids,
                        [i for i, n in enumerate(labels, 1) if n.endswith("_Cascade")],
                    )
                )
                if not len(x) or x.min() == 0 or x.max() == 839:
                    raise ValueError("Cropped main cascade")
                extent = np.array([420 - x.min(), x.max() - 420]) / 0.7
                row["wings"] = {
                    "extentMm": extent.round(1).tolist(),
                    "meanErrorMm": round(
                        float(abs(extent - report["targetMm"]).mean()), 2
                    ),
                }
        motion = load(folder / (path.name + ".motion.json"))
        if len(motion["headLocalTipsMm"]) != 210 or len(motion["results"]) != 3:
            raise ValueError("Incomplete motion check")
        row["motion"] = motion["results"]
        if any(r["contacts"] for r in row["motion"]):
            raise ValueError("Hair joint penetration")
        results[name] = row
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    write(args.folder / "hair-check.json", review(args.folder))
