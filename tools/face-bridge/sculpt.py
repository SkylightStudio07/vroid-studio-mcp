"""Sculpt a checked portrait copy, render, and optionally request bounded Neon revisions."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from check_style import failures, visibility
from fit_reference import Glb, find_face, region, smooth
from ink import RENDER
from PIL import Image
from portrait_fit import bind, check_lids, displace_lids
from search_fit import render, verify_orientation
from style import layout, load, save, skin_data, texture, validate

# Absolute bounds and maximum change in one review.
LIMITS = {
    "innerLift": (-0.6, 2.5, 0.6),
    "reach": (0.0, 2.0, 0.5),
    "wingDrop": (-0.5, 2.0, 0.5),
    "lowerLift": (0.0, 2.5, 0.65),
    "sculptInk": (0.0, 0.55, 0.1),
    "blinkTrim": (0.0, 3.0, 0.4),
    "cornerRed": (0.0, 1.0, 0.25),
    "lowerFlick": (0.0, 1.0, 0.35),
    "socketWash": (0.0, 1.0, 0.25),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def validate_settings(settings):
    if set(settings) != set(LIMITS):
        raise ValueError("Unexpected controls")
    for k, v in settings.items():
        lo, hi, _ = LIMITS[k]
        if type(v) not in (float, int) or not lo <= v <= hi:
            raise ValueError("Invalid " + k)


def sculpt(model, original, frame, settings):
    part, ids, _ = find_face(original)
    xyz = original.view(part["attributes"]["POSITION"])
    origin, scale = frame
    x, y, z = (((xyz - origin) / scale - [0, 1.5, 0]) * 1000).T
    r = np.abs(x)
    mask = np.isin(np.arange(len(x)), np.union1d(ids["Face_"], ids["FaceEyeline_"]))
    mask = mask * smooth((z - 25) / 14) * smooth((r - 10) / 9) * smooth((79 - r) / 10)
    # Separate the upper and lower rims in rest space, with a shared canthus.
    upper = mask * smooth((y + 7) / 7) * smooth((20 - y) / 13)
    lower = mask * smooth((-y - 3) / 7) * smooth((24 + y) / 10)
    delta = np.zeros_like(xyz)
    delta[:, 0] = -np.sign(x) * settings["reach"] * upper * smooth((34 - r) / 12)
    arch = np.interp(
        r, [18, 22, 28, 34, 42, 51, 60, 68], [0, 0.08, 0.81, 1, 0.57, 0.12, 0, 0]
    )
    shelf = np.interp(r, [22, 33, 44, 55, 61, 65], [0, 0.32, 0.78, 1, 0.33, 0])
    delta[:, 1] = upper * (
        arch * settings["innerLift"] - smooth((r - 52) / 14) * settings["wingDrop"]
    )
    delta[:, 1] += lower * shelf * settings["lowerLift"]
    delta *= scale / 1000
    # Pull the top of the painted band toward the seam only in closed poses.
    # The skin, lash root, crease and eyeballs keep their original blink endpoints.
    ii = ids["FaceEyeline_"]
    u, v = original.view(part["attributes"]["TEXCOORD_0"])[ii].T
    t = np.abs(u - 0.5)
    envelope = smooth((t - 0.042) / 0.094) * smooth((0.362 - t) / 0.084)
    band = np.interp(v, [0.093, 0.214, 0.317, 0.385, 0.436], [0, 1, 0.59, 0.18, 0])
    trim = np.zeros_like(xyz)
    trim[ii, 1] = -settings["blinkTrim"] * scale * envelope * band / 1000
    factor, corrections = displace_lids(model, original, delta, trim)
    if not factor or not np.any(delta):
        raise ValueError("No valid lid displacement")
    return (
        corrections,
        trim,
        {
            "factor": factor,
            "vertices": int(np.any(delta, axis=1).sum()),
            "maxMm": float(np.linalg.norm(delta, axis=1).max() * 1000 * factor),
        },
    )


def bake(model, frame, stock, style, prior, settings, fold):
    mats = find_face(model)[2]
    iris = dict(
        style["iris"],
        stockLayout=float(stock),
        lashWidths=prior["weights"],
        traceStrength=1,
        lashTips=prior["config"]["tips"],
        **{k: settings[k] for k in ("sculptInk", "cornerRed", "lowerFlick")},
    )
    # Input already includes the base complexion, blush, nose and fringe occlusion.
    params = dict(
        style["skin"],
        skinMix=0,
        rouge=0,
        nose=0,
        fringeShade=0,
        socketWash=settings["socketWash"],
        foldTone=fold,
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        profile = root / "bake.json"
        write(profile, {"iris": iris, "skin": skin_data(model, frame, params)})
        (root / "albedo.png").write_bytes(texture(model, mats["Face_"]))
        subprocess.run(
            ["node", str(RENDER / "bake.mjs"), tmp, str(profile)],
            check=True,
            timeout=120,
        )
        for name, file in [("Face_", "face.png"), ("FaceEyeline_", "liner.png")]:
            bind(model, mats[name], (root / file).read_bytes())


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=float)


def features(path, profile):
    image = rgb(path)
    if list(image.shape[:2][::-1]) != profile["size"]:
        raise ValueError("Expected aligned reference and review")
    box = profile["lash"]
    eye = region(image, box)
    ink = eye.mean(axis=2) < 110
    # First sustained dark run. Skip stray hairline pixels.
    runs = ink[:-2] & ink[1:-1] & ink[2:]
    if runs.any(axis=0).mean() < 0.88:
        raise ValueError("Insufficient lash coverage")
    top = np.where(runs.any(axis=0), runs.argmax(axis=0) + box[1], np.nan)
    return np.array([np.nanmedian(s) for s in np.array_split(top, 12)])


def metrics(art, line):
    if not np.isfinite(line).all():
        raise ValueError("Review the eye box")
    return {
        "topPx": float(abs(art - line).mean()),
        "innerPx": float(abs(art[:3] - line[:3]).mean()),
        "samples": line.tolist(),
    }


def candidate(source, style, prior, review, settings, folder, fold):
    validate_settings(settings)
    folder.mkdir()
    model, original = Glb(source), Glb(source)
    frame, stock = layout(model)
    corrections, trim, report = sculpt(model, original, frame, settings)
    bake(model, frame, stock, style, prior, settings, fold)
    path = folder / "Sculpt.vrm"
    save(model, path)
    result, part = check_lids(original, path, corrections, trim)
    if not verify_orientation(original, result):
        raise ValueError("Flipped face triangle")
    for tag, material in find_face(original)[2].items():
        if (
            tag not in ("Face_", "FaceEyeline_")
            and material != find_face(result)[2][tag]
        ):
            raise ValueError("Unrelated material changed")
    render(review, folder, "review", [path], review["views"])
    views = visibility(path, folder / "review.json")
    report.update(
        settings=settings,
        closedMorphs=len(corrections),
        morphs=len(part["targets"]),
        expressions=sum(
            len(v)
            for v in result.json["extensions"]["VRMC_vrm"]["expressions"].values()
        ),
        visibility=views,
        failures=failures(views),
        sha256=digest(path),
    )
    write(folder / "checks.json", report)
    return path, report


def run(args):
    style, prior, profile, review = map(
        load, (args.style, args.checks, args.profile, args.review)
    )
    validate(style)
    settings = profile["settings"]
    validate_settings(settings)
    if (
        prior["sha256"] != digest(args.source)
        or prior["referenceSha256"] != digest(args.art)
        or prior["failures"]
    ):
        raise ValueError(
            "Pass the verified portrait, its original reference and matching checks"
        )
    if review["size"] != profile["size"] or len(prior["weights"]) != 17:
        raise ValueError("Incompatible portrait profile")
    views = review["views"]
    for key, exp in [("talk", "aa"), ("smile", "happy"), ("otherwink", "WinkRight")]:
        views[key] = [*views["front"][:2], exp, 1, *views["front"][4:]]
    art = features(args.art, profile)
    fold = np.percentile(
        region(rgb(args.art), profile["fold"]), 30, axis=(0, 1)
    ).tolist()
    root = args.output
    root.mkdir(parents=True, exist_ok=False)
    base = root / "Baseline.vrm"
    shutil.copyfile(args.source, base)
    render(review, root, "review", [base], views)

    def compare(path):
        return metrics(art, features(Path(str(path) + ".angled.png"), profile))

    before = compare(base)
    summary = {
        "baseline": before,
        "sha256": prior["sha256"],
        "foldTone": fold,
        "reference": art.tolist(),
        "rounds": [],
    }
    best = before
    seen = []
    for i in range(args.neon + 1):
        if settings in seen:
            break
        seen.append(settings)
        path, checks = candidate(
            base, style, prior, review, settings, root / f"round-{i}", fold
        )
        row = {
            "path": path.relative_to(root).as_posix(),
            "settings": settings,
            "metrics": compare(path),
            "failures": checks["failures"],
            "sha256": checks["sha256"],
        }
        summary["rounds"].append(row)
        score = row["metrics"]
        if (
            not row["failures"]
            and score["topPx"] < best["topPx"]
            and score["innerPx"] <= best["innerPx"]
        ):
            summary["candidate"] = row["path"]
            best = score
        write(root / "summary.json", summary)
        print(row, flush=True)
        if row["failures"] or i == args.neon:
            break
        from sculpt_review import consult

        row["neon"], settings = consult(args.art, base, path, settings, LIMITS)
        write(root / "summary.json", summary)
        print(row["neon"], flush=True)
    if "candidate" not in summary:
        raise ValueError("No valid upper-line improvement, keep the baseline")
    print("For visual review:", summary["candidate"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "art", "style", "checks", "review", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--profile", type=Path, default=RENDER / "headset-sculpt.json")
    parser.add_argument(
        "--neon",
        type=int,
        choices=[0, 1, 2, 3],
        default=0,
        help="Send reference and face PNGs to Gemini Neon through agy for up to N corrective steps",
    )
    run(parser.parse_args())
