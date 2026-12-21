"""Build static and Unity-ready cel-shaded copies from the Vertex illustration pass."""

import argparse
import copy
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from fit_reference import Glb
from illustration import subdivide
from PIL import Image
from reference_camera import skeleton
from search_fit import render
from style import RENDER, load, save, texture
from surface_style import classify, plain_uv0
from transfer import digest, write

FACE = "N00_000_00_Face_00_SKIN (Instance)"
BODY = "N00_000_00_Body_00_SKIN (Instance)"
GROUPS = {
    "Rose": ("02_Rose_Fringe", "03_Left_Curtain", "04_Right_Tuck", "06_Veil_Tips"),
    "Headset": (
        "01_Fringe_Silk",
        "02_Hairline_Details",
        "03_Temple_Curls",
        "04_Locks_Over_Cups",
    ),
}


def indexed(model, primitive):
    if primitive.get("mode", 4) != 4:
        raise ValueError("Expected triangles")
    a = primitive["attributes"]
    i = model.view(primitive["indices"]).ravel()
    xyz = model.view(a["POSITION"])[i]
    uv = model.view(a["TEXCOORD_0"])[i]
    if not np.isfinite(xyz).all() or not np.isfinite(uv).all():
        raise ValueError("Non-finite surface")
    return xyz, uv


def inspect(model):
    groups = {}
    for mesh in model.json["meshes"]:
        for p in mesh["primitives"]:
            i = p.get("material")
            if i is None:
                continue
            name = model.json["materials"][i].get("name", "")
            if name in groups:
                raise ValueError("Non-unique surface " + name)
            groups[name] = (i, p)
    matches = [
        k for k, g in GROUPS.items() if all("FaceBridge_" + x in groups for x in g)
    ]
    if len(matches) != 1 or not {FACE, BODY} <= groups.keys():
        raise ValueError("Expected a Rose or Headset rig")
    key = matches[0]
    rest, _ = skeleton(model)
    eye = rest["leftEye"][1]
    if abs(eye - (1.513 if key == "Rose" else 1.502)) > 0.003:
        raise ValueError("Unexpected eye height")
    return groups, key, rest


def prepare(model, root, cfg, blender):
    groups, key, rest = inspect(model)
    eye = rest["leftEye"][1]
    hair = np.concatenate(
        [indexed(model, groups["FaceBridge_" + n][1])[0] for n in GROUPS[key]]
    )
    jobs = []
    for name, kind in [(FACE, "face"), (BODY, "body")]:
        index, p = groups[name]
        mat = model.json["materials"][index]
        base = mat["pbrMetallicRoughness"]["baseColorTexture"]
        shade = mat["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"]
        if (
            base["index"] != shade["index"]
            or not plain_uv0(base)
            or not plain_uv0(shade)
        ):
            raise ValueError("Expected shared UV0 base and shade")
        raw = texture(model, mat)
        with Image.open(BytesIO(raw)) as im:
            side = 1024 if name == FACE else 2048
            if im.size != (side, side):
                raise ValueError("Unexpected skin atlas")
        (root / f"{index}.png").write_bytes(raw)
        xyz, uv = indexed(model, p)
        if np.any((uv < 0) | (uv > 1)):
            raise ValueError("Unsupported UVs")
        job = {"group": kind, "indices": [index], "uniforms": {"shadow": 0}}
        if name == FACE:
            if len(uv) != 12696:
                raise ValueError("Unexpected face layout")
            samples, tri = subdivide(np.c_[xyz, uv].reshape(-1, 3, 5), 3)
            unique, inv = np.unique(
                samples[:, :3].round(6), axis=0, return_inverse=True
            )
            np.savez(
                root / "fringe.npz",
                positions=unique,
                eye=eye,
                light=cfg["light"],
                hair=hair,
                faces=np.arange(len(hair)).reshape(-1, 3),
            )
            subprocess.run(
                [
                    blender,
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(Path(__file__).with_name("fringe_blender.py").resolve()),
                    "--",
                    str(root),
                ],
                check=True,
                timeout=180,
            )
            weight = np.load(root / "shadow.npy", allow_pickle=False)
            if (
                weight.shape != (len(unique),)
                or not np.all((weight >= 0) & (weight <= 1))
                or weight.max() < 0.5
            ):
                raise ValueError("Missing or invalid fringe projection")
            xyz, uv = samples[tri, :3], samples[tri, 3:]
            job["light"] = (
                np.column_stack((weight[inv.ravel()[tri]], np.zeros(len(tri))))
                .ravel()
                .tolist()
            )
            alt = {
                **job,
                "indices": [index + 1000],
                "uniforms": {"shadow": cfg["shadow"]},
            }
            (root / f"{index + 1000}.png").write_bytes(raw)
        job.update(uv=uv.ravel().tolist(), points=xyz.ravel().tolist())
        jobs.append(job)
        if name == FACE:
            alt.update(uv=job["uv"], points=job["points"])
            jobs.append(alt)
    arm = rest["leftLowerArm"]
    controls = {
        "eyeY": 1000 * eye,
        "blush": cfg["blush"],
        "shoulder": arm[1] * 1000,
        "elbow": abs(arm[0]) * 1000,
        "wrist": abs(rest["leftHand"][0]) * 1000,
        "knee": rest["leftLowerLeg"][1] * 1000,
    }
    write(root / "jobs.json", {"jobs": jobs, "controls": controls})
    subprocess.run(
        ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=240
    )
    return key, {name: groups[name][0] for name in (FACE, BODY)}


def tune(mat, kind, cfg):
    toon = mat["extensions"]["VRMC_materials_mtoon"]
    hair = kind == "hair"
    skin = kind == "skin"
    gain = cfg["cel"]
    target = 0.87 if hair else (0.91 if skin else 0.94)
    original = toon["shadingToonyFactor"]
    toon["shadingToonyFactor"] = original + gain * max(0, target - original)
    shade = np.array(toon["shadeColorFactor"])
    tint = (
        cfg["skinShade"] if skin else (cfg["hairShade"] if hair else cfg["clothShade"])
    )
    toon["shadeColorFactor"] = (shade * (1 - gain) + np.array(tint) * gain).tolist()
    if not skin:
        shift = toon["shadingShiftFactor"]
        toon["shadingShiftFactor"] = shift + gain * (
            (0.005 if hair else -0.062) - shift
        )


def apply(model, root, indices, cfg, static):
    changes = {}
    for i, mat in enumerate(model.json["materials"]):
        name = mat.get("name", "")
        kind, _ = classify(name, {})
        if name in indices:
            material = indices[name]
            job = material + 1000 if name == FACE and static else material
            base = mat["pbrMetallicRoughness"]["baseColorTexture"]
            old = model.json["textures"][base["index"]]
            idx = model.texture((root / f"out{job}.png").read_bytes())
            if "sampler" in old:
                model.json["textures"][idx]["sampler"] = old["sampler"]
            base["index"] = mat["extensions"]["VRMC_materials_mtoon"][
                "shadeMultiplyTexture"
            ]["index"] = idx
            kind = "face" if name == FACE else "skin"
        elif name.startswith(
            (
                "FaceBridge_15_Windfall_",
                "FaceBridge_16_Undercurl_",
                "FaceBridge_17_Breeze_",
                "FaceBridge_02_Hairline_Details",
            )
        ):
            kind = "hair"
        elif kind not in ("hair", "fabric", "denim", "leather", "armor"):
            continue
        if kind != "face":
            tune(mat, kind, cfg)
        changes[i] = kind
    return changes


def pixels(model, index):
    with Image.open(BytesIO(texture(model, model.json["materials"][index]))) as im:
        return np.array(im.convert("RGBA"))


def eye_guard(src, dst):
    # Conservative fixed exclusion for the reviewed VRoid face atlas.
    for x0, x1 in [(142, 455), (569, 882)]:
        if not np.array_equal(src[470:600, x0:x1], dst[470:600, x0:x1]):
            raise ValueError("Changed eye band")


def verify(before, after, changes):
    doc = copy.deepcopy(after.json)
    for key in ("textures", "bufferViews", "images"):
        doc[key] = doc[key][: len(before.json[key])]
    doc["buffers"] = before.json["buffers"]
    counts = {}
    for i, kind in changes.items():
        mat = doc["materials"][i]
        t = mat["extensions"]["VRMC_materials_mtoon"]
        old = before.json["materials"][i]
        if mat["name"] in (FACE, BODY):
            idx = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            if (
                idx < len(before.json["textures"])
                or idx != t["shadeMultiplyTexture"]["index"]
            ):
                raise ValueError("Bad skin texture")
            a, b = pixels(before, i), pixels(after, i)
            if not np.array_equal(a[:, :, 3], b[:, :, 3]):
                raise ValueError("Alpha changed")
            if kind == "face":
                eye_guard(a, b)
            else:
                locked = (a[:, :, 0] < 160) | (a[:, :, 0] <= a[:, :, 2])
                if not np.array_equal(a[locked], b[locked]):
                    raise ValueError("Changed dark or cool body texels")
            counts[kind] = int(np.any(a != b, axis=2).sum())
            mat["pbrMetallicRoughness"]["baseColorTexture"]["index"] = t[
                "shadeMultiplyTexture"
            ]["index"] = old["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        if kind != "face":
            for field in (
                "shadingShiftFactor",
                "shadingToonyFactor",
                "shadeColorFactor",
            ):
                t[field] = old["extensions"]["VRMC_materials_mtoon"][field]
    if doc != before.json or not after.bin.startswith(before.bin):
        raise ValueError("Unexpected change outside cel pass")
    return counts


def validate(cfg):
    for key in ("cel", "shadow", "blush"):
        if type(cfg[key]) not in (float, int) or not 0 <= cfg[key] <= 1:
            raise ValueError("Invalid " + key)
    for key in ("hairShade", "clothShade", "skinShade"):
        a = np.asarray(cfg[key], float)
        if a.shape != (3,) or not np.all((a >= 0) & (a <= 1)):
            raise ValueError("Invalid " + key)
    light = np.asarray(cfg["light"], float)
    if light.shape != (3,) or not np.isfinite(light).all() or light[2] <= 0:
        raise ValueError("Expected a finite front light")


def run(args):
    before = Glb(args.model)
    cfg = load(args.profile)
    validate(cfg)
    d = args.output
    d.mkdir(parents=True, exist_ok=False)
    report = {"source": digest(args.model), "profile": cfg}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        key, indices = prepare(before, root, cfg, args.blender)
        report["character"] = key
        for variant in ("Cel", "UnityBase"):
            model = Glb(args.model)
            changes = apply(model, root, indices, cfg, variant == "Cel")
            path = d / (variant + ".vrm")
            save(model, path)
            report[variant] = {
                "sha256": digest(path),
                "pixels": verify(before, Glb(path), changes),
            }
    report["materials"] = {
        before.json["materials"][i]["name"]: v for i, v in changes.items()
    }
    face = indices[FACE]
    a, b = [pixels(Glb(d / (v + ".vrm")), face) for v in ("Cel", "UnityBase")]
    report["castPixels"] = int(np.any(a != b, axis=2).sum())
    if cfg["shadow"] and not report["castPixels"]:
        raise ValueError("Empty fringe shadow")
    if args.camera:
        camera = load(args.camera)
        import shutil

        shutil.copyfile(args.model, d / "Before.vrm")
        render(camera, d, "review", [d / "Before.vrm", d / "Cel.vrm"], camera["views"])
        render(
            camera,
            d,
            "control",
            [d / "UnityBase.vrm"],
            {"hair": camera["views"]["hair"]},
        )
    write(d / "checks.json", report)
    print(key, len(changes), report["castPixels"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("model", "profile", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--camera", type=Path)
    run(parser.parse_args())
