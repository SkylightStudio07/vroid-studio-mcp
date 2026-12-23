"""Bake Headset 23 expression-specific cheek motion and compatible closed smiles."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from headset_fit import arrays, orientation, verify
from headset_surface import bell, ease
from lines import raw
from transfer import digest, write

PARENTS = {
    "9ab2086872bcf2678c04ef5e6fb6ca2261a4da75d13092e411446e142386333c",
    "40a26960122c8b8737e3cea8f2018d7f67b9355bb77b6614b28041d090adc736",
}
PAIRS = ("Signature", "Smirk", "TalkWarm")
# Peak cheek rise and lower lid rise in mm, before side-specific weighting.
GAINS = {
    "Signature": (1.85, 0.94),
    "Smirk": (2.45, 1.12),
    "TalkWarm": (0.76, 0),
    "Fcl_ALL_Fun": (1.75, 0.92),
    "Fcl_ALL_Joy": (2.2, 1.05),
    "Laugh": (2.85, 0),
}


def response(corners, name):
    rise = np.maximum(corners[:, 1] + 0.35 * np.abs(corners[:, 0]), 0)
    w = (rise + 1.8) / (rise.max() + 1.8)
    if name == "Smirk":
        w[0] = 0
    if name in ("Laugh", "Fcl_ALL_Joy"):
        w = 0.65 + 0.35 * w
    return w


def field(pos, sides, cheek, lid):
    x, y, z = pos.T
    r = np.abs(x)
    side = np.where(x < 0, sides[0], sides[1])
    area = (
        ease((r - 20) / 14)
        * ease((70 - r) / 15)
        * ease((z - 30) / 16)
        * ease((y - 1455) / 12)
    )
    mound = bell((r - 46) / 18) * bell((y - 1475) / 11) * ease((1485 - y) / 8)
    arch = bell((r - 46) / 14) * ease((y - 1470) / 16) * ease((1497 - y) / 7)
    peak = cheek * mound
    return (
        np.column_stack([0.21 * np.sign(x) * peak, peak + lid * arch, 0.38 * peak])
        * (side * area)[:, None]
    )


def deform(pos, norm, sides, cheek, lid):
    step = np.eye(3) * 0.02
    grad = np.stack(
        [
            (field(pos + d, sides, cheek, lid) - field(pos - d, sides, cheek, lid))
            / 0.04
            for d in step
        ],
        axis=1,
    )
    jac = np.eye(3) + grad
    if np.min(np.linalg.det(jac)) < 0.35:
        raise ValueError("Folded lid field")
    transported = np.linalg.solve(jac, norm[..., None])[..., 0]
    transported *= np.linalg.norm(norm, axis=1, keepdims=True) / np.maximum(
        1e-12, np.linalg.norm(transported, axis=1, keepdims=True)
    )
    return field(pos, sides, cheek, lid), transported - norm


def sculpt(old, names, triangles):
    if len(names) != 76 or names[13] != "Fcl_EYE_Close":
        raise ValueError("Expected stage 22 shapes")
    out = {k: v.copy() for k, v in old.items()}
    p = old["xyz"].astype(float) * 1000
    normal = old["normal"].astype(float)
    movable = np.zeros(len(p), bool)
    movable[np.concatenate([triangles[i].ravel() for i in (2, 3, 5)])] = True
    for name, (cheek, lid) in GAINS.items():
        i = names.index(name)
        dp = old["dp"][i].astype(float) * 1000
        sides = response(dp[[614, 566]], name)
        offset, dn = deform(p + dp, normal + old["dn"][i], sides, cheek, lid)
        offset[~movable] = 0
        dn[~movable] = 0
        out["dp"][i] += offset * 0.001
        out["dn"][i] += dn
    # Reuse the authored closure on every eye layer. Crossfade into the posed
    # cheek below the socket so the lips never relax during a blink.
    blend = ease((p[:, 1] - 1468) / 13)[:, None]
    for k in ("dp", "dn"):
        closed = []
        for name in PAIRS:
            start = out[k][names.index(name)]
            closed.append(start * (1 - blend) + old[k][13] * blend)
        out[k] = np.concatenate([out[k], np.asarray(closed, dtype="f")])
    return out


def validate(old, new, names, triangles):
    if not all(np.isfinite(v).all() for v in new.values()) or any(
        not np.array_equal(new[k], old[k]) for k in ("xyz", "normal")
    ):
        raise ValueError("Neutral face changed")
    tri = np.concatenate(triangles)
    p = old["xyz"].astype(float) * 1000
    metrics = {}
    for i, name in enumerate(names):
        if name not in GAINS:
            if any(not np.array_equal(old[k][i], new[k][i]) for k in ("dp", "dn")):
                raise ValueError("Unrelated shape changed")
            continue
        delta = (new["dp"][i] - old["dp"][i]) * 1000
        if np.any(delta[np.concatenate([triangles[j].ravel() for j in (0, 1, 4)])]):
            raise ValueError("Mouth, iris or brow moved")
        poses = []
        for weight in (0.25, 0.5, 0.75, 1):
            a = p + old["dp"][i].astype(float) * 1000 * weight
            b = p + new["dp"][i].astype(float) * 1000 * weight
            poses.append(orientation(a, b, tri))
        metrics[name] = {
            "peakYmm": float(delta[:, 1].max()),
            "minAreaRatio": min(poses),
        }
    for j, name in enumerate(PAIRS, 76):
        i = names.index(name)
        ratios = []
        # Compare against the original smile below the socket and the
        # original eyelid interpolation above it. The lips stay posed.
        rest = old["dp"][i].astype(float)
        end = np.where((p[:, 1] >= 1475)[:, None], old["dp"][13], rest)
        for w in (0.25, 0.5, 0.75, 1):
            ref = p + 1000 * ((1 - w) * rest + w * end)
            pose = p + 1000 * ((1 - w) * new["dp"][i].astype(float) + w * new["dp"][j])
            ratios.append(orientation(ref, pose, tri))
        metrics[name]["blinkMinRatio"] = min(ratios)
        for k in ("dp", "dn"):
            for mask, src in [(p[:, 1] <= 1468, i), (p[:, 1] >= 1481, 13)]:
                if not np.array_equal(new[k][j, mask], new[k][src, mask]):
                    raise ValueError("Bad closed smile")
    return metrics


def register(m):
    names = m.json["meshes"][0]["extras"]["targetNames"]
    custom = m.json["extensions"]["VRMC_vrm"]["expressions"]["custom"]
    for name in PAIRS:
        item = copy.deepcopy(custom[name])
        item["morphTargetBinds"][0]["index"] = len(names)
        custom[name + "Closed"] = item
        names.append(name + "Closed")


def build(source, out, blender):
    if out.exists():
        raise FileExistsError(out)
    if digest(source) not in PARENTS:
        raise ValueError("Expected Headset 22")
    model = Glb(source)
    mesh = model.json["meshes"][0]
    names = mesh["extras"]["targetNames"].copy()
    old = arrays(model)
    parts = []
    triangles = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i, q in enumerate(mesh["primitives"]):
            mat = model.json["materials"][q["material"]]
            t = model.view(q["indices"]).reshape(-1, 3)
            triangles.append(t)
            parts.append([mat["name"], len(t)])
            (root / f"{i}.png").write_bytes(
                raw(model, mat["pbrMetallicRoughness"]["baseColorTexture"]["index"])
            )
        data = sculpt(old, names, triangles)
        checks = validate(old, data, names, triangles)
        register(model)
        uv = model.view(mesh["primitives"][0]["attributes"]["TEXCOORD_0"])
        np.savez(root / "source.npz", **data, tri=np.concatenate(triangles), uv=uv)
        write(
            root / "input.json",
            {
                "names": mesh["extras"]["targetNames"],
                "parts": parts,
                "controls": {"preposed": True},
            },
        )
        script = Path(__file__).with_name("headset_blender.py").resolve()
        subprocess.run(
            [
                blender,
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(script),
                "--",
                str(root),
            ],
            timeout=240,
            check=True,
        )
        with np.load(root / "fitted.npz") as saved:
            if any(not np.array_equal(v, saved[k]) for k, v in data.items()):
                raise ValueError("Blender round trip mismatch")
        result = Glb(source)
        register(result)
        # Keep the inherited streams. Re-emitting every shape exceeds Chrome's
        # 100 MiB transport limit after the renderer encodes the model.
        face = result.json["meshes"][0]
        targets = list(face["primitives"][0]["targets"]) + [None] * len(PAIRS)
        for i, name in enumerate(face["extras"]["targetNames"]):
            if i >= len(names) or name in GAINS:
                targets[i] = {
                    "POSITION": result.accessor(
                        data["dp"][i], "VEC3", 5126, True, 34962
                    ),
                    "NORMAL": result.accessor(
                        data["dn"][i], "VEC3", 5126, False, 34962
                    ),
                }
        for part in face["primitives"]:
            part["targets"] = targets
        vrm = root / "Portrait.vrm"
        result.save(vrm)
        verify(model, Glb(vrm), data)
        out.mkdir(parents=True)
        for file in [vrm, root / "Portrait.blend"]:
            shutil.copyfile(file, out / file.name)
        write(
            out / "lift.json",
            {
                "source": digest(source),
                "result": digest(vrm),
                "blender": digest(script),
                "sculpt": digest(Path(__file__)),
                "checks": checks,
            },
        )
        print(checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    build(args.source, args.out, args.blender)
