"""Check Headset stage 20–21 provenance and paired captures. Likeness remains a visual decision."""

import argparse
from pathlib import Path

import numpy as np
from fit_reference import Glb
from headset_fit import (
    CONTOUR_SOURCES,
    JAW_SOURCES,
    SMILE_SOURCES,
    SOURCES,
    arrays,
    validate_smile,
)
from jaw import envelope
from lines import raw, rgba, verify
from midface import PARENTS, validate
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


def reference_offsets(ids):
    """Visible boundaries in the original 1024 x 1536 Headset art, in pixels."""
    if ids.shape != (800, 850):
        raise ValueError("Unexpected reference frame")
    # The camera crops at (410,120) and magnifies each source pixel five times.
    skin = ids == 3
    cheek = skin[522:563:5]
    jaw = skin[:, 587:673:5]
    tip = skin[:, 487:558:5]
    if not (cheek.any(axis=1).all() and jaw.any(axis=0).all() and tip.any()):
        raise ValueError("Incomplete reference contour")
    x = 410 + cheek.argmax(axis=1) / 5
    y = 120 + (len(jaw) - jaw[::-1].argmax(axis=0)) / 5
    art_left = [459, 460, 460, 461, 461, 462, 463, 463, 464]
    art_right = [
        250,
        249,
        248,
        247,
        246,
        245,
        244,
        243,
        241,
        240,
        239,
        238,
        236,
        235,
        234,
        233,
        232,
        230,
    ]
    return {
        "leftCheekOutward": round(float(np.mean(art_left - x)), 1),
        "chinAbove": round(float(262 - (120 + (np.nonzero(tip)[0].max() + 1) / 5)), 1),
        "rightJawMeanAbsolute": round(float(np.abs(art_right - y).mean()), 1),
    }


def reference_report(root):
    if load(root / "camera.json") != load(
        Path(__file__).with_name("render") / "headset-reference-20c.json"
    ):
        raise ValueError("Reference cameras changed")
    labels = load(root / "Before.vrm.labels.json")
    if (
        labels != load(root / "Engineer.vrm.labels.json")
        or "_Face_00_SKIN" not in labels[2]
    ):
        raise ValueError("Unexpected reference skin labels")
    return {
        str(yaw): {
            name: reference_offsets(image(root / f"{name}.vrm.y{yaw}.ids.png")[:, :, 0])
            for name in ("Before", "Engineer")
        }
        for yaw in (13, 16, 20, 23)
    }


def check_skin(folder, meta):
    if meta["shader"] != digest(Path(__file__).parent / "render/midface.frag"):
        raise ValueError("Unknown portable shader")
    old, new = Glb(folder / "Before.vrm"), Glb(folder / "Model/Portrait.vrm")
    (layer,) = meta["layers"]
    if layer["materials"] != [2] or layer["group"] != "midface":
        raise ValueError("Unexpected skin material")
    verify(old, new, meta["layers"])
    checks = validate(rgba(raw(old, layer["old"])), rgba(raw(new, layer["new"])))
    if checks != meta["checks"]:
        raise ValueError("Skin measurements changed")
    return checks


def check_midface(root):
    unity = root / "Unity"
    portable = root / "Portable"
    for v in UNITY:
        static, dynamic, base = [
            digest(unity / f"Portrait{k}{v}.png") for k in ("Static", "Dynamic", "On")
        ]
        if static != base or (static == dynamic) != (v in ("Side", "Profile")):
            raise ValueError("Unexpected nose response " + v)
    # The fixed Art camera places the nose here. Hair shadows change elsewhere.
    left, right = [
        image(unity / f"PortraitLight{side}.png")[457:510, 608:652, :3].astype(int)
        for side in ("Left", "Right")
    ]
    if not np.any(np.abs(left - right) > 5):
        raise ValueError("No local nose response to light")
    views = {
        a + b
        for a in ("Art", "Front", "Mirror")
        for b in ("Left", "Right", "Above", "Front")
    }
    if set(load(root / "light.json")["views"]) != views:
        raise ValueError("Incomplete lighting views")
    changes = {}
    for v in sorted(views):
        a, b = [
            image(portable / f"{k}.vrm.{v}.png") for k in ("Before", "Model/Portrait")
        ]
        if a.shape != b.shape or a.shape[:2] != (450, 600) or np.array_equal(a, b):
            raise ValueError("Invalid light pair " + v)
        changes[v] = int(np.any(a != b, axis=2).sum())
    return changes


def lip_marks(frame):
    """Screen coordinates of dark strokes in the fixed Headset mouth crop."""
    if frame.shape[:2] == (1536, 1024):
        scale, x, y = 1, 0, 0
    elif frame.shape[:2] == (800, 850):
        scale, x, y = 5, 410, 120
    else:
        raise ValueError("Unexpected art camera")
    green = frame[
        (228 - y) * scale : (242 - y) * scale, (486 - x) * scale : (521 - x) * scale, 1
    ]
    ink = np.maximum(211 - green.astype(float), 0)
    xs = 486 + (np.arange(ink.shape[1]) + 0.5) / scale
    ys = 228 + (np.arange(ink.shape[0]) + 0.5) / scale
    marks = {}
    for key, start in [("left", 496), ("middle", 503), ("right", 509)]:
        weight = ink[:, (xs >= start) & (xs < start + 3)].sum(1)
        if not weight.any():
            raise ValueError("Mouth stroke missing")
        marks[key] = round(float(np.average(ys, weights=weight)), 3)
    marks["weightedX"] = round(float(np.average(xs, weights=ink.sum(0))), 3)
    return marks


def check_smile(folder, meta):
    old, new = [Glb(folder / f) for f in ("Before.vrm", "Model/Portrait.vrm")]
    mesh = old.json["meshes"][0]
    tri = np.concatenate(
        [old.view(q["indices"]).reshape(-1, 3) for q in mesh["primitives"]]
    )
    result = validate_smile(
        arrays(old), arrays(new), tri, mesh["extras"]["targetNames"]
    )
    if result.keys() != meta["geometry"]["lipSweep"].keys() or any(
        not np.allclose(v, meta["geometry"]["lipSweep"][k]) for k, v in result.items()
    ):
        raise ValueError("Unexpected lip sweep")
    (layer,) = meta["layers"]
    if (
        layer["materials"] != [2]
        or layer["group"] != "smile"
        or meta["shader"] != digest(Path(__file__).parent / "render/smile.frag")
    ):
        raise ValueError("Unexpected smile layer")
    a, b = [rgba(raw(model, layer[key])) for model, key in [(old, "old"), (new, "new")]]
    y, x = np.nonzero(np.any(a != b, axis=2))
    if (
        not np.array_equal(a[:, :, 3], b[:, :, 3])
        or not len(x)
        or len(x) != layer["changedPixels"]
        or (abs(x - 511.5) > 69).any()
        or (abs(y - 777) > 17).any()
    ):
        raise ValueError("Unexpected lip mask")


def report(root):
    portable = root / "Portable"
    unity = root / "Unity"
    geometry = {}
    midface = (portable / "Model/midface.json").exists()
    parents = set()
    for folder in (portable, unity):
        meta = load(folder / ("Model/midface.json" if midface else "Model/sculpt.json"))
        parents.add(meta["source"])
        if (
            digest(folder / "Before.vrm") != meta["source"]
            or digest(folder / "Model/Portrait.vrm") != meta["result"]
            or (
                not midface
                and (
                    meta["geometry"]["testedPoses"] != 77
                    or meta["geometry"]["minAreaRatio"] <= 0
                )
            )
        ):
            raise ValueError("Invalid sculpt " + folder.name)
        geometry[folder.name] = (
            check_skin(folder, meta) if midface else meta["geometry"]
        )
    if (
        parents
        not in (
            (PARENTS,)
            if midface
            else (SOURCES, JAW_SOURCES, CONTOUR_SOURCES, SMILE_SOURCES)
        )
        or digest(root / "Original.png")
        != "85d446e4f8456bbc77c447c1d650447d4418f4b496090a5316bd0257cda286c4"
    ):
        raise ValueError("Unexpected source pair or reference")

    smile = parents == SMILE_SOURCES
    if smile:
        for folder in (portable, unity):
            check_smile(folder, load(folder / "Model/sculpt.json"))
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
        if smile and any(a[k] != b[k] for k in ("iris", "white")):
            raise ValueError("Eye visibility changed " + v)
        if midface and (
            a != b
            or digest(portable / f"Before.vrm.{v}.ids.png")
            != digest(portable / f"Model/Portrait.vrm.{v}.ids.png")
        ):
            raise ValueError("Material coverage changed " + v)
        if v.startswith("blink") and (b["iris"] or b["white"]):
            raise ValueError("Incomplete closure " + v)
        if v == "open" and (not a["mouth"] or b["mouth"] < 0.80 * a["mouth"]):
            raise ValueError("Mouth lost")
        if v == "front" and (not b["white"] or not b["iris"]):
            raise ValueError("Eyes lost")
        web[v] = pair

    changes = {}
    extra = (
        ["SmirkHalf", "Smirk", "VowelI", "VowelU", "VowelE", "VowelO"] if smile else []
    )
    for v in UNITY + extra:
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
    if parents in (JAW_SOURCES, CONTOUR_SOURCES):
        pair = {
            Path(f).stem: widths(unity / f)
            for f in ("Before.vrm", "Model/Portrait.vrm")
        }
        if (
            parents == CONTOUR_SOURCES
            and abs(pair["Portrait"][3] - pair["Before"][3]) > 1
        ):
            raise ValueError("Frontal width drift at 20 mm")
        if parents == JAW_SOURCES and pair["Portrait"][3] <= pair["Before"][3]:
            raise ValueError("Jaw still pinched at 20 mm")
        result["jawWidthMm"] = {"aboveTipMm": list(range(5, 41, 5)), **pair}
    if midface:
        result["skinChanges"] = result.pop("geometry")
        result["lightChangedPixels"] = check_midface(root)
    if smile:
        result["mouthPixels"] = {"original": lip_marks(image(root / "Original.png"))}
        for yaw in (13, 16, 20, 23):
            result["mouthPixels"][str(yaw)] = {
                k: lip_marks(image(root / f"Reference/{k}.vrm.y{yaw}.png"))
                for k in ("Before", "Engineer")
            }
    if parents == CONTOUR_SOURCES or midface or smile:
        result["referencePixels"] = reference_report(root / "Reference")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    write(args.root / "checks.json", report(args.root))
