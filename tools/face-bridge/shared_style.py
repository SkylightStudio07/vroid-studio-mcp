"""Measure common graphic features of marked, transparent character art."""

import argparse
from pathlib import Path

import numpy as np
from jaw import reference
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from style import load
from surface_style import ink_width, light
from transfer import digest, write

SCHEMA = "shared-ink/1"


def patch(art, box):
    x, y, r, b = box
    if not (0 <= x < r <= art.shape[1] and 0 <= y < b <= art.shape[0]):
        raise ValueError("Bad sample rectangle")
    region = art[y:b, x:r]
    if (region[:, :, 3] < 240).mean() > 0.05:
        raise ValueError("Keep reference samples inside the silhouette")
    return region


def features(path, marks):
    slope, _ = reference(
        path,
        {
            "art": marks["art"],
            "version": 1,
            "tip": marks["chin"],
            "left": marks["jaw"][0],
            "right": marks["jaw"][1],
        },
    )
    with Image.open(path) as im:
        art = np.array(im.convert("RGBA"), float)

    def crop(name):
        return patch(art, marks[name])[:, :, :3]

    y = light(art[:, :, :3])
    eye = np.asarray(marks["eye"], float)
    if (
        eye.ndim != 2
        or eye.shape[1] != 2
        or len(eye) < 3
        or not np.isfinite(eye).all()
        or np.any((eye[:, 0] < 0) | (eye[:, 0] > art.shape[1] - 1))
        or np.any((eye[:, 1] < 7) | (eye[:, 1] >= art.shape[0] - 7))
    ):
        raise ValueError("Lid outside sampling area")
    span = np.linalg.norm(eye[-1] - eye[0])
    if span < 24 or np.any(np.diff(eye[:, 0]) <= 0):
        raise ValueError("Expected left-to-right lid anchors")
    # Sample the ink core on transects across the middle half of the eyelid.
    xx = np.linspace(eye[0, 0], eye[-1, 0], 40)[8:-8]
    yy = np.interp(xx, eye[:, 0], eye[:, 1])
    offsets = np.arange(-7, 7.1, 0.25)
    rows = yy[:, None] + offsets
    if (
        art[np.rint(rows).astype(int), np.rint(xx[:, None]).astype(int), 3] < 240
    ).mean() > 0.05:
        raise ValueError("Lid samples outside silhouette")
    samples = map_coordinates(
        y, [rows, np.broadcast_to(xx[:, None], rows.shape)], order=1
    )
    low = np.percentile(samples, 7, axis=1)
    high = np.percentile(samples, 90, axis=1)
    if np.median(high - low) < 55:
        raise ValueError("Insufficient ink contrast")
    dark = samples < (low + 0.43 * (high - low))[:, None]
    widths = []
    for row in dark:
        runs = np.flatnonzero(np.diff(np.r_[False, row, False])).reshape(-1, 2)
        if len(runs):
            a, b = min(runs, key=lambda pair: abs(pair.mean() - len(offsets) / 2))
            widths.append((b - a) * 0.25)
    if len(widths) < 12:
        raise ValueError("Missing upper lid")
    x0, y0, w, h = marks["iris"]
    iris = light(
        patch(art, [x0 - w // 2, y0 - h // 2, x0 + w // 2, y0 + h // 2])[:, :, :3]
    )
    lower = marks["lower"]
    opening = lower[1] - np.interp(lower[0], eye[:, 0], eye[:, 1])
    eyes = np.asarray(marks["eyeCenters"], float)
    axis = eyes[1] - eyes[0]
    if axis[0] < 24 or not 0 < opening < span or not eye[0, 0] < lower[0] < eye[-1, 0]:
        raise ValueError("Bad eye centers or aperture")
    axis /= np.linalg.norm(axis)
    leveled = eye @ np.array([-axis[1], axis[0]])
    inner = 0 if eye[0, 0] > eyes[:, 0].mean() else -1
    directions = np.diff(eye, axis=0)
    angles = np.arctan2(directions[:, 1], directions[:, 0])
    skin, cheek = crop("skin"), crop("cheek")
    hair = crop("hair")
    glint = light(crop("glint"))
    # Use local prominence so a pale blonde patch and a dark one are comparable.
    peak = np.percentile(glint, 95, axis=0) - np.median(glint, axis=0)
    bright = glint > np.median(glint, axis=0) + 0.55 * peak
    if (peak > 6).sum() < 5:
        raise ValueError("Indistinct glint")
    stroke = ink_width(patch(art, marks["hair"]))
    if stroke is None:
        raise ValueError("Missing hair strokes")
    metrics = {
        "jawSlope": slope,
        "eyeSeparation": np.linalg.norm(eyes[1] - eyes[0]) / span,
        "chinDistance": np.linalg.norm(eyes.mean(0) - marks["chin"]) / span,
        "aperture": opening / span,
        "innerDrop": (leveled[inner] - leveled.min()) / span,
        "lidTurnDegrees": np.degrees(abs(angles[-1] - angles[0])),
        "inkLuma": np.median(low) / 255,
        "lidWeight": np.median(widths) / span,
        "lidContrast": np.median(high - low) / 255,
        "irisWidth": w / span,
        "irisGradient": (np.median(iris[-4:]) - np.median(iris[:4])) / 255,
        "irisDarkShare": np.mean(iris < np.percentile(iris, 90) * 0.48),
        "cheekRed": (
            np.median(cheek[:, :, 0] - cheek[:, :, 1])
            - np.median(skin[:, :, 0] - skin[:, :, 1])
        )
        / 255,
        "skinSpread": np.ptp(np.percentile(light(skin), [10, 90])) / 255,
        "glintSpan": np.median(bright.sum(0)[peak > 6]) / span,
        "glintContrast": np.median(peak[peak > 6]) / 255,
        "hairInk": stroke / span,
        "strandContrast": np.percentile(
            abs(light(hair) - gaussian_filter(light(hair), 1.25)), 93
        )
        / 255,
    }
    for mark in ("nose", "lip"):
        values = light(crop(mark))
        metrics[mark + "Contrast"] = np.ptp(np.percentile(values, [5, 90])) / 255
    for kind in ("fabric", "armor"):
        boxes = [patch(art, b) for b in marks[kind]]
        values = [light(b[:, :, :3]) for b in boxes]
        widths = [v for b in boxes if (v := ink_width(b)) is not None]
        if not widths:
            raise ValueError("No measured " + kind + " strokes")
        metrics[kind + "Ink"] = np.median(widths) / span
        metrics[kind + "Contrast"] = np.median(
            [np.ptp(np.percentile(v, [5, 95])) / max(20, np.median(v)) for v in values]
        )
        metrics[kind + "Detail"] = np.median(
            [
                np.percentile(abs(v - gaussian_filter(v, 1.5)), 95)
                / max(20, np.median(v))
                for v in values
            ]
        )
    return {k: round(float(v), 6) for k, v in metrics.items()}


def consensus(rows):
    if len(rows) < 2 or len({r["art"] for r in rows}) != len(rows):
        raise ValueError("Use at least two distinct originals")
    out = {}
    for key in rows[0]["features"]:
        values = np.array([r["features"][key] for r in rows])
        if not np.isfinite(values).all():
            raise ValueError("Non-finite measurement")
        mid = np.median(values)
        # Attenuate features that vary strongly across examples.
        spread = np.ptp(values) / max(abs(mid), 0.01)
        out[key] = {
            "value": round(float(mid), 6),
            "agreement": round(float(1 / (1 + spread**2)), 5),
        }
    return out


def extract(layout, images):
    marks = load(layout)
    if marks["version"] != 1 or len(images) != len(marks["sources"]):
        raise ValueError("Supply all annotated originals in manifest order")
    rows = [
        {"name": m["name"], "art": digest(path), "features": features(path, m)}
        for path, m in zip(images, marks["sources"], strict=True)
    ]
    return {
        "schema": SCHEMA,
        "layout": digest(layout),
        "donors": rows,
        "shared": consensus(rows),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("images", nargs="+", type=Path)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    write(args.output, extract(args.layout, args.images))
