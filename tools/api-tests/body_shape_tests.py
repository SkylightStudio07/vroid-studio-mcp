"""Exercise the production Body controls from model select. Requires NumPy and Pillow.

The outfit labels, projected regions and displacement thresholds target the stock F00
template at the default export settings. Supply a new evidence directory per run.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comfy-bridge"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine-handoff"))
from merge_face import Glb
from vroid_client import VroidClient

THIGH = ("thigh_taper", "thigh_inner", "thigh_outer")
HEM = "bottoms_hem_fit"
TOP = "tops_fit"
CUT = "bottoms_leg_cut"
BIAS = "bottoms_leg_cut_shape"
SIGNED = ("thigh_girth", "calf_girth", "hip_width", "hip_depth", "waist_width", "waist_depth",
          "waist_height", "waist_curve", *THIGH)
CENTER = "tops_center_fit"
UNDER = "tops_underbust_fit"
WIDTH = "bust_width"
PROJECTION = "bust_projection"
NAMES = (*SIGNED, HEM, TOP, CUT, BIAS, CENTER, UNDER, WIDTH, PROJECTION)
STOCK = {"ShoulderNarrow": -.85, "BustScaleShrink": .45, "WaistShort": -.4, "WaistScaleShrink": -.2,
         "LegShort": .85, "HeadScaleShrink": .08, "ArmShort": 0}
MIX = dict(thigh_girth=1, hip_width=1, hip_depth=.7, waist_width=-.6, calf_girth=.3)


def protected_view(client, out, label, region):
    data = client.stable_preview(timeout=40)
    save = label.endswith(("-before", "-mix", "-zero"))
    if save:
        (out / f"{label}-{region}.png").write_bytes(data)
    image = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = image.size
    parts = {}

    def crop(image, name, x0, y0, x1, y1):
        box = (max(0, round(w / 2 + x0 * h)), round(y0 * h), min(w, round(w / 2 + x1 * h)), round(y1 * h))
        part = image.crop(box)
        assert any(lo != hi for lo, hi in part.getextrema()), (label, name, "empty crop")
        if save:
            part.save(out / f"{label}-{name}.png")
        parts[name] = hashlib.sha256(part.tobytes()).hexdigest()

    if region == "upper":
        crop(image, "left-arm-hand", -.60, .32, -.177, .84)
        crop(image, "right-arm-hand", .177, .32, .60, .84)
        crop(image, "head-neck", -.16, 0, .16, .43)
    else:
        crop(image, "both-feet", -.46, .58, .46, .91)
    parts[region] = hashlib.sha256(image.tobytes()).hexdigest()
    return parts


def save_geometry(out, label, data):
    surfaces = {}
    for r in data["renderers"]:
        v = np.asarray(r["world_vertices"])
        if r["name"] == "Body":
            name = "body"
        elif any("_Bottoms_" in (part["material"] or "") for part in r["submeshes"]):
            name = "bottom"
        else:
            continue
        assert name not in surfaces
        surfaces[name] = v
        surfaces[name + "_faces"] = np.concatenate([part["triangles"] for part in r["submeshes"]]).reshape(-1, 3)
    assert len(surfaces) == 4, surfaces.keys()
    np.savez_compressed(out / (label + ".npz"), **surfaces)


def check_arms(client, out, body, require):
    call = client.call
    report = {}

    def stock_params():
        items = call("enter", **body, view="keep")["parameters"]
        return {p["key"].split("|")[0].split("_")[-1]: p for p in items
                if p.get("key") and p["key"] not in NAMES}

    sets = [STOCK, dict(ArmShort=.45, NeckShort=-.45, HandScaleShrink=.6)]
    for n, sliders in enumerate(sets, 1):
        expected = dict.fromkeys(STOCK, 0) | sliders
        stock = stock_params()
        for key, value in expected.items():
            param = stock[key]
            if param["value"] != value:
                change(call, body, param["path"], value)
        current = stock_params()
        for key, value in expected.items():
            assert current[key]["value"] == value, current[key]
        start = f"set{n}-before"
        data, base = snapshot(call)
        rig = {b["name"]: b["local_to_world"] for b in data["rig_bones"]}
        ribs = rig["J_Bip_C_UpperChest"][1][3]
        ankle = rig["J_Bip_L_Foot"][1][3]
        x, y, _ = base["Body"].T
        protected = (abs(x) > .21) | (y >= ribs) | (y <= ankle)
        initial = {}
        save_geometry(out, start, data)
        report[start] = dict(sliders=sliders, hashes=initial, protected_body=int(protected.sum()),
                             vertices={k: len(v) for k, v in base.items()})
        write_report(out, "regression", report)

        def check(label, restored=False):
            data, current = snapshot(call)
            assert {b["name"]: b["local_to_world"] for b in data["rig_bones"]} == rig, label
            assert current.keys() == base.keys(), label
            for part in ("Hand", "Foot", "Head", "Face", "Ear", "BaseHair", "EyeExtra"):
                assert np.array_equal(current[part], base[part]), (label, part)
            assert np.array_equal(current["Body"][protected], base["Body"][protected]), label
            moved = {k: int(np.any(current[k] != v, axis=1).sum()) for k, v in base.items()}
            assert (moved["Body"] == 0) == restored and (not restored or not any(moved.values())), label
            if region == "upper" and label.endswith(("-2", "+2", "-zero", "-mix")):
                save_geometry(out, label, data)
            hashes = protected_view(client, out, label, region)
            different = [k for k in hashes if hashes[k] != initial[k]]
            entry = report.setdefault(label, dict(moved=moved, hashes={}, different=[]))
            assert entry["moved"] == moved
            entry["hashes"].update(hashes)
            entry["different"].extend(different)
            write_report(out, "regression", report)
            require(not set(different) - (set() if restored else {region}), f"{label} protected geometry and {region} pixels")

        # Framing derives the camera centre from current renderer bounds. Lock it
        # for the sweep to avoid subpixel movement when mesh bounds change.
        for region in ("upper", "feet"):
            call("camera", action="frame", region=region)
            initial.update(protected_view(client, out, start, region))
            for name in SIGNED:
                for value in (-1, 1, -2, 2):
                    change(call, body, name, value)
                    check(f"set{n}-{name}{value:+d}")
                change(call, body, name, 0)
            for name, value in MIX.items():
                change(call, body, name, value)
            check(f"set{n}-mix")
            for name in MIX:
                change(call, body, name, 0)
            check(f"set{n}-zero", restored=True)
        check_intersections(out, f"set{n}", require)


def snapshot(call):
    path = Path(call("hair_body_probe")["probe_path"])
    data = json.loads(path.read_text(encoding="utf8"))
    meshes = {r["name"]: np.asarray(r["world_vertices"]) for r in data["renderers"]}
    return data, meshes


def select(call, slot, name):
    tabs = call("categories", section="Outfit")["categories"]
    tab = dict(section="Outfit", category=tabs[slot]["name"])
    item, = [item for item in call("presets", **tab) if item["name"] == name]
    result = call("select_preset", **tab, index=item["index"])
    assert result == ("cleared" if name == "(clear)" else name), result


def write_report(out, name, data):
    (out / (name + ".json")).write_text(json.dumps(data, indent=2), encoding="utf8")


def change(call, body, name, value):
    extended = abs(value) > 1
    result = call("set_param", **body, index=name, value=str(value), extend=extended)
    assert float(result["value"]) == value and bool(result.get("extended")) == extended, result
    assert not result.get("clamped"), result


def check_waist(client, out, body, require):
    call = client.call
    report = {}
    select(call, 2, "(clear)")
    for outfit, slot, preset in (("bare", 1, "(clear)"), ("fitted", 1, "Black Fitted Top"),
                                  ("loose", 1, "Red Loose T-Shirt"), ("dress", 3, "White Flared Dress Pink Trim")):
        select(call, slot, preset)
        call("enter", **body, view="keep")
        call("camera", action="view", x=.65, y=.25)
        _, base = snapshot(call)
        neutral = client.stable_preview(timeout=40)
        (out / f"{outfit}-0.png").write_bytes(neutral)
        # Shoes stay on. No other outfit slot reaches the waist on these fixtures.
        garment = [n for n, v in base.items() if len(n) == 32 and v[:, 1].max() > 1.05]
        assert bool(garment) == (outfit != "bare"), garment
        for key in ("waist_height", "waist_curve"):
            frames = {0: neutral}
            for value in (-1, 1):
                change(call, body, key, value)
                label = f"{outfit}-{key}{value:+d}"
                _, current = snapshot(call)
                peaks = {}
                for name in ["Body"] + garment:
                    initial = base[name]
                    delta = current[name] - initial
                    offset = (delta[:, 1] if key == "waist_height" else
                              abs(initial[:, 0]) - abs(current[name][:, 0]))
                    peak = value * (value * offset).max() * 1000
                    peaks[name] = round(float(peak), 3)
                    require(value * peak > (15 if key == "waist_height" else 8), f"{label} {name} {peak:.2f} mm")
                frames[value] = client.stable_preview(timeout=40)
                (out / f"{label}.png").write_bytes(frames[value])
                report[label] = dict(preset=preset, peak_mm=peaks, sha256=hashlib.sha256(frames[value]).hexdigest())
                write_report(out, "waist", report)
            assert len(set(frames.values())) == 3
            change(call, body, key, 0)
            require(client.stable_preview(timeout=40) == neutral, key + " exact restore on " + outfit)
            sheet = Image.new("RGB", (960, 414), "white")
            for col, value in enumerate((-1, 0, 1)):
                im = Image.open(io.BytesIO(frames[value]))
                w, h = im.size
                crop = im.crop((w // 2 - h // 3, h // 10, w // 2 + h // 3, h * 9 // 10))
                sheet.paste(crop.resize((320, 384), Image.Resampling.LANCZOS), (320 * col, 30))
                ImageDraw.Draw(sheet).text((320 * col + 12, 8), f"{outfit}   {key}   {value:+d}", fill="black")
            sheet.save(out / f"{outfit}-{key}.png")


def candidate_pairs(triangles):
    # Place each triangle in all cells touched by its bounds. Only compare overlapping bounds.
    lo, hi = triangles.min(1), triangles.max(1)
    first, last = np.floor(lo / .035).astype(int), np.floor(hi / .035).astype(int)
    size = last - first + 1
    counts = size.prod(1)
    ids = np.repeat(np.arange(len(triangles)), counts)
    t = np.arange(len(ids)) - np.repeat(counts.cumsum() - counts, counts)
    dx, dy, _ = size[ids].T
    cells = first[ids] + np.column_stack((t % dx, t // dx % dy, t // (dx * dy)))
    cell = np.ravel_multi_index((cells - cells.min(0)).T, (cells.max(0) - cells.min(0) + 1))
    order = np.argsort(cell)
    index = ids[order]
    offsets = np.arange(len(ids)) - np.maximum.accumulate(np.where(
        np.r_[True, np.diff(cell[order]) != 0], np.arange(len(ids)), 0))
    b = np.repeat(np.arange(len(ids)), offsets)
    a = np.arange(len(b)) - np.repeat(offsets.cumsum() - offsets, offsets) + b - offsets[b]
    i, j = index[a], index[b]
    keep = ((lo[i] <= hi[j]) & (hi[i] >= lo[j])).all(1)
    pairs = np.unique((np.minimum(i, j) * len(triangles) + np.maximum(i, j))[keep])
    return np.divmod(pairs, len(triangles))


def pierces(a, b):
    # Strict transverse segment/triangle intersections. Shared edges, coplanar
    # faces and contacts within a micron of an endpoint are excluded.
    def dot(u, v):
        return np.einsum("ij,ij->i", u, v)

    u, v = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
    n = np.cross(u, v)
    distances = np.einsum("ijk,ik->ij", a - b[:, :1], n)
    tolerance = 1e-6 * np.linalg.norm(n, axis=1)
    hit = np.zeros(len(a), dtype=bool)
    for k in range(3):
        s, t = distances[:, k], distances[:, k - 1]
        idx = np.flatnonzero((np.minimum(s, t) < -tolerance) & (np.maximum(s, t) > tolerance))
        ratio = s[idx] / (s[idx] - t[idx])
        p = a[idx, k] + ratio[:, None] * (a[idx, k - 1] - a[idx, k]) - b[idx, 0]
        d = dot(n[idx], n[idx])
        x = dot(np.cross(p, v[idx]), n[idx]) / d
        y = dot(np.cross(u[idx], p), n[idx]) / d
        hit[idx] |= (x > 1e-5) & (y > 1e-5) & (x + y < 1 - 1e-5)
    return hit


def crossings(mesh):
    skin = mesh["body"][mesh["body_faces"]]
    cloth = mesh["bottom"][mesh["bottom_faces"]]
    tri = np.concatenate((skin, cloth))
    i, j = candidate_pairs(tri)
    hit = pierces(tri[i], tri[j]) | pierces(tri[j], tri[i])
    pairs = {"body": set(), "bottom": set(), "between": set()}
    for left, right in zip(i[hit].tolist(), j[hit].tolist()):
        key = "body" if right < len(skin) else "bottom" if left >= len(skin) else "between"
        pairs[key].add((left, right))
    return pairs


def inspect_fit(out, prefix):
    baseline = np.load(out / f"{prefix}-before.npz")
    neutral = crossings(baseline)
    # Classify in neutral coordinates so a moving waistband stays a waistband.
    # The stock bottoms overlap skin at the top. Flag any contact farther down.
    centers = baseline["bottom"][baseline["bottom_faces"]][:, :, 1].mean(1)
    boundary = centers.max() - .06
    count = len(baseline["body_faces"])
    results = {}
    for file in sorted(out.glob(f"{prefix}-*.npz")):
        with np.load(file) as mesh:
            for part in ("body_faces", "bottom_faces"):
                assert np.array_equal(mesh[part], baseline[part]), (file, part)
            current = crossings(mesh)
            results[file.stem] = {k: dict(total=len(p), added=sorted(p - neutral[k]),
                                          removed=len(neutral[k] - p)) for k, p in current.items()}
            results[file.stem]["between"]["below_waistband"] = sum(
                int(centers[j - count] < boundary) for _, j in current["between"])
    baseline.close()
    write_report(out, prefix + "-intersections", results)
    return results


def check_intersections(out, prefix, require):
    problems = []
    for case, result in inspect_fit(out, prefix).items():
        if result["between"]["below_waistband"]:
            problems.append((case, "below waistband", result["between"]["below_waistband"]))
        for kind in ("body", "bottom"):
            if result[kind]["added"]:
                problems.append((case, kind, len(result[kind]["added"])))
    require(not problems, f"{prefix} self-intersections and hem checks {problems}")


def check_fit(client, out, body, require):
    call = client.call
    for label, item in (("shorts", "Black Cuffed Shorts"), ("skirt", "Gray Plaid Pleated Skirt")):
        if label == "skirt":
            select(call, 2, item)
        else:
            tab = call("categories", section="Outfit")["categories"][2]
            assert call("enter", section="Outfit", category=tab["name"], view="keep")["item"] == item
        call("enter", **body, view="keep")
        call("camera", action="view", x=.48, y=.34)

        def record(case):
            data, _ = snapshot(call)
            save_geometry(out, case, data)
            if "calf" not in case:
                (out / f"{case}.png").write_bytes(client.stable_preview(timeout=40))
            print("Measured", case, flush=True)

        record(label + "-before")
        for name in SIGNED:
            for value in (-2, 2):
                change(call, body, name, value)
                record(f"{label}-{name}{value:+d}")
            change(call, body, name, 0)
        change(call, body, "thigh_girth", 2)
        for value in (-2, 2):
            change(call, body, "hip_width", value)
            record(f"{label}-large-thigh-hip{value:+d}")
        for key in ("thigh_girth", "hip_width"):
            change(call, body, key, 0)
        record(label + "-zero")
        assert (out / f"{label}-before.png").read_bytes() == (out / f"{label}-zero.png").read_bytes()
        check_intersections(out, label, require)


def collider_data(doc):
    ext = doc["extensions"]
    output = {}
    if "VRM" in ext:
        groups = [(g["node"], g["colliders"]) for g in ext["VRM"]["secondaryAnimation"]["colliderGroups"]]
    else:
        groups = [(c["node"], [c["shape"]]) for c in ext.get("VRMC_springBone", {}).get("colliders", [])]
    for index, colliders in groups:
        name = doc["nodes"][index]["name"]
        if "Hips" in name or "UpperLeg" in name:
            output.setdefault(name, []).extend(colliders)
    return output


def exported(path, fmt):
    glb = Glb(path)
    doc = glb.json
    assert ("VRM" if fmt == "vrm0" else "VRMC_vrm") in doc["extensions"]
    # Several primitives can share a buffer. Check every referenced vertex and
    # retain the primitive order to compare like-for-like materials and skinning.
    positions, skin = [], hashlib.sha256()
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        binding = doc["skins"][node["skin"]]
        joints = binding["joints"]
        assert all(0 <= i < len(doc["nodes"]) for i in joints)
        inverse = glb.view(binding["inverseBindMatrices"]).reshape(-1, 4, 4)
        assert len(inverse) == len(joints) and np.isfinite(inverse).all()
        assert np.all(abs(np.linalg.det(inverse)) > 1e-8)
        skin.update(inverse.tobytes())
        skin.update(json.dumps([doc["nodes"][j]["name"] for j in joints]).encode())
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            attrs = prim["attributes"]
            pos, indices, weights = [glb.view(attrs[k]) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0")]
            assert len(pos) == len(indices) == len(weights)
            assert indices.max() < len(joints) and np.isfinite(pos).all()
            assert np.isfinite(weights).all() and weights.min() >= 0
            assert np.allclose(weights.sum(1), 1, atol=1e-4)
            faces = glb.view(prim["indices"]).ravel()
            assert len(faces) % 3 == 0 and faces.max() < len(pos)
            skin.update(indices.tobytes())
            skin.update(weights.tobytes())
            skin.update(faces.tobytes())
            material = doc["materials"][prim["material"]]["name"]
            positions.append((material, pos[np.unique(faces)]))
    assert positions
    return positions, skin.hexdigest(), collider_data(doc)


def check_exports(out):
    report = {}
    for fmt in ("vrm0", "vrm1"):
        base, before, colliders = exported(out / f"neutral-{fmt}.vrm", fmt)
        edited, after, final = exported(out / f"edited-{fmt}.vrm", fmt)
        assert before == after, (fmt, "skinning or topology changed")
        assert len(base) == len(edited)
        rows = []
        for (name, v), (other, w) in zip(base, edited):
            assert name == other and v.shape == w.shape
            delta = abs(w - v)
            rows.append(dict(material=name, count=len(v), moved=int((delta.max(1) > 1e-5).sum()),
                             peak_mm=np.round(delta.max(0).astype(float) * 1000, 4).tolist()))
        peak = np.max([r["peak_mm"] for r in rows], axis=0)
        assert (peak > [8, 15, 8]).all(), (fmt, peak)
        for part in ("_Body_", "_Tops_", "_Bottoms_"):
            assert any(part in r["material"] and r["moved"] for r in rows), (fmt, part)
        assert all(not r["moved"] for r in rows if "_Shoes_" in r["material"] or "_Face_" in r["material"])
        assert colliders == final, (fmt, "spring colliders changed")
        report[fmt] = dict(primitives=rows, skin_topology_sha256=before, colliders=final,
                           same_colliders=colliders == final)
        write_report(out, "exports", report)
        print("PASS", fmt, "skinning unchanged, peak mm", peak, "colliders", list(final), flush=True)


def parameters(call, body):
    result = call("enter", **body, view="keep")
    return {p["key"]: p for p in result["parameters"] if p.get("key") in NAMES}


def leg_views(client, out, label):
    frames = []
    # Reset orbital distance before each triplet. Repeated angles alone accumulate drift.
    client.call("camera", action="view", x=.46, y=.30)
    for angle, yaw in (("front", 180), ("three-quarter", 135), ("side", 90)):
        client.call("camera", action="angles", x=yaw, y=0)
        frame = client.stable_preview(timeout=40)
        (out / f"{label}-{angle}.png").write_bytes(frame)
        frames.append(hashlib.sha256(frame).hexdigest())
    assert len(set(frames)) == 3, (label, "camera did not turn")
    return frames


def leg_matrix(out, name, columns):
    sheet = Image.new("RGB", (100 + 368 * len(columns), 40 + 3 * 480), "white")
    draw = ImageDraw.Draw(sheet)
    for j, (caption, label) in enumerate(columns):
        x = 100 + j * 368
        draw.text((x + 8, 12), f"{name}   {caption}", fill="black", font_size=17)
        for i, angle in enumerate(("front", "three-quarter", "side")):
            y = 40 + i * 480
            if j == 0:
                draw.text((4, y + 210), angle, fill="black", font_size=14)
            with Image.open(out / f"{label}-{angle}.png") as im:
                w, h = im.size
                half = round(h * .38)
                crop = im.crop((w // 2 - half, 0, w // 2 + half, h))
                sheet.paste(crop.resize((364, 478), Image.Resampling.LANCZOS), (x, y))
    sheet.save(out / (name + ".png"))


def thigh_section(mesh, height):
    tri = mesh["body"][mesh["body_faces"]]
    a = tri.reshape(-1, 3)
    b = np.roll(tri, 1, axis=1).reshape(-1, 3)
    mask = (a[:, 1] > height) & (b[:, 1] <= height)
    a, b = a[mask], b[mask]
    x = a[:, 0] + (height - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return dict(gap_mm=round(float(x[x > 0].min() - x[x < 0].max()) * 1000, 3),
                width_mm=round(float(np.ptp(x)) * 1000, 3))


def check_distribution(client, out, body, require):
    call = client.call
    select(call, 2, "Black Cuffed Shorts")
    select(call, 1, "Black Fitted Top")
    params = parameters(call, body)
    data, base = snapshot(call)
    rig = {b["name"]: b["local_to_world"] for b in data["rig_bones"]}
    hip = rig["J_Bip_L_UpperLeg"][1][3]
    knee = rig["J_Bip_L_LowerLeg"][1][3]
    x, y, _ = base["Body"].T
    protected = (abs(x) > .22) | (y < knee + .10 * (hip - knee)) | (y > hip + .32 * (hip - knee))
    report = {}

    def record(label, key=None, value=0, views=True):
        data, meshes = snapshot(call)
        assert rig == {b["name"]: b["local_to_world"] for b in data["rig_bones"]}
        for part in ("Hand", "Foot", "Head", "Face", "Ear", "BaseHair", "EyeExtra"):
            assert np.array_equal(meshes[part], base[part]), (label, part)
        current = meshes["Body"]
        assert np.array_equal(current[protected], base["Body"][protected]), label
        delta = current - base["Body"]
        assert np.isfinite(delta).all()
        if key == HEM:
            assert not delta.any()
        if key in THIGH:
            for side in (-1, 1):
                shift = delta[:, 0] * side * np.sign(value)
                near = (x * side > 0) & (x * side < .07)
                far = x * side > .12
                if key == "thigh_inner":
                    assert shift[near].min() < -.004 and not shift[far].any(), label
                else:
                    assert shift[far].max() > .008, label
                    if key == "thigh_outer":
                        assert not shift[near].any(), label
        save_geometry(out, label, data)
        with np.load(out / (label + ".npz")) as mesh, np.load(out / "legs-before.npz") as neutral:
            section = thigh_section(mesh, hip - .25 * (hip - knee))
            cloth = mesh["bottom"] - neutral["bottom"]
            assert np.isfinite(cloth).all() and bool(cloth.any()) == (key is not None), label
            if key == "thigh_inner":
                assert not cloth[neutral["bottom"][:, 1] > hip + .025].any(), (label, "waistband moved")
            if key == HEM:
                assert abs(cloth[:, 0]).max() > .01 and abs(cloth[:, 1]).max() < .004
        row = dict(section=section, body_mm=np.round(abs(delta).max(0) * 1000, 3).tolist(),
                   bottom_mm=np.round(abs(cloth).max(0) * 1000, 3).tolist())
        if views:
            row["frames"] = leg_views(client, out, label)
        report[label] = row
        write_report(out, "distribution", report)
        print(label, row["body_mm"], row["bottom_mm"], flush=True)

    record("legs-before")
    for key in (*THIGH, HEM):
        if key == HEM:
            for val, expected in ((-1, 0), (2, 1)):
                r = call("set_param", **body, index=key, value=str(val), extend=True)
                assert float(r["value"]) == expected and r["clamped"] and not r.get("extended")
        columns = [("0", "legs-before")]
        for value in ((1,) if key == HEM else (-2, -1, 1, 2)):
            change(call, body, params[key]["path"], value)
            label = f"legs-{key}{value:+d}"
            record(label, key, value, views=value != -2)
            if value != -2:
                columns.insert(0 if value < 0 else len(columns), (f"{value:+d}", label))
        change(call, body, key, 0)
        leg_matrix(out, key, columns)
        distinct = {report[label]["frames"][0] for _, label in columns}
        require(len(distinct) == len(columns), key + " distinct front views")
    for key in ("thigh_taper", "thigh_inner", HEM):
        change(call, body, key, 1)
    record("legs-combined", "mix")
    leg_matrix(out, "combined", [("stock", "legs-before"), ("taper, inner, hem at 1", "legs-combined")])
    for key in ("thigh_taper", "thigh_inner", HEM):
        change(call, body, key, 0)
    record("legs-zero")
    require(report["legs-zero"] == report["legs-before"], "exact stable three-view reset")
    initial = report["legs-before"]["section"]
    inner = report["legs-thigh_inner+1"]["section"]
    outer = report["legs-thigh_outer+1"]["section"]
    require(0 < inner["gap_mm"] < initial["gap_mm"] and inner["width_mm"] == initial["width_mm"],
            "inner thigh narrows the gap only")
    require(outer["width_mm"] > initial["width_mm"] and outer["gap_mm"] == initial["gap_mm"],
            "outer thigh widens the silhouette only")
    check_intersections(out, "legs", require)


def check_shapes(client, out, body, require):
    call = client.call
    params = parameters(call, body)
    hashes = {}

    def capture(label, angle="front"):
        call("camera", action="frame", region="legs", angle=angle)
        data = client.stable_preview(timeout=40)
        (out / (label + ".png")).write_bytes(data)
        hashes[label] = hashlib.sha256(data).hexdigest()
        write_report(out, "sha256", hashes)
        return hashes[label]

    baselines = {angle: capture("stock-" + angle, angle) for angle in ["front", "left"]}
    for name in (*SIGNED, HEM):
        angle = "left" if name.endswith("_depth") else "front"
        before = baselines[angle]
        changed = {before}
        for value in ((1,) if name == HEM else (-1, 1)):
            result = call("set_param", **body, index=params[name]["path"], value=str(value))
            require(float(result["value"]) == value and result["label"] == name, name + " setter")
            after = capture(f"{name}_{value:+d}", angle)
            require(after not in changed, f"{name} {value:+d} distinct stable preview")
            changed.add(after)
        change(call, body, name, 0)
        require(capture(name + "_0", angle) == before, name + " exact restore")


def check_garments(client, out, body, require):
    call = client.call
    items = {"stripe": "Black Side Stripe Shorts", "cycling": "Blue Striped Cycling Shorts",
             "long": "Grey Plaid Long Skirt", "pleats": "Gray Plaid Pleated Skirt",
             "cuffs": "Black Cuffed Shorts"}
    select(call, 8, "Black Opaque Tights")
    target = {k: 0 for k in NAMES}
    report = {}
    for phase, changes in (("before", {}), ("fit", {HEM: 1}),
                           ("mix", dict(thigh_girth=.25, hip_width=.3, thigh_taper=1,
                                        thigh_inner=1, thigh_outer=.5))):
        for name, value in changes.items():
            change(call, body, name, value)
        target.update(changes)
        for prefix, item in items.items():
            select(call, 2, item)
            label = prefix + "-" + phase
            data, _ = snapshot(call)
            save_geometry(out, label, data)
            with np.load(out / (prefix + "-before.npz")) as base, np.load(out / (label + ".npz")) as mesh:
                moved = {}
                for key in ("body", "bottom"):
                    delta = abs(mesh[key] - base[key])
                    moved[key] = round(float(delta.max()) * 1000, 3)
                    expected = phase == "mix" or (phase == "fit" and key == "bottom"
                                                   and prefix not in ("long", "pleats"))
                    assert (moved[key] > 0) == expected, (label, key, moved)
            call("camera", action="view", x=.43, y=.41)
            frame = client.stable_preview(timeout=40)
            (out / (label + ".png")).write_bytes(frame)
            report[label] = dict(item=item, mm=moved, sha256=hashlib.sha256(frame).hexdigest())
            print(label, moved, flush=True)
            write_report(out, "garments", report)
        assert {k: p["value"] for k, p in parameters(call, body).items()} == target
    for prefix, item in items.items():
        results = inspect_fit(out, prefix)
        if prefix in ("long", "pleats"):
            require(report[prefix + "-before"]["sha256"] == report[prefix + "-fit"]["sha256"],
                    item + " ignores hem fit")
        for label, groups in results.items():
            # Compare to that garment's own initial waistband and pleat contacts.
            require(not any(group["added"] for group in groups.values()), label + " no new crossings with tights")
            if prefix not in ("long", "pleats"):
                assert not groups["between"]["below_waistband"], label


def check_persistence(client, out, body, require):
    call = client.call
    select(call, 2, "Black Cuffed Shorts")
    params = parameters(call, body)
    report = {}

    def capture(label):
        call("camera", action="frame", region="body")
        data = client.stable_preview(timeout=40)
        (out / (label + ".png")).write_bytes(data)
        report[label] = hashlib.sha256(data).hexdigest()
        write_report(out, "persistence", report)
        return report[label]

    def export(label):
        for fmt in ("vrm0", "vrm1"):
            path = out / f"{label}-{fmt}.vrm"
            result = call("vrm_export", output_path=str(path), format=fmt,
                          title="Body shape regression", author="VRoid MCP tests")
            require(path.is_file() and result["format"] == fmt, path.name)

    def values():
        return {k: p["value"] for k, p in parameters(call, body).items()}

    neutral = capture("neutral")
    export("neutral")
    change(call, body, HEM, 1)
    export("hem")
    for fmt in ("vrm0", "vrm1"):
        initial, skin, colliders = exported(out / f"neutral-{fmt}.vrm", fmt)
        hem, fitted_skin, fitted_colliders = exported(out / f"hem-{fmt}.vrm", fmt)
        assert (skin, colliders) == (fitted_skin, fitted_colliders)
        shifts = {}
        for (name, v), (other, w) in zip(initial, hem, strict=True):
            assert name == other
            peak = float(abs(v - w).max())
            if peak > 1e-5:
                shifts[name] = round(peak * 1000, 3)
        require(bool(shifts) and all("_Bottoms_" in name and mm > 10 for name, mm in shifts.items()),
                fmt + " isolated hem displacement " + str(shifts))
        report["hem-" + fmt] = shifts
    target = dict(zip(NAMES, (2, -2, 1.5, -.75, .5, -.25, 1, .75, .75, 1.5, -.5, 1, 0, 0, 0, 0, 0, 0, 0), strict=True))
    index = str(params[NAMES[0]]["index"])
    for value, extend, expected in [(2, False, 1), (-3, True, -2), (-1.5, True, -1.5), (2, True, 2), (2, False, 2)]:
        result = call("set_param", **body, index=index, value=str(value), extend=extend)
        require(float(result["value"]) == expected and bool(result.get("extended")) == (abs(expected) > 1)
                and bool(result.get("clamped")) == (value != expected), f"extend={extend} {value} -> {expected}")
    for name in NAMES[1:]:
        change(call, body, name, target[name])
    report["before"] = values()
    require(report["before"] == target, "mixed values before save")
    select(call, 2, "Grey Plaid Long Skirt")
    require(values() == target, "values survive skirt preset")
    select(call, 2, "Black Cuffed Shorts")
    require(values() == target, "values survive shorts preset")
    saved = capture("before-save")
    require(saved != neutral, "mixed preview changed")
    path = str(out / "stock-edited.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    report["reopened"] = values()
    require(report["reopened"] == target, "mixed values after reopen")
    require(capture("after-open") == saved, "exact preview after reopen")
    export("edited")
    check_exports(out)
    require(capture("after-export") == saved, "editor restored after both exports")


def bodice(data):
    def surface(predicate):
        r, = [r for r in data["renderers"] if predicate(r)]
        return np.array(r["world_vertices"]), np.array(r["submeshes"][0]["triangles"]).reshape(-1, 3)
    top, faces = surface(lambda r: "_Tops_" in (r["submeshes"][0]["material"] or ""))
    skin, body_faces = surface(lambda r: r["name"] == "Body")
    return top, faces, skin, body_faces


def bodice_hits(mesh):
    top, faces, body, body_faces = mesh
    tris = np.concatenate((top[faces], body[body_faces]))
    i, j = candidate_pairs(tris)
    keep = i < len(faces)
    i, j = i[keep], j[keep]
    hits = pierces(tris[i], tris[j]) | pierces(tris[j], tris[i])
    return set(zip(i[hits], j[hits]))


def check_bodice(client, out, body, require):
    call = client.call
    select(call, 3, "Black Maid Dress with Apron")
    bust = next(p for p in call("enter", **body)["parameters"] if "BustScaleMag" in (p.get("key") or ""))
    change(call, body, bust["key"], .91)

    def capture(name):
        call("camera", action="frame", region="upper", angle="threequarter_left")
        frame = client.stable_preview(timeout=40)
        (out / (name + ".png")).write_bytes(frame)
        return bodice(snapshot(call)[0]), frame

    original, initial = capture("bodice-original")
    baseline = bodice_hits(original)
    report = {}
    for key in (CENTER, UNDER, WIDTH, PROJECTION):
        for value, expected in ((-1, 0), (2, 1), (0, 0)):
            r = call("set_param", **body, index=key, value=str(value), extend=True)
            assert float(r["value"]) == expected and bool(r.get("clamped")) == (value != expected)
            assert not r.get("extended")
    for width, projection in ((.8, 0), (0, .66), (.8, .66), (0, 0)):
        change(call, body, WIDTH, width)
        change(call, body, PROJECTION, projection)
        label = f"envelope-{width}-{projection}"
        sample, preview = capture(label)
        for index in (0, 2):
            points = original[index]
            require(np.array_equal(original[index + 1], sample[index + 1]), label + " topology")
            moved = np.linalg.norm(points - sample[index], axis=1) > 1e-6
            require(bool(moved.any()) == bool(width or projection), label + " body and dress response")
            require(np.all(points[moved, 2] > 0) and np.all(abs(points[moved, 0]) < .18), label + " back and arms")
        if width and projection:
            require(not (bodice_hits(sample) - baseline), label + " clearance")
        if not width and not projection:
            require(initial == preview, "zero envelope restores preview")
    for c, u in ((1, 0), (0, 1), (1, 1), (0, 0), (.75, .6)):
        change(call, body, CENTER, c)
        change(call, body, UNDER, u)
        label = f"bodice-{c}-{u}"
        mesh, frame = capture(label)
        require(all(np.array_equal(a, b) for a, b in zip(original[1:], mesh[1:])), label + " body and topology")
        delta = mesh[0] - original[0]
        moved = np.linalg.norm(delta, axis=1) > 1e-6
        if not (c or u):
            require(not delta.any() and initial == frame, "zero restores exact points and preview")
            continue
        require(moved.any() and initial != frame, label + " visible displacement")
        require(np.all(np.abs(original[0][moved, 0]) < .14) and np.all(original[0][moved, 2] > 0),
                label + " back and sleeves untouched")
        added = bodice_hits(mesh) - baseline
        require(not added, label + f" new triangle intersections {len(added)}")
        report[label] = dict(vertices=int(moved.sum()), max_mm=float(np.max(abs(delta)) * 1000))
    path = str(out / "bodice.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    settings = parameters(call, body)
    require((settings[CENTER]["value"], settings[UNDER]["value"]) == (c, u), "saved fit values")
    reopened, image = capture("bodice-reopened")
    require(frame == image and np.array_equal(mesh[0], reopened[0]), "same mesh and frame after reopen")
    write_report(out, "bodice", report)


def shirt_meshes(data):
    mesh = {}
    for renderer in data["renderers"]:
        parts = renderer["submeshes"]
        material = parts[0]["material"] or ""
        if renderer["name"] == "Body":
            name = "body"
        elif "_Tops_" in material:
            name = "top"
        elif "_Bottoms_" in material:
            name = "bottom"
        else:
            continue
        assert name not in mesh
        mesh[name] = np.asarray(renderer["world_vertices"])
        mesh[name + "_faces"] = np.concatenate([s["triangles"] for s in parts]).reshape(-1, 3)
    assert len(mesh) == 6 and all(np.isfinite(v).all() for v in mesh.values())
    return mesh


def shirt_crossings(mesh):
    # Full baked triangles, including transparent panels. Count each pair once,
    # checking edges of either surface against the opposite triangle.
    top = mesh["top"][mesh["top_faces"]]
    counts = {}
    for other in ("bottom", "body"):
        inner = mesh[other][mesh[other + "_faces"]]
        tri = np.concatenate((top, inner[inner[:, :, 1].max(1) >= top[:, :, 1].min()]))
        i, j = candidate_pairs(tri)
        cross = (i < len(top)) & (j >= len(top))
        a, b = tri[i[cross]], tri[j[cross]]
        counts[other] = int((pierces(a, b) | pierces(b, a)).sum())
    i, j = candidate_pairs(top)
    counts["self"] = int((pierces(top[i], top[j]) | pierces(top[j], top[i])).sum())
    return counts


TEE = "White Tee with Blue Cuffs"
TRACK = "Maroon Striped Track Shorts"


def check_tops(client, out, body, require):
    call = client.call
    select(call, 1, TEE)
    select(call, 2, TRACK)
    settings = parameters(call, body)
    for key, v in (("waist_width", -1), ("hip_width", 1)):
        change(call, body, key, v)
    for value, expected in ((2, 1), (-1, 0)):
        r = call("set_param", **body, index=TOP, value=str(value), extend=True)
        assert float(r["value"]) == expected and r["clamped"] and not r.get("extended"), r

    report = {}
    views = (("Front", 180), ("Three-quarter", 135), ("Side", 90), ("Back", 0))
    sheet = Image.new("RGB", (4 * 390 + 12, 3 * 504 + 72), "#eef1f5")
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 10), "Stock tee and track shorts     /     waist_width -1     hip_width +1",
              font_size=21, fill="#162844")
    for row, value in enumerate((0, .5, 1)):
        change(call, body, settings[TOP]["path"], value)
        data, _ = snapshot(call)
        mesh = shirt_meshes(data)
        label = f"tops-{value}"
        np.savez_compressed(out / (label + ".npz"), **mesh)
        counts = shirt_crossings(mesh)
        if not row:
            base = mesh
            rig = {b["name"]: b["local_to_world"] for b in data["rig_bones"]}
            chest = rig["J_Bip_C_UpperChest"][1][3]
            x, y, z = base["top"].T
            fixed = (y >= chest) | ((abs(x) > .19) & (y > rig["J_Bip_C_Chest"][1][3]))
            assert fixed.any()
        assert all(np.array_equal(mesh[k], base[k]) for k in base if k != "top")
        delta = abs(mesh["top"] - base["top"])
        peak = delta.max(0)
        assert not delta[fixed].any() and peak[1] < .005 and peak[0] > .02 * value - 1e-6, peak
        hashes = {}
        report[label] = dict(crossings=counts, peak_mm=(1000 * peak).round(3).tolist(),
                             protected=int(fixed.sum()), sha256=hashes)
        call("camera", action="view", x=.65, y=.395)
        for col, (angle, yaw) in enumerate(views):
            call("camera", action="angles", x=yaw, y=0)
            frame = client.stable_preview(timeout=40)
            (out / f"{label}-{yaw}.png").write_bytes(frame)
            hashes[angle] = hashlib.sha256(frame).hexdigest()
            im = Image.open(io.BytesIO(frame))
            w, h = im.size
            half = round(h * .4)
            crop = im.crop((w // 2 - half, 0, w // 2 + half, h))
            left, upper = 8 + 390 * col, 48 + 504 * row
            draw.text((left + 8, upper), f"{angle}    /    tops_fit {value}",
                      font_size=17, fill="#263e61")
            sheet.paste(crop.resize((384, 480), Image.Resampling.LANCZOS), (left, upper + 24))
        sheet.save(out / "tops-matrix.png")
        write_report(out, "tops", report)
        require(len(set(hashes.values())) == 4 and not any(counts.values()), f"{label} {counts} peak {peak}")
    for angle, _ in views:
        assert len({row["sha256"][angle] for row in report.values()}) == 3
    change(call, body, TOP, 0)
    restored = shirt_meshes(snapshot(call)[0])
    require(all(np.array_equal(restored[k], base[k]) for k in base), "exact reset of baked vertices and faces")
    call("camera", action="view", x=.65, y=.395)
    call("camera", action="angles", x=180, y=0)
    require(client.stable_preview(timeout=40) == (out / "tops-0-180.png").read_bytes(), "exact front reset")


def exported_shirt(path):
    glb = Glb(path)
    doc = glb.json
    mesh = {}
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            material = doc["materials"][prim["material"]]["name"]
            for part in ("Body", "Tops", "Bottoms"):
                if f"_{part}_" not in material:
                    continue
                key = part.lower().removesuffix("s")
                assert key not in mesh
                mesh[key] = glb.view(prim["attributes"]["POSITION"]).astype(float)
                mesh[key + "_faces"] = glb.view(prim["indices"]).reshape(-1, 3)
    return shirt_crossings(mesh)


def check_top_export(client, out, body, require):
    call = client.call
    select(call, 1, TEE)
    select(call, 2, TRACK)
    for name, value in (("waist_width", -1), ("hip_width", 1), (HEM, 1)):
        change(call, body, name, value)

    def capture(label):
        call("camera", action="view", x=.65, y=.395)
        frame = client.stable_preview(timeout=40)
        (out / f"shirt-{label}.png").write_bytes(frame)
        return frame

    def export(label):
        for fmt in ("vrm0", "vrm1"):
            path = out / f"shirt-{label}-{fmt}.vrm"
            result = call("vrm_export", output_path=str(path), format=fmt, title="Shirt fit", author="VRoid MCP tests")
            require(path.is_file() and result["format"] == fmt, path.name)

    export("original")
    change(call, body, TOP, 1)
    target = {k: p["value"] for k, p in parameters(call, body).items()}
    assert target[TOP] == target[HEM] == target["hip_width"] == 1 and target["waist_width"] == -1
    before = capture("before")
    reference = shirt_meshes(snapshot(call)[0])
    path = str(out / "shirt.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    require({k: p["value"] for k, p in parameters(call, body).items()} == target, "shirt values after reopen")
    reopened = shirt_meshes(snapshot(call)[0])
    require(all(np.array_equal(reopened[k], reference[k]) for k in reference), "exact reopened shirt geometry")
    require(capture("reopened") == before, "exact reopened shirt preview")
    report = dict(values=target, sha256=hashlib.sha256(before).hexdigest(), crossings=shirt_crossings(reopened))
    require(not any(report["crossings"].values()), "reopened layers do not cross")
    write_report(out, "shirt-exports", report)
    export("fitted")
    for fmt in ("vrm0", "vrm1"):
        original, skin, colliders = exported(out / f"shirt-original-{fmt}.vrm", fmt)
        fitted, after, final = exported(out / f"shirt-fitted-{fmt}.vrm", fmt)
        assert (skin, colliders) == (after, final)
        changes = []
        for (name, v), (other, w) in zip(original, fitted, strict=True):
            assert name == other and v.shape == w.shape
            shift = abs(w - v)
            if shift.max() > 1e-5:
                assert "_Tops_" in name and shift[:, 0].max() > .02 and shift[:, 1].max() < 1e-5, name
                changes.append(dict(material=name, moved=int((shift.max(1) > 1e-5).sum()),
                                    peak_mm=(1000 * shift.max(0).astype(float)).round(3).tolist()))
        require(bool(changes), f"{fmt} isolated shirt fit {changes}")
        counts = exported_shirt(out / f"shirt-fitted-{fmt}.vrm")
        require(not any(counts.values()), f"{fmt} exported shirt triangles {counts}")
        report[fmt] = dict(changes=changes, skin_topology_sha256=skin, colliders_unchanged=True, crossings=counts)
        write_report(out, "shirt-exports", report)
    require(capture("after-export") == before, "editor restored after both shirt exports")


def check_shirt_deltas(out, report):
    # A lost fit after a swap could also give zero crossings. Match each full
    # fit against the same shape, garment pair and shorts setting at zero fit.
    pairs = {}
    for row in report:
        values = row["values"].copy()
        fit = values.pop(TOP)
        key = (row["top"], row["shorts"], tuple(sorted(values.items())))
        pairs.setdefault(key, {})[fit] = row["case"]
    shifts = {}
    for group in pairs.values():
        if 1 not in group:
            continue
        with np.load(out / (group[0] + ".npz")) as a, np.load(out / (group[1] + ".npz")) as b:
            assert all(np.array_equal(a[k], b[k]) for k in a if k != "top"), group
            peak = abs(a["top"] - b["top"]).max(0)
            assert max(peak[0], peak[2]) > .01, group
            shifts[group[1]] = dict(control=group[0], peak_mm=(peak * 1000).round(3).tolist())
    assert shifts
    write_report(out, "layer-displacements", shifts)


def check_top_layers(client, out, body, require):
    call = client.call
    select(call, 1, TEE)
    select(call, 2, TRACK)
    report = []
    settings = dict.fromkeys(NAMES, 0)

    def set_values(values):
        for key, value in values.items():
            if settings[key] != value:
                change(call, body, key, value)
                settings[key] = value

    def measure(top, shorts, fit, hem):
        set_values({TOP: fit, HEM: hem})
        mesh = shirt_meshes(snapshot(call)[0])
        label = f"layers-{len(report):03d}"
        np.savez_compressed(out / (label + ".npz"), **mesh)
        counts = shirt_crossings(mesh)
        report.append(dict(case=label, top=top, shorts=shorts, values=settings.copy(), crossings=counts))
        write_report(out, "layers", report)
        print(label, top, shorts, fit, hem, counts, flush=True)

    # Shared same-sign endpoints and a steep hip/waist transition.
    wide = dict.fromkeys(SIGNED, 1)
    pinch = wide | dict(waist_width=-1, waist_depth=-1, waist_height=-1)
    for shape in (wide, dict.fromkeys(SIGNED, -1), pinch):
        set_values(shape)
        for fit, hem in ((0, 0), (.01, 0), (1, 0), (1, 1), (.5, .5), (0, 1)):
            measure(TEE, TRACK, fit, hem)

    set_values(dict.fromkeys(SIGNED, 0) | dict(waist_width=-1, hip_width=1, tops_fit=1))
    current = [TEE, TRACK]
    for top, shorts in ((TEE, "Black Cuffed Shorts"), ("Red Loose T-Shirt", "Black Cuffed Shorts"),
                        ("Red Loose T-Shirt", TRACK), ("Yellow Short-Sleeve Shirt", "Blue Striped Cycling Shorts")):
        for slot, item in enumerate((top, shorts), 1):
            if item != current[slot - 1]:
                select(call, slot, item)
                current[slot - 1] = item
        assert {k: p["value"] for k, p in parameters(call, body).items()} == settings
        for fit, hem in ((1, 1), (0, 1), (0, 0), (.5, .5), (1, 0)):
            measure(top, shorts, fit, hem)
    check_shirt_deltas(out, report)
    failed = [row["case"] for row in report if any(row["crossings"].values())]
    require(not failed, f"shirt crossings and self-intersections in {len(report)} cases, failures {failed}")


def check_top_accessories(client, out, body, require):
    import body_accessory_tests as accessories
    call = client.call
    source = accessories.rig(call)
    package = accessories.install(call, out)
    digest = hashlib.sha256((out / "fixture.json").read_bytes()).hexdigest()
    report = {}

    def record(label):
        _, errors = accessories.check_bound(call, package, digest, source)
        call("camera", action="frame", region="body", angle="front")
        raw = client.stable_preview(timeout=40)
        (out / (label + ".png")).write_bytes(raw)
        report[label] = dict(accessories.check_pixels(raw), max_error_m=errors)
        write_report(out, "shirt-markers", report)
        print(label, report[label], flush=True)
        return raw

    initial = record("markers-original")
    change(call, body, TOP, 1)
    fitted = record("markers-fitted")
    require(initial != fitted, "fit visible with all three package markers")
    path = str(out / "shirt-markers.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    assert parameters(call, body)[TOP]["value"] == 1
    require(record("markers-reopened") == fitted, "accessories still visible after reopening fitted shirt")


CUT_VIEWS = (("front", 180), ("three-quarter", 135), ("side", 90), ("back", 0))


def cut_counts(mesh):
    pairs = crossings(mesh)
    cloth = mesh["bottom"][mesh["bottom_faces"]]
    centers = cloth[:, :, 1].mean(1)
    # Stock trouser waist caps pass through the torso. Report them separately.
    waist = centers.max() - .06
    below = sum(int(centers[j - len(mesh["body_faces"])] < waist) for _, j in pairs["between"])
    return dict(below_waistband=below, waistband=len(pairs["between"]) - below,
                fabric_self=len(pairs["bottom"]), lowest_mm=round(float(cloth[:, :, 1].min()) * 1000, 2))


def cut_matrix(client, out, body, require):
    call = client.call
    select(call, 1, "Black Fitted Top")
    select(call, 2, "(clear)")
    change(call, body, HEM, 1)
    report = {}
    reference = {}

    def view(yaw):
        call("camera", action="reset")
        call("camera", action="view", x=.50, y=.36)
        state = call("camera", action="angles", x=yaw, y=0)
        angles = state["angles"]
        assert abs(angles["pitch"]) < .01 and abs((angles["yaw"] - yaw + 180) % 360 - 180) < .01, state
        return client.stable_preview(timeout=40)

    def silhouette(raw):
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        w, h = image.size
        # Restrict to the upper legs and pelvis. Exclude hands and the shirt shoulders.
        rgb = np.asarray(image.crop((w // 2 - int(h * .25), round(.30 * h),
                                     w // 2 + int(h * .25), round(.75 * h))))
        return np.any(rgb != image.getpixel((0, 0)), axis=2)

    cleared = snapshot(call)[1]["Body"]
    for row, value in enumerate((None, 0, .5, 1), -1):
        if row == 0:
            select(call, 2, TRACK)
            params = parameters(call, body)
        if row >= 0:
            change(call, body, params[CUT]["path"], value)
            data, _ = snapshot(call)
            mesh = shirt_meshes(data)
            assert np.array_equal(cleared, mesh["body"])
            if row == 0:
                base = mesh
                gender = "M00" if cleared[:, 1].max() > 1.5 else "F00"
            assert all(np.array_equal(base[k], mesh[k]) for k in base if not k.startswith("bottom"))
            label = f"cut-{value}"
            np.savez_compressed(out / (label + ".npz"), **mesh)
            counts = cut_counts(mesh)
            report[label] = dict(counts, sha256={}, background_holes={})
        for angle, yaw in CUT_VIEWS:
            raw = view(yaw)
            mask = silhouette(raw)
            if row < 0:
                # Ignore the two outer antialiased pixels along the reference silhouette.
                reference[angle] = np.logical_and.reduce([np.roll(mask, (y, x), axis=(0, 1))
                                                         for y in range(-2, 3) for x in range(-2, 3)])
                continue
            (out / f"{label}-{angle}.png").write_bytes(raw)
            report[label]["sha256"][angle] = hashlib.sha256(raw).hexdigest()
            report[label]["background_holes"][angle] = int((reference[angle] & ~mask).sum())
        if row >= 0:
            assert len(set(report[label]["sha256"].values())) == 4
            write_report(out, "matrix", report)
            print(label, counts, report[label]["background_holes"], flush=True)
    draw_cut_matrix(out, gender)
    measure_cut_rims(out)
    for angle, _ in CUT_VIEWS:
        assert len({r["sha256"][angle] for r in report.values()}) == 3
    low, mid, high = [r["lowest_mm"] for r in report.values()]
    require(low < mid < high and high - mid > 40, "successive cuts shorten the legs")
    change(call, body, CUT, 0)
    restored = shirt_meshes(snapshot(call)[0])
    require(all(restored[k].tobytes() == base[k].tobytes() for k in base), "byte-identical baked reset")
    reset = view(180)
    (out / "restored.png").write_bytes(reset)
    require(reset == (out / "cut-0-front.png").read_bytes(), "byte-identical preview at cut zero")
    for label, row in report.items():
        require(not row["below_waistband"] and not row["fabric_self"]
                and not any(row["background_holes"].values()), f"{label} skin and cloth clearance")


def measure_cut_rims(out):
    results = {}
    for value in (.5, 1):
        with np.load(out / f"cut-{value}.npz") as mesh:
            results[str(value)] = rim_metrics(mesh)
    write_report(out, "edge-metrics", results)


def draw_cut_matrix(out, gender):
    sheet = Image.new("RGB", (4 * 404 + 110, 3 * 404 + 102), "#f5f6f8")
    draw = ImageDraw.Draw(sheet)
    draw.text((14, 10), f"{gender}    /    {TRACK}    /    bottoms_hem_fit 1", font_size=24, fill="#142d4d")
    draw.text((14, 57), "Cut", font_size=20, fill="#4b6277")
    for row, value in enumerate((0, .5, 1)):
        y = 92 + row * 404
        draw.text((14, y + 180), str(value), font_size=30, fill="#142d4d")
        for col, (angle, _) in enumerate(CUT_VIEWS):
            x = 100 + col * 404
            draw.text((x, 57), angle.capitalize(), font_size=20, fill="#4b6277")
            with Image.open(out / f"cut-{value}-{angle}.png") as im:
                w, h = im.size
                half = round(.32 * h)
                top = round(.20 * h)
                tile = im.crop((w // 2 - half, top, w // 2 + half, top + 2 * half))
                sheet.paste(tile.resize((396, 396), Image.Resampling.LANCZOS), (x, y))
                if value == 1 and angle == "three-quarter":
                    tile.crop((0, round(.12 * h), tile.width, round(.38 * h))).save(out / "edge.png")
    sheet.save(out / "matrix.png")


def cut_export_data(path, fmt, skin_band):
    positions, _, colliders = exported(path, fmt)
    glb = Glb(path)
    doc = glb.json
    mesh = {}
    stats = {}
    for group in doc["meshes"]:
        for prim in group["primitives"]:
            material = doc["materials"][prim["material"]]
            name = material["name"]
            if "_Body_" not in name and "_Bottoms_" not in name:
                continue
            key = "body" if "_Body_" in name else "bottom"
            assert key not in mesh
            attrs = prim["attributes"]
            v = mesh[key] = glb.view(attrs["POSITION"]).astype(float)
            faces = mesh[key + "_faces"] = glb.view(prim["indices"]).reshape(-1, 3)
            stats[key + "_faces"] = len(faces)
            if key != "body":
                continue
            tex = material["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            view = doc["bufferViews"][doc["images"][doc["textures"][tex]["source"]]["bufferView"]]
            start = view.get("byteOffset", 0)
            png = glb.bin[start:start + view["byteLength"]]
            stats["body_texture_sha256"] = hashlib.sha256(png).hexdigest()
            alpha = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))[:, :, 3]
            # Sample the exported UVs inside faces, including near edges.
            tri = v[faces]
            band = (tri[:, :, 1].max(1) >= skin_band[0]) & (tri[:, :, 1].min(1) <= skin_band[1])
            bary = np.array([[i, j, 6 - i - j] for i in range(7) for j in range(7 - i)]) / 6
            y = (bary @ tri[band, :, 1].T).T
            uv = (bary @ glb.view(attrs["TEXCOORD_0"])[faces[band]])[(y >= skin_band[0]) & (y <= skin_band[1])]
            h, w = alpha.shape
            x, y = (uv * [w, h]).astype(int).T
            assert len(x) > 1000
            stats.update(skin_samples=len(x), transparent=int((alpha[y % h, x % w] < 128).sum()))
    stats.update(cut_counts(mesh))
    return stats, positions, colliders


def check_cut_export(client, out, body, require):
    call = client.call
    select(call, 1, TEE)
    select(call, 2, TRACK)
    for name in (HEM, TOP):
        change(call, body, name, 1)
    formats = ("vrm0", "vrm1")

    def export(label):
        for fmt in formats:
            path = out / f"{label}-{fmt}.vrm"
            result = call("vrm_export", output_path=str(path), format=fmt, title="Curved leg openings",
                          author="VRoid MCP tests")
            assert path.is_file() and result["format"] == fmt

    def capture(label):
        call("camera", action="frame", region="body")
        frame = client.stable_preview(timeout=40)
        (out / f"{label}.png").write_bytes(frame)
        return frame

    export("uncut")
    change(call, body, CUT, 1)
    change(call, body, BIAS, -.25)
    target = {k: p["value"] for k, p in parameters(call, body).items()}
    assert target[CUT] == target[HEM] == target[TOP] == 1 and target[BIAS] == -.25
    data, _ = snapshot(call)
    reference = shirt_meshes(data)
    rig = {b["name"]: b["local_to_world"] for b in data["rig_bones"]}
    hip = rig["J_Bip_L_UpperLeg"][1][3]
    band = [hip - .85 * (hip - rig["J_Bip_L_LowerLeg"][1][3]), hip - .02]
    before = capture("before-save")
    path = str(out / "leg-cut.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    require({k: p["value"] for k, p in parameters(call, body).items()} == target, "all values persist")
    current = shirt_meshes(snapshot(call)[0])
    require(all(np.array_equal(current[k], reference[k]) for k in reference), "exact reopened mesh")
    reopened = capture("reopened")
    report = dict(values=target, preview_sha256=hashlib.sha256(before).hexdigest(),
                  reopened_sha256=hashlib.sha256(reopened).hexdigest(), skin_band_m=band)
    write_report(out, "cut-export", report)
    export("cut")
    for fmt in formats:
        base, a, colliders = cut_export_data(out / f"uncut-{fmt}.vrm", fmt, band)
        cut, b, final = cut_export_data(out / f"cut-{fmt}.vrm", fmt, band)
        changes = []
        for (name, v), (other, w) in zip(a, b, strict=True):
            assert name == other
            if v.shape != w.shape or not np.allclose(v, w, atol=1e-5, rtol=0):
                changes.append(name)
        report[fmt] = dict(before=base, after=cut, changed=changes, same_colliders=colliders == final)
        write_report(out, "cut-export", report)
        require(colliders == final and len(changes) == 1 and "_Bottoms_" in changes[0],
                fmt + " isolated bottoms edit and unchanged colliders")
        require(cut["lowest_mm"] > base["lowest_mm"] + 100 and cut["bottom_faces"] != base["bottom_faces"],
                fmt + " raised geometry")
        require(not cut["below_waistband"] and not cut["fabric_self"], fmt + " cloth clearance")
        require(base["body_texture_sha256"] == cut["body_texture_sha256"] and not cut["transparent"],
                fmt + " preserved skin and opaque upper legs")
    require(capture("after-export") == reopened, "restored editor after export")
    require(reopened == before, "exact reopened frame")


def check_cut_layers(client, out, body, require):
    call = client.call
    select(call, 1, TEE)
    select(call, 8, "Black Opaque Tights")
    select(call, 2, TRACK)
    change(call, body, TOP, 1)
    original = shirt_meshes(snapshot(call)[0])

    def protected_pixels(label):
        call("camera", action="view", x=.5, y=.36)
        raw = client.stable_preview(timeout=40)
        (out / f"{label}.png").write_bytes(raw)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        w, h = im.size
        result = {}
        for part, lo, hi in (("shirt", .18, .34), ("tights", .83, .97)):
            crop = im.crop((w // 2 - h // 4, round(lo * h), w // 2 + h // 4, round(hi * h)))
            assert any(a != b for a, b in crop.getextrema())
            result[part] = hashlib.sha256(crop.tobytes()).hexdigest()
        return result

    protected = protected_pixels("uncut")
    for key, low in ((CUT, 0), (BIAS, -1)):
        for value, expected in ((2, 1), (-2, low)):
            result = call("set_param", **body, index=key, value=str(value), extend=True)
            assert float(result["value"]) == expected and result["clamped"] and not result.get("extended")
    dormant = shirt_meshes(snapshot(call)[0])
    require(all(np.array_equal(dormant[k], original[k]) for k in original), "bias dormant at cut zero")
    rows = []
    targets = dict.fromkeys(NAMES, 0) | {TOP: 1, BIAS: -1}

    def set_values(values):
        for key, value in values.items():
            if targets[key] != value:
                change(call, body, key, value)
                targets[key] = value

    def measure(item):
        mesh = shirt_meshes(snapshot(call)[0])
        counts = cut_counts(mesh)
        row = dict(item=item, values=targets.copy(), shirt=shirt_crossings(mesh), **counts)
        rows.append(row)
        write_report(out, "cut-layers", rows)
        print(len(rows), item, counts, row["shirt"], flush=True)
        return mesh

    for bias in (-1, 0, 1):
        set_values({CUT: 1, BIAS: bias})
        mesh = measure(TRACK)
        assert all(np.array_equal(mesh[k], original[k]) for k in original if not k.startswith("bottom"))
        assert protected_pixels(f"bias{bias:+d}") == protected
    write_report(out, "protected", protected)
    assert len({(out / f"bias{bias:+d}.png").read_bytes() for bias in (-1, 0, 1)}) == 3

    set_values({BIAS: 0, HEM: 1})
    keys = ("thigh_girth", *THIGH, "hip_width", "hip_depth")
    current = TRACK
    for sign in (1, -1):
        set_values(dict.fromkeys(keys, sign))
        for item in (TRACK, "Black Cuffed Shorts", "Blue Striped Cycling Shorts"):
            if item != current:
                select(call, 2, item)
                current = item
            assert {k: p["value"] for k, p in parameters(call, body).items()} == targets
            set_values({CUT: .5})
            mid = measure(item)
            set_values({CUT: 1})
            high = measure(item)
            assert rows[-1]["lowest_mm"] > rows[-2]["lowest_mm"] + 20
            assert all(np.array_equal(mid[k], high[k]) for k in mid if not k.startswith("bottom"))
    select(call, 2, "Gray Plaid Pleated Skirt")
    assert parameters(call, body)[CUT]["value"] == 1
    skirt = shirt_meshes(snapshot(call)[0])
    set_values({CUT: 0})
    reset = shirt_meshes(snapshot(call)[0])
    require(all(np.array_equal(reset[k], skirt[k]) for k in skirt), "cut dormant on a skirt")
    failures = [i for i, r in enumerate(rows, 1)
                if r["below_waistband"] or r["fabric_self"] or any(r["shirt"].values())]
    require(not failures, f"layer crossings across {len(rows)} cases, failures {failures}")


def rim_metrics(mesh):
    v = mesh["bottom"]
    # Weld splits (fabric seams), then find the open edges far below the waistband.
    _, source, weld = np.unique(np.round(v, 5), axis=0, return_index=True, return_inverse=True)
    t = weld.ravel()[mesh["bottom_faces"]]
    t = t[(t != np.roll(t, -1, axis=1)).all(1)]
    e = np.stack((t, np.roll(t, -1, axis=1)), axis=2).reshape(-1, 2)
    e, counts = np.unique(np.sort(e, axis=1), axis=0, return_counts=True)
    rim = e[(counts == 1) & (v[source[e], 1].max(1) < v[:, 1].max() - .10)]
    ix, degree = np.unique(rim, return_counts=True)
    assert len(ix) and (degree == 2).all(), (len(ix), np.unique(degree, return_counts=True))
    xyz = v[source[ix]]
    height = []
    for side in (-1, 1):
        edge = xyz[xyz[:, 0] * side > 0]
        height.append([edge[:, 1].min(), edge[:, 1].max()])
    height = np.array(height) * 1000
    assert (np.diff(height, axis=1) > 15).all() and np.max(abs(height[1] - height[0])) < 1, height
    # Exact nearest point on any baked Body triangle. Project onto the plane
    # inside each face and onto segments outside it.
    tri = mesh["body"][mesh["body_faces"]]
    tri = tri[(tri[:, :, 1].min(1) < xyz[:, 1].max() + .08) &
              (tri[:, :, 1].max(1) > xyz[:, 1].min() - .08)]
    a, b, c = tri.transpose(1, 0, 2)
    n = np.cross(b - a, c - a)

    def dot(l, r):
        return np.sum(l * r, axis=-1)

    distances = []
    for p in np.array_split(xyz, 12):
        p = p[:, None, :]
        d = dot(p - a, n) ** 2 / np.maximum(1e-30, dot(n, n))
        inside = dot(n, n) > 1e-22
        sides = []
        for u, w in [(a, b), (b, c), (c, a)]:
            direction = w - u
            t = np.clip(dot(p - u, direction) / np.maximum(dot(direction, direction), 1e-30), 0, 1)
            delta = p - u - direction * t[:, :, None]
            sides.append(dot(delta, delta))
            inside = inside & (dot(np.cross(direction, p - u), n) >= 0)
        distances.extend(np.sqrt(np.where(inside, d, np.min(sides, axis=0)).min(1)) * 1000)
    lateral = np.array(distances)[abs(xyz[:, 0]) > .05]
    assert len(lateral) and np.median(lateral) < 7 and max(lateral) < 12 and min(distances) > 0
    return dict(outer_max_mm=round(float(max(lateral)), 3), boundary_vertices=len(ix), height_mm=height.round(3).tolist(),
                clearance_mm_min_median_p95_max=np.percentile(distances, [0, 50, 95, 100]).round(3).tolist())


def main():
    suites = {"waist": check_waist, "arms": check_arms, "fit": check_fit, "distribution": check_distribution,
              "persistence": check_persistence, "shapes": check_shapes, "garments": check_garments,
              "tops": check_tops, "top_export": check_top_export, "top_layers": check_top_layers,
              "top_accessories": check_top_accessories, "leg_cut": cut_matrix, "cut_export": check_cut_export,
              "cut_layers": check_cut_layers, "bodice": check_bodice}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for model, PNG, mesh and hash evidence")
    parser.add_argument("--gender", choices=["male", "female"], default="female")
    parser.add_argument("--suite", choices=["all", *suites], default="all")
    args = parser.parse_args()
    out = args.output.resolve()
    client = VroidClient("http://127.0.0.1:17891/mcp")
    call = client.call

    def require(condition, label):
        if not condition:
            raise AssertionError(label)
        print("PASS", label, flush=True)

    require(not call("state")["in_edit"], "start at the main menu without discarding an open model")
    out.mkdir(parents=True)
    for name, suite in suites.items():
        if args.suite not in ("all", name):
            continue
        call("create", gender=args.gender)
        try:
            tab = call("categories", section="Body")["categories"][0]
            body = dict(section="Body", category=tab["name"])
            params = parameters(call, body)
            require(set(params) == set(NAMES), "all Body shape keys")
            require(all((p["min"], p["value"], p["max"]) == (-1 if k in (*SIGNED, BIAS) else 0, 0, 1)
                        for k, p in params.items()), "stock defaults")
            suite(client, out, body, require)
        finally:
            if call("state")["in_edit"]:
                call("main_menu")


if __name__ == "__main__":
    main()
