"""Check Headset stage 20 provenance and paired captures. Likeness remains a visual decision."""

import argparse
from pathlib import Path

import numpy as np
from fit_reference import Glb
from headset_fit import JAW_SOURCES, SOURCES
from jaw import envelope
from review_view_fit import image
from style import load
from transfer import digest, write

UNITY = [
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
    "Signature",
    "Talk",
    "Laugh",
    "Pout",
    "Focus",
    "GazeRight",
]


def widths(path):
    """Front silhouette width every 5 mm above the neutral chin, both sides."""
    model = Glb(path)
    skin = model.json["meshes"][0]["primitives"][2]
    p = model.view(skin["attributes"]["POSITION"]).astype(float) * 1000
    tri = model.view(skin["indices"]).reshape(-1, 3)
    x = np.arange(0.0, 70.01, 0.1)
    h = np.arange(5, 41, 5)
    total = np.zeros_like(h, dtype=float)
    for sign in (1, -1):
        y = envelope(p * [sign, 1, 1], tri, x)
        if (np.diff(y) < -0.001).any() or y[-1] < h[-1]:
            raise ValueError("Non-monotone or incomplete jaw")
        total += np.interp(h, y, x)
    return total.round(2).tolist()


def report(root):
    portable = root / "Portable"
    unity = root / "Unity"
    geometry = {}
    parents = set()
    for folder in (portable, unity):
        meta = load(folder / "Model/sculpt.json")
        parents.add(meta["source"])
        if (
            digest(folder / "Before.vrm") != meta["source"]
            or digest(folder / "Model/Portrait.vrm") != meta["result"]
            or meta["geometry"]["testedPoses"] != 77
            or meta["geometry"]["minAreaRatio"] <= 0
        ):
            raise ValueError("Invalid sculpt " + folder.name)
        geometry[folder.name] = meta["geometry"]
    if (
        parents not in (SOURCES, JAW_SOURCES)
        or digest(root / "Original.png")
        != "85d446e4f8456bbc77c447c1d650447d4418f4b496090a5316bd0257cda286c4"
    ):
        raise ValueError("Unexpected source pair or reference")

    names = load(portable / "Before.vrm.labels.json")
    if names != load(portable / "Model/Portrait.vrm.labels.json") or any(
        part not in names[i]
        for i, part in [(0, "_FaceMouth_"), (1, "_EyeIris_"), (3, "_EyeWhite_")]
    ):
        raise ValueError("Unexpected labels")
    camera = load(root / "camera.json")
    labels = set(camera["labelViews"])
    if (
        not camera["viewFit"]
        or labels != set(camera["views"])
        or len(labels) != 27
        or not {"blink", "blinkTurn", "blinkHigh", "open", "front", "laugh"} <= labels
    ):
        raise ValueError("Incomplete camera set")

    web = {}
    for v in sorted(labels):
        pair = {}
        for f in ("Before", "Model/Portrait"):
            path = portable / f"{f}.vrm.{v}"
            ids = image(str(path) + ".ids.png")[:, :, 0]
            if (
                list(ids.shape[::-1]) != camera["size"]
                or image(str(path) + ".png").shape[:2] != ids.shape
            ):
                raise ValueError("Capture size " + v)
            pair[Path(f).name] = {
                k: int((ids == i).sum())
                for k, i in [("mouth", 1), ("iris", 2), ("white", 4)]
            }
        a, b = pair.values()
        if v.startswith("blink") and (b["iris"] or b["white"]):
            raise ValueError("Incomplete closure " + v)
        if v == "open" and (not a["mouth"] or b["mouth"] < 0.80 * a["mouth"]):
            raise ValueError("Mouth lost")
        if v == "front" and (not b["white"] or not b["iris"]):
            raise ValueError("Eyes lost")
        web[v] = pair

    changes = {}
    for v in UNITY:
        changes[v] = {}
        for state in ("Off", "On"):
            a, b = [image(unity / f"{k}{state}{v}.png") for k in ("Before", "Portrait")]
            delta = int(np.any(a != b, axis=2).sum())
            if not delta:
                raise ValueError("No visible sculpt " + v)
            changes[v][state] = delta
        if v == "Front":
            for k in ("Before", "Portrait"):
                if digest(unity / f"{k}OnFront.png") != digest(
                    unity / f"{k}OffFront.png"
                ):
                    raise ValueError("Front correction active")
    result = {
        "geometry": geometry,
        "webLabelPixels": web,
        "unityChangedPixels": changes,
    }
    if parents == JAW_SOURCES:
        pair = {
            Path(f).stem: widths(unity / f)
            for f in ("Before.vrm", "Model/Portrait.vrm")
        }
        if pair["Portrait"][3] <= pair["Before"][3]:
            raise ValueError("Jaw still pinched at 20 mm")
        result["jawWidthMm"] = {"aboveTipMm": list(range(5, 41, 5)), **pair}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    write(args.root / "checks.json", report(args.root))
