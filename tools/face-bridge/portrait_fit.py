"""Fit a calibrated upper lid and recolor selected hair on an existing face-style VRM."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from check_style import failures, visibility
from fit_reference import Glb, find_face, smooth
from ink import RENDER
from scipy.ndimage import gaussian_filter1d
from search_fit import render, verify_orientation
from style import layout, save, texture, validate


def pixels(trace, key):
    _, top, _, bottom = trace["box"]
    return np.array(trace[key]) * (bottom - top)


def residuals(study):
    return {
        key: float(
            np.abs(pixels(study["art"], key) - pixels(study["base"], key)).mean()
        )
        for key in ["top", "width"]
    }


def fit(model, baseline, study, config):
    art, base = study["art"], study["base"]
    weights = np.convolve(
        np.pad(
            pixels(art, "width") / np.maximum(1, pixels(base, "width")), 1, mode="edge"
        ),
        [0.25, 0.5, 0.25],
        mode="valid",
    )
    # Pupil shadow and visible creases can otherwise create a serrated double lid.
    weights = gaussian_filter1d(np.clip(weights, 0.91, 1.10), 1.65)
    diff = pixels(base, "top") - pixels(art, "top")
    diff = np.convolve(np.pad(diff, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
    # Aligned eye boxes are required. Keep the inner corner and outer wing attached.
    diff = gaussian_filter1d(np.clip(diff, -2.8, 2.8), 1.4) * config["fit"]
    part, ids, _ = find_face(baseline)
    attr = part["attributes"]
    original = baseline.view(attr["POSITION"]).copy()
    origin, scale = layout(baseline)[0]
    x, y, z = ((original - origin) / scale).T
    u = (np.abs(x) - 0.022) / 0.046
    effect = smooth(u / 0.24) * smooth((1 - u) / 0.16) * smooth((z - 0.023) / 0.016)
    effect *= np.exp(-(((y - 1.504) / 0.008) ** 2))
    affected = np.union1d(ids["Face_"], ids["FaceEyeline_"])
    effect *= np.isin(np.arange(len(x)), affected)
    shift = effect * np.interp(u, np.linspace(0, 1, len(diff)), diff) / config["scale"]
    displacement = np.zeros_like(original)
    displacement[:, 1] = shift
    factor, corrections = displace_lids(model, baseline, displacement)
    return weights.tolist(), float(np.abs(shift * factor).max() * 1000), corrections


def displace_lids(model, baseline, displacement, closed_liner=None):
    part = find_face(baseline)[0]
    attr = part["attributes"]
    original = baseline.view(attr["POSITION"]).copy()
    x = original[:, 0]
    (mesh,) = [m for m in baseline.json["meshes"] if part in m["primitives"]]
    closed = {
        "Fcl_EYE_Close": 0,
        "Fcl_EYE_Close_R": -1,
        "Fcl_EYE_Close_L": 1,
        "WinkLeft": 1,
        "WinkRight": -1,
    }
    corrections = {
        target["POSITION"]: closed[name]
        for target, name in zip(
            part["targets"], mesh["extras"]["targetNames"], strict=True
        )
        if name in closed
    }
    for factor in (1, 0.75, 0.5, 0.25, 0):
        candidate = original.copy()
        candidate += displacement * factor
        model.write(attr["POSITION"], candidate)
        # Return to the exact previous closed-lid surface as the blink weight reaches one.
        for key, side in corrections.items():
            rows = x * side >= 0
            delta = baseline.view(key).copy()
            delta[rows] += original[rows] - candidate[rows]
            if closed_liner is not None:
                delta[rows] += closed_liner[rows]
            model.write(key, delta)
        if verify_orientation(baseline, model):
            break
    else:
        raise ValueError("Cannot preserve triangle orientations")
    return factor, corrections


def bind(model, material, raw):
    index = model.texture(raw)
    material["pbrMetallicRoughness"]["baseColorTexture"]["index"] = index
    material["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"]["index"] = (
        index
    )
    return index


def check_lids(original, output, corrections, closed_liner=None):
    result = Glb(output)
    for key in ["nodes", "skins", "meshes", "extensions"]:
        if original.json[key] != result.json[key]:
            raise ValueError("Changed " + key)
    part, ids, _ = find_face(original)
    for i in range(len(original.json["accessors"])):
        x, y = original.view(i), result.view(i)
        if i in corrections:
            key = part["attributes"]["POSITION"]
            rest = original.view(key)
            rows = rest[:, 0] * corrections[i] >= 0
            expected = rest + x
            if closed_liner is not None:
                expected += closed_liner
            if not np.allclose(
                expected[rows], (result.view(key) + y)[rows], rtol=0, atol=2e-7
            ):
                raise ValueError("Closed-lid endpoint moved")
            if not np.array_equal(x[~rows], y[~rows]):
                raise ValueError("Unrelated wink side changed")
        if i == part["attributes"]["POSITION"] or i in corrections:
            x, y = x[ids["EyeIris_"]], y[ids["EyeIris_"]]
        if not np.array_equal(x, y):
            raise ValueError("Unexpected accessor change")
    return result, part


def build(source, ref, style, cfg, destination, review):
    validate(style)
    if not (
        0 <= cfg["fit"] <= 1
        and 0 <= cfg["strength"] <= 1
        and 0 <= cfg["tips"] <= 1
        and -80 <= cfg["shine"] <= 80
        and -35 <= cfg.get("warmth", 0) <= 35
        and -40 <= cfg.get("exposure", 0) <= 40
    ):
        raise ValueError("Invalid profile")
    model, original = Glb(source), Glb(source)
    _, stock = layout(model)
    _, _, mats = find_face(model)
    cfg = dict(cfg, scale=review["views"]["angled"][4])
    if not 200 <= cfg["scale"] <= 6000 or not all(
        name.isascii() and name.isidentifier() for name in review["views"]
    ):
        raise ValueError("Unexpected camera scale")
    by_name = {m["name"]: m for m in model.json["materials"]}
    hair = [by_name[name] for name in cfg["materials"]]
    overrides = cfg.get("overrides", {})
    if (
        not hair
        or any(not m["name"].startswith("FaceBridge_") for m in hair)
        or len(set(cfg["materials"])) != len(hair)
        or not all(k in cfg["materials"] and 0 <= v <= 1 for k, v in overrides.items())
    ):
        raise ValueError("List the specific Face Bridge hair materials")
    destination.mkdir(parents=True, exist_ok=False)
    output = destination / "Portrait.vrm"
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        before = tmp / "original.vrm"
        original.save(before)
        render(review, tmp, "angle", [before], {"angled": review["views"]["angled"]})
        textures = {}
        for material in hair:
            data = texture(model, material)
            key = (
                hashlib.sha256(data).hexdigest(),
                overrides.get(material["name"], cfg["strength"]),
            )
            if key not in textures:
                textures[key] = []
                (tmp / f"hair{len(textures) - 1}.png").write_bytes(data)
            textures[key].append(material)
        strengths = [strength for _, strength in textures]
        (tmp / "analysis.json").write_text(
            json.dumps(dict(cfg, strengths=strengths)), encoding="utf8"
        )
        subprocess.run(
            [
                "node",
                str(RENDER / "portrait.mjs"),
                str(tmp),
                str(ref),
                str(before) + ".angled.png",
            ],
            check=True,
            timeout=120,
        )
        study = json.loads((tmp / "trace.json").read_text(encoding="utf8"))
        weights, displacement, corrections = fit(model, original, study, cfg)
        params = dict(
            style["iris"],
            stockLayout=float(stock),
            lashWidths=weights,
            traceStrength=1,
            lashTips=cfg["tips"],
        )
        settings = tmp / "bake.json"
        settings.write_text(
            json.dumps({"iris": params}, allow_nan=False), encoding="utf8"
        )
        subprocess.run(
            ["node", str(RENDER / "bake.mjs"), str(tmp), str(settings)],
            check=True,
            timeout=120,
        )
        bind(model, mats["FaceEyeline_"], (tmp / "liner.png").read_bytes())
        bind(model, mats["EyeIris_"], (tmp / "iris.png").read_bytes())
        for i, group in enumerate(textures.values()):
            index = bind(model, group[0], (tmp / f"paint{i}.png").read_bytes())
            for mat in group[1:]:
                mat["pbrMetallicRoughness"]["baseColorTexture"]["index"] = index
                mat["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"][
                    "index"
                ] = index
        save(model, output)
    result, part = check_lids(original, output, corrections)
    render(review, destination, "review", [output], review["views"])
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        (tmp / "analysis.json").write_text(
            json.dumps(dict(cfg, strengths=[])), encoding="utf8"
        )
        subprocess.run(
            [
                "node",
                str(RENDER / "portrait.mjs"),
                temp,
                str(ref),
                str(output) + ".angled.png",
            ],
            check=True,
            timeout=120,
        )
        after = json.loads((tmp / "trace.json").read_text(encoding="utf8"))
    views = visibility(output, destination / "review.json")
    report = {
        "trace": study,
        "lashErrorPx": {"before": residuals(study), "after": residuals(after)},
        "closedMorphs": len(corrections),
        "weights": weights,
        "displacementMm": displacement,
        "config": cfg,
        "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "referenceSha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
        "expressions": sum(
            len(v)
            for v in result.json["extensions"]["VRMC_vrm"]["expressions"].values()
        ),
        "visibility": views,
        "failures": failures(views),
        "morphs": len(part["targets"]),
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    (destination / "checks.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )
    if report["failures"]:
        raise ValueError(report["failures"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["source", "ref", "style", "config", "destination", "review"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()

    def read(file):
        return json.loads(file.read_text(encoding="utf8"))

    build(
        args.source,
        args.ref,
        read(args.style),
        read(args.config),
        args.destination,
        read(args.review),
    )
