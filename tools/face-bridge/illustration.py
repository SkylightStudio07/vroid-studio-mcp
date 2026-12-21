"""Add broken hair glints, local occlusion and tinted contours to an exported VRM 1.0 copy."""

import argparse
import copy
import shutil
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np
from fit_reference import Glb
from PIL import Image
from search_fit import render
from style import RENDER, load, save, texture
from surface_style import plain_uv0, words
from transfer import digest, write


def subdivide(points, steps):
    """Barycentric samples for a transient bake mesh, without changing avatar topology."""
    grid = {
        (x, y): i
        for i, (x, y) in enumerate(
            (x, y) for x in range(steps + 1) for y in range(steps + 1 - x)
        )
    }
    triangles = []
    for (x, y), a in grid.items():
        if x + y < steps:
            b, c = grid[x + 1, y], grid[x, y + 1]
            triangles.append([a, b, c])
            if x + y + 1 < steps:
                triangles.append([b, grid[x + 1, y + 1], c])
    weights = np.array([[steps - x - y, x, y] for x, y in grid], np.float32) / steps
    packed = weights @ points
    ids = np.arange(len(points))[:, None, None] * len(grid) + np.array(triangles)
    return packed.reshape(-1, points.shape[-1]), ids.ravel()


def checked_palette(uv, tri, rgb):
    height, width = rgb.shape[:2]
    if (
        width != 256
        or height % 16
        or np.any(np.ptp(rgb.reshape(-1, 16, width, 4), axis=1))
        or np.any(rgb[:, :, 3] != 255)
    ):
        raise ValueError("Expected opaque 16-pixel palette rows")
    v = uv[:, 1] * height
    if (
        not np.allclose(v % 16, 8)
        or np.any(np.ptp(v[tri], axis=1))
        or np.any((uv < 0) | (uv > 1))
    ):
        raise ValueError("A triangle crosses palette rows")


def scene(model, cfg):
    mats = model.json["materials"]
    groups = {}
    for group in ("hair", "ponytail", "palette", "cloth", "casters"):
        for name in cfg[group]:
            if name in groups:
                raise ValueError("Repeated surface " + name)
            groups[name] = group
    inks = {}
    for ink in cfg["outlines"]:
        for name in ink["names"]:
            if name in inks:
                raise ValueError("Repeated outline " + name)
            inks[name] = color(ink["rgb"])
    wanted = groups.keys() | inks.keys()
    byname = {}
    for i, m in enumerate(mats):
        name = m.get("name", "")
        if name not in wanted:
            continue
        tokens = set(words(name).split())
        if (
            name in byname
            or tokens
            & {
                "face",
                "eyeline",
                "eyes",
                "eye",
                "iris",
                "brow",
                "mouth",
                "skin",
                "eyelash",
                "hand",
                "forearm",
            }
            or ("body" in tokens and not tokens & {"windfall", "undercurl", "breeze"})
        ):
            raise ValueError("Ambiguous or protected surface " + name)
        byname[name] = i
    if byname.keys() != wanted:
        raise ValueError("Missing surfaces " + str(wanted - byname.keys()))
    pieces = {}
    parents = {
        c: i for i, n in enumerate(model.json["nodes"]) for c in n.get("children", [])
    }
    for mi, mesh in enumerate(model.json["meshes"]):
        for p in mesh["primitives"]:
            if p.get("material") not in byname.values():
                continue
            i = p["material"]
            name = mats[i]["name"]
            if name not in groups:
                continue
            if i in pieces:
                raise ValueError("Expected one primitive per affected material")
            nodes = [
                j for j, n in enumerate(model.json["nodes"]) if n.get("mesh") == mi
            ]
            if len(nodes) != 1 or not np.allclose(
                model.node_world(nodes[0], parents), np.eye(4), atol=1e-6
            ):
                raise ValueError("Use an identity rest-space mesh")
            if p.get("mode", 4) != 4 or p.get("targets") or "indices" not in p:
                raise ValueError("Requires indexed, unmorphed surfaces")
            pieces[i] = p
    if len(pieces) != len(groups):
        raise ValueError("Missing geometry")
    return groups, {byname[k]: v for k, v in inks.items()}, pieces


def color(rgb):
    values = np.asarray(rgb, dtype=float)
    if values.shape != (3,) or not np.all((values >= 0) & (values <= 255)):
        raise ValueError("Invalid RGB")
    return (values / 255).tolist()


def prepare(model, cfg, root):
    groups, inks, pieces = scene(model, cfg)
    mats = model.json["materials"]
    vertices, faces, receivers = [], [], []
    size = 0
    work = {}
    for i, p in pieces.items():
        m = mats[i]
        group = groups[m["name"]]
        a = p["attributes"]
        used, inv = np.unique(model.view(p["indices"]).ravel(), return_inverse=True)
        tri = inv.reshape(-1, 3)
        pos = model.view(a["POSITION"])[used]
        if not np.isfinite(pos).all():
            raise ValueError("Invalid geometry")
        if group == "casters" or group == "palette":
            if m.get("alphaMode", "OPAQUE") != "OPAQUE":
                raise ValueError("Expected opaque caster")
            vertices.append(pos)
            faces.append(tri + size)
            size += len(pos)
        if group == "casters":
            continue
        toon = m["extensions"]["VRMC_materials_mtoon"]
        base = m["pbrMetallicRoughness"]["baseColorTexture"]
        shade = toon["shadeMultiplyTexture"]
        if (
            not plain_uv0(base)
            or not plain_uv0(shade)
            or base["index"] != shade["index"]
        ):
            raise ValueError("Requires matching base and shade on UV0")
        if group == "palette" and (
            "normalTexture" in m
            or "emissiveTexture" in m
            or "occlusionTexture" in m
            or "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
            or any(
                k.endswith("Texture")
                and k not in ("shadeMultiplyTexture", "matcapTexture")
                for k in toon
            )
        ):
            raise ValueError("Unsupported additional UV bindings")
        raw = texture(model, m)
        uv = model.view(a["TEXCOORD_0"])[used]
        task = {"group": group, "texture": base["index"], "used": used, "prim": p}
        work[i] = task
        (root / f"{i}.png").write_bytes(raw)
        if group in ("hair", "ponytail"):
            with Image.open(BytesIO(raw)) as im:
                if group == "ponytail":
                    if im.size != tuple(cfg["tailAtlas"]):
                        raise ValueError("Unexpected ponytail atlas")
                else:
                    if im.size != tuple(cfg["atlas"]):
                        raise ValueError("Unexpected hair atlas")
                    task["center"] = peak_band(
                        np.asarray(im.convert("RGB")), cfg["band"]
                    )
            continue
        normal = model.view(a["NORMAL"])[used]
        if not np.isfinite(normal).all() or not np.isfinite(uv).all():
            raise ValueError("Non-finite input")
        if group == "palette":
            with Image.open(BytesIO(raw)) as im:
                pixels = np.array(im.convert("RGBA"))
            checked_palette(uv, tri, pixels)
            task["height"] = len(pixels)
            samples = np.c_[pos, normal]
        else:
            if np.any((uv < 0) | (uv > 1)):
                raise ValueError("Wrapped UV not supported")
            mesh, keys = subdivide(np.c_[pos, normal, uv][tri], 4)
            task.update(keys=keys, uv=mesh[:, 6:])
            samples = mesh[:, :6]
        receivers.append(samples)
        task["count"] = len(samples)
    coords = np.concatenate(receivers)
    np.savez(
        root / "scene.npz",
        vertices=np.concatenate(vertices),
        triangles=np.concatenate(faces),
        positions=coords[:, :3],
        normals=coords[:, 3:],
        radius=cfg["radiusMm"] * 0.001,
        samples=cfg["rays"],
    )
    return inks, work


def peak_band(rgb, hint):
    # Search the outer two strips for the brightest local ridge around the style guide.
    height, width = rgb.shape[:2]
    profile = rgb[:, 3 * width // 5 :].mean(axis=(1, 2))
    lo, hi = int((hint - 0.025) * height), int((hint + 0.025) * height)
    center = lo + np.argmax(profile[lo:hi])
    if profile[center] - np.median(profile[lo:hi]) < 3:
        return hint
    return float((center + 0.5) / height)


def compose(model, cfg, root, inks, work):
    values = np.load(root / "visibility.npy", allow_pickle=False)
    if values.shape != (sum(t.get("count", 0) for t in work.values()),) or not np.all(
        (values >= 0) & (values <= 1)
    ):
        raise ValueError("Invalid occlusion data")
    mats = model.json["materials"]
    jobs = {}
    streams = {}
    start = 0
    log = []
    for i, t in work.items():
        kind = t["group"]
        m = mats[i]
        count = t.get("count", 0)
        ao = values[start : start + count]
        start += count
        if not cfg["highlight" if kind in ("hair", "ponytail") else "contact"]:
            continue
        key = (kind, t["texture"] if kind != "cloth" else i)
        job = jobs.setdefault(
            key,
            {
                "group": "glints" if kind == "hair" else kind,
                "indices": [],
                "uniforms": {},
            },
        )
        job["indices"].append(i)
        row = {"material": m["name"], "method": kind}
        if "center" in t:
            job["uniforms"]["band"] = row["band"] = t["center"]
        if count:
            row.update(
                samples=count, meanOcclusion=float(ao.mean()), peak=float(ao.max())
            )
        if kind == "palette":
            attr = t["prim"]["attributes"]["TEXCOORD_0"]
            if attr not in streams:
                streams[attr] = (model.view(attr).copy(), set(), [])
            uv, seen, prims = streams[attr]
            indices = t["used"]
            if seen.intersection(indices):
                raise ValueError("Overlapping palette vertices")
            seen.update(indices)
            uv[indices, 1] += (ao * 10 - 5) / t["height"]
            prims.append(t["prim"])
        if kind == "cloth":
            j = t["keys"]
            job.update(
                uv=t["uv"][j].ravel().tolist(),
                points=np.column_stack((ao[j], np.zeros((len(j), 2)))).ravel().tolist(),
            )
        log.append(row)
    for uv, _, prims in streams.values():
        idx = model.accessor(uv, "VEC2", 5126, target=34962)
        for p in prims:
            p["attributes"]["TEXCOORD_0"] = idx
    controls = {
        k: cfg[k] for k in ("contact", "highlight", "band", "width", "sweep", "breaks")
    }
    controls["glint"] = color(cfg["glint"])
    if jobs:
        write(root / "jobs.json", {"jobs": list(jobs.values()), "controls": controls})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(root)], check=True, timeout=240
        )
    for job in jobs.values():
        i = job["indices"][0]
        idx = model.texture((root / f"out{i}.png").read_bytes())
        original = model.json["textures"][work[i]["texture"]]
        if "sampler" in original:
            model.json["textures"][idx]["sampler"] = original["sampler"]
        for k in job["indices"]:
            mat = mats[k]
            mat["pbrMetallicRoughness"]["baseColorTexture"]["index"] = idx
            mat["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"][
                "index"
            ] = idx
    for i, rgb in inks.items():
        toon = mats[i]["extensions"]["VRMC_materials_mtoon"]
        if not toon.get("outlineWidthFactor"):
            raise ValueError("Missing outline on " + mats[i]["name"])
        if cfg["ink"]:
            orig = np.asarray(toon["outlineColorFactor"])
            c = np.array(rgb)
            target = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
            toon["outlineColorFactor"] = (orig + cfg["ink"] * (target - orig)).tolist()
    return log, len(jobs)


def verify(before, after, cfg):
    groups, inks, pieces = scene(before, cfg)
    restored = copy.deepcopy(after.json)
    if not after.bin.startswith(before.bin):
        raise ValueError("Original buffer changed")
    for key in ("accessors", "bufferViews", "images", "textures"):
        restored[key] = restored[key][: len(before.json[key])]
    restored["buffers"] = before.json["buffers"]
    checked = set()
    moved = 0
    for oldmesh, newmesh in zip(before.json["meshes"], restored["meshes"], strict=True):
        for old, new in zip(oldmesh["primitives"], newmesh["primitives"], strict=True):
            if old == new:
                continue
            i = old["material"]
            if (
                i not in pieces
                or groups[before.json["materials"][i]["name"]] != "palette"
                or not cfg["contact"]
            ):
                raise ValueError("Unexpected mesh change")
            indices = before.view(old["indices"]).ravel()
            a = old["attributes"]["TEXCOORD_0"]
            b = new["attributes"]["TEXCOORD_0"]
            uv = before.view(a)[indices]
            out = after.view(b)[indices]
            mat = before.json["materials"][i]
            with Image.open(BytesIO(texture(before, mat))) as im:
                h = im.height
            if not np.array_equal(uv[:, 0], out[:, 0]) or not np.all(
                abs(uv[:, 1] - out[:, 1]) * h <= 5.001
            ):
                raise ValueError("Palette coordinates escaped the source band")
            moved += len(np.unique(indices))
            new["attributes"]["TEXCOORD_0"] = a
    for i, (a, b) in enumerate(
        zip(before.json["materials"], restored["materials"], strict=True)
    ):
        if i in inks and cfg["ink"]:
            key = "outlineColorFactor"
            b["extensions"]["VRMC_materials_mtoon"][key] = a["extensions"][
                "VRMC_materials_mtoon"
            ][key]
        name = a.get("name", "")
        if groups.get(name) not in ("hair", "ponytail", "cloth", "palette"):
            continue
        if not cfg["highlight" if groups[name] in ("hair", "ponytail") else "contact"]:
            continue
        base = b["pbrMetallicRoughness"]["baseColorTexture"]
        shade = b["extensions"]["VRMC_materials_mtoon"]["shadeMultiplyTexture"]
        idx = base["index"]
        if idx < len(before.json["textures"]) or idx != shade["index"]:
            raise ValueError("Unbound texture")
        if idx not in checked:
            with (
                Image.open(BytesIO(texture(before, a))) as x,
                Image.open(BytesIO(texture(after, b))) as y,
            ):
                src = np.asarray(x.convert("RGBA"))
                dst = np.asarray(y.convert("RGBA"))
                if not np.array_equal(src[:, :, 3], dst[:, :, 3]):
                    raise ValueError("Alpha changed on " + name)
                if np.array_equal(src, dst):
                    raise ValueError("Empty bake on " + name)
            checked.add(idx)
        base["index"] = shade["index"] = a["pbrMetallicRoughness"]["baseColorTexture"][
            "index"
        ]
    if restored != before.json:
        raise ValueError("Unexpected change outside the illustration pass")
    return {
        "textures": len(checked),
        "paletteVertices": moved,
        "outlines": len(inks) if cfg["ink"] else 0,
    }


def validate(cfg):
    for k, lo, hi in [
        ("radiusMm", 5, 90),
        ("rays", 8, 128),
        ("contact", 0, 1),
        ("ink", 0, 1),
        ("highlight", 0, 1),
        ("band", 0.1, 0.8),
        ("sweep", -0.04, 0.04),
        ("width", 0.002, 0.04),
        ("breaks", 0, 1),
    ]:
        if type(cfg[k]) not in (float, int) or not lo <= cfg[k] <= hi:
            raise ValueError("Invalid " + k)
    if type(cfg["rays"]) is not int:
        raise ValueError("Expected integer ray count")
    color(cfg["glint"])


def run(args):
    cfg = load(args.profile)
    validate(cfg)
    model = Glb(args.model)
    if "VRMC_vrm" not in model.json["extensions"]:
        raise ValueError("VRM 1.0 required")
    folder = args.output
    folder.mkdir(parents=True, exist_ok=False)
    out = folder / "Illustrated.vrm"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        inks, work = prepare(model, cfg, root)
        if cfg["contact"]:
            subprocess.run(
                [
                    args.blender,
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(Path(__file__).with_name("contact_blender.py").resolve()),
                    "--",
                    str(root),
                ],
                check=True,
                timeout=360,
            )
        else:
            np.save(
                root / "visibility.npy",
                np.zeros(sum(w.get("count", 0) for w in work.values())),
            )
        log, jobs = compose(model, cfg, root, inks, work)
    save(model, out)
    report = verify(Glb(args.model), Glb(out), cfg)
    if report["textures"] != jobs:
        raise ValueError("Unexpected map count")
    if args.camera:
        camera = load(args.camera)
        baseline = folder / "Before.vrm"
        shutil.copyfile(args.model, baseline)
        render(camera, folder, "review", [baseline, out], camera["views"])
        for view in camera["views"]:
            with Image.open(str(out) + "." + view + ".png") as image:
                if np.asarray(image)[:, :, :3].std() < 1:
                    raise ValueError("Empty render")
    print(report)
    report.update(
        source=digest(args.model), output=digest(out), profile=cfg, surfaces=log
    )
    write(folder / "checks.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("model", "profile", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--camera", type=Path)
    parser.add_argument("--blender", default="blender")
    run(parser.parse_args())
