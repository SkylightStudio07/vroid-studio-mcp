"""Review Headset 23 and the paired blinks from matching Unity and WebGL captures."""

import argparse
from pathlib import Path

import numpy as np
from fit_reference import Glb
from headset_fit import arrays, verify
from headset_lift import PAIRS, PARENTS, register, sculpt, validate
from review_headset import UNITY
from review_view_fit import image
from style import load
from transfer import digest, write


def check_model(folder):
    meta = load(folder / "Model/lift.json")
    source = folder / "Before.vrm"
    model = folder / "Model/Portrait.vrm"
    if (
        meta["source"] not in PARENTS
        or digest(source) != meta["source"]
        or digest(model) != meta["result"]
    ):
        raise ValueError("Unexpected Headset version")
    parent = Glb(source)
    mesh = parent.json["meshes"][0]
    names = mesh["extras"]["targetNames"]
    triangles = [parent.view(q["indices"]).reshape(-1, 3) for q in mesh["primitives"]]
    data = arrays(parent)
    expected = sculpt(data, names, triangles)
    checks = validate(data, expected, names, triangles)
    register(parent)
    verify(parent, Glb(model), expected)
    return checks


def masks(folder, name, tag):
    ids = image(folder / f"{name}.vrm.{tag}.ids.png")[:, :, 0]
    if ids.shape != (690, 900):
        raise ValueError("Invalid material capture")
    return ids


def count(ids):
    return {
        name: int((ids == index).sum())
        for name, index in (("iris", 2), ("white", 4), ("mouth", 1))
    }


def report(root):
    u = root / "Unity"
    p = root / "Portable"
    if {digest(f / "Before.vrm") for f in (u, p)} != PARENTS:
        raise ValueError("Incomplete parents")
    result = {k: check_model(root / k) for k in ("Portable", "Unity")}
    labels = load(p / "Before.vrm.labels.json")
    if (
        labels != load(p / "Model/Portrait.vrm.labels.json")
        or labels != load(root / "blink.labels.json")
        or any(
            s not in labels[i]
            for i, s in [(0, "_FaceMouth_"), (1, "_EyeIris_"), (3, "_EyeWhite_")]
        )
    ):
        raise ValueError("Unexpected labels")
    changed = {
        "Gentle",
        "Laugh",
        "Signature",
        "SignatureGaze",
        "Smile",
        "Smirk",
        "SmirkGaze",
        "SmirkHalf",
        "Talk",
        "TalkWarmGaze",
    }
    tags = (
        UNITY
        + ["Smirk", "SmirkHalf", "VowelI", "VowelU", "VowelE", "VowelO", "Gentle"]
        + [k + "Gaze" for k in PAIRS]
    )
    result["unityChangedPixels"] = {}
    for tag in tags:
        result["unityChangedPixels"][tag] = {}
        for mode in ["Off", "On"]:
            a, b = [image(u / f"{n}{mode}{tag}.png") for n in ("Before", "Portrait")]
            delta = int(np.any(a != b, axis=2).sum())
            if bool(delta) != (tag in changed):
                raise ValueError("Unexpected Unity response " + tag)
            result["unityChangedPixels"][tag][mode] = delta
    web = {}
    views = load(root / "camera.json")["views"]
    if len(views) != 26:
        raise ValueError("Missing views")
    for tag in views:
        a, b = [masks(p, k, tag) for k in ("Before", "Model/Portrait")]
        if not np.array_equal(a == 1, b == 1):
            raise ValueError("Mouth moved " + tag)
        old, new = count(a), count(b)
        if new["iris"] < old["iris"] * 0.90 or (
            tag.startswith("TalkWarm") and new != old
        ):
            raise ValueError("Eye drift " + tag)
        web[tag] = {"before": old, "after": new}
    result["web"] = web
    closure = {}
    for k in PAIRS:
        frames = [
            masks(p, "Model/Portrait", k + suffix)
            for suffix in ("Gaze", "Closing", "Closed", "SoftClosed")
        ]
        if not all(np.array_equal(frames[0] == 1, frame == 1) for frame in frames[1:3]):
            raise ValueError("Lip motion during blink")
        counts = [count(f) for f in frames]
        if (
            any(any(c[t] for t in ("iris", "white")) for c in counts[2:])
            or not 0 < counts[1]["iris"] < counts[0]["iris"]
        ):
            raise ValueError("Blink coverage " + k)
        for mode in ("On", "Off"):
            if (
                len(
                    {
                        digest(u / f"Portrait{mode}{k}{tag}.png")
                        for tag in ("Gaze", "Closing", "Closed")
                    }
                )
                != 3
            ):
                raise ValueError("Frozen blink")
        closure[k] = counts
    result["blinkGazeHalfClosedSoftClosed"] = closure
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    write(args.root / "checks.json", report(args.root))
