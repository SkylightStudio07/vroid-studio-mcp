"""Check Headset stage 20 provenance and paired captures. Likeness remains a visual decision."""

import argparse
from pathlib import Path

import numpy as np
from headset_fit import SOURCES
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
        parents != SOURCES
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
    return {"geometry": geometry, "webLabelPixels": web, "unityChangedPixels": changes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    write(args.root / "checks.json", report(args.root))
