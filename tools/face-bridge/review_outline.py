"""Apparent ink width on the unobscured right jaw of the Headset illustration."""

import argparse
import json
from pathlib import Path

import numpy as np
from review_view_fit import image


def sample(rgb, original):
    if rgb.shape[:2] != ((1536, 1024) if original else (800, 850)):
        raise ValueError("Expected Headset art or the 16-degree matched render")
    edges = [250, 249, 248, 247, 246, 245, 244, 243, 241, 240, 239, 238, 236, 235, 234, 233, 232, 230]
    scale = 1 if original else 5
    spans = []
    for i, y in enumerate(edges):
        x = 527 + i
        if not original:
            x, y = (x - 410) * scale + 2, (y - 120) * scale + 2
        # Red separates the line from both the peach skin and the pink neck.
        r = rgb[y - 5 * scale:y + 5 * scale + 1, x, 0].astype(float)
        floor = min(np.median(r[:scale]), np.median(r[-scale:]))
        # Project vertical samples onto the normal of the local jaw tangent.
        slope = (edges[min(i + 1, 17)] - edges[max(i - 1, 0)]) / (1 if i in (0, 17) else 2)
        spans.append(np.sum(r < floor - 30) / (scale * np.hypot(1, slope)))
    return {"meanPx": round(float(np.mean(spans)), 3),
            "nearChinPx": round(float(np.mean(spans[:9])), 3),
            "nearCheekPx": round(float(np.mean(spans[9:])), 3)}


def review(folder):
    return {name: sample(image(folder / (name + ".png")), name == "Original")
            for name in ("Original", "ArtStock", "ArtBare", "ArtInk", "ArtPressure")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(review(parser.parse_args().folder), indent=2))
