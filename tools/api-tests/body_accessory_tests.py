"""Live stock Body slider regression for embedded Blender accessories, starting at the main menu."""
import argparse
import base64
import hashlib
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS / "comfy-bridge"), str(TOOLS / "engine-handoff")]
from vroid_client import VroidClient

HEAD, CHEST = "J_Bip_C_Head", "J_Bip_C_UpperChest"
SLIDERS = {
    "height": "FigureHeightFemale", "head": "HeadScaleShrink", "neck": "NeckShort",
    "shoulders": "ShoulderNarrow", "chest": "BustScaleShrink|", "arms": "ArmShort",
    "torso": "WaistShort", "waist": "WaistScaleShrink", "legs": "LegShort", "feet": "FootScaleShrink",
    "male_height": "FigureHeightMale", "scale": "WholeBodyScaleShrink", "head_width": "HeadNarrow",
    "sinciput": "SinciputDown", "neck_depth": 7, "neck_width": 8, "clavicle": "ClavicleLow",
    "adams_apple": "NeckAdamsApple", "chest_depth": "BustScaleShrink2", "chest_y": "BustDown",
    "chest_x": "BustClose", "fingers": "FingerThin", "hands": "HandScaleShrink",
}


def parameters(call, body):
    params = call("enter", **body, view="keep")["parameters"]
    return {name: next(p for p in params if (p["index"] == key if isinstance(key, int)
                  else key in p.get("key", ""))) for name, key in SLIDERS.items()}


def fixture(probe):
    face = next(r for r in probe["renderers"] if r["name"] == "Face")
    count = len(face["world_vertices"])
    digest = hashlib.sha256(struct.pack("<i", count))
    digest.update(np.array(face["uv"], dtype="<f4").tobytes())
    digest.update(struct.pack("<i", len(face["submeshes"])))
    for sub in face["submeshes"]:
        digest.update(struct.pack("<i", len(sub["triangles"])))
        digest.update(np.array(sub["triangles"], dtype="<i4").tobytes())
    parts, chains = [], []
    rig = {b["name"]: np.array(b["local_to_world"]) for b in probe["rig_bones"]}
    for name, bone, color, offset in [
        ("Crest", HEAD, "#ff00ff", [0, .145, .20]),
        ("Tassel", HEAD, "#00ffff", [.147, .025, .20]),
        ("Badge", CHEST, "#00ff00", [0, .025, .22]),
    ]:
        png = io.BytesIO()
        Image.new("RGBA", (8, 8), color).save(png, format="PNG")
        center = rig[bone][:3, 3] + offset
        points = center + np.array([[0, .046, 0], [.031, 0, 0], [0, -.046, 0], [-.031, 0, 0]])
        parts.append(dict(name=name, bone_name=bone, base_world=points.tolist(),
                          uv=[[.5, 1], [1, .5], [.5, 0], [0, .5]], triangles=[0, 2, 1, 0, 3, 2],
                          rgba_png=base64.b64encode(png.getvalue()).decode()))
        if name != "Crest":
            chest = bone == CHEST
            chains.append(dict(name=name, parent=bone, blend_parent=chest,
                               bones=[name + suffix for suffix in ("Root", "Tip", "End")],
                               points=[points[0].tolist(), center.tolist(), points[2].tolist()],
                               parts={name: [0, 1, 2, 1.5] if chest else [0, .25, 1, .75]},
                               stiffness=1.4, gravity=.15, drag=.47, radius=.01,
                               spheres=[dict(bone=bone, offset=[0, 0, 0], radius=.03)]))
    return dict(schema="vroid-face-bridge/1", accessories_only=True, vertex_count=count,
                topology_sha256=digest.hexdigest(), reference_rest_world=face["world_vertices"],
                additions=parts, export_springs=chains)


def read_probe(call, tool="face_probe"):
    return json.loads(Path(call(tool)["probe_path"]).read_bytes())


def install(call, out):
    pkg = fixture(read_probe(call, "hair_body_probe"))
    data = json.dumps(pkg, separators=(",", ":")).encode()
    (out / "fixture.json").write_bytes(data)
    path = Path(call("texture_targets")["workspace_root"]) / "face-bridge" / (out.name + "-fixture.json")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    status = call("face_bridge_status")
    assert not status["stored"]
    call("face_import", input_path=str(path), expected_revision=status["revision"])
    assert call("face_bridge_status")["active_sha256"] == hashlib.sha256(data).hexdigest()
    return pkg


def sweep(client, body, params, out, check_frame=None):
    out.mkdir()
    call = client.call
    call("camera", action="frame", region="body", angle="front")

    def capture(label):
        data = client.stable_preview(timeout=40)
        (out / (label + ".png")).write_bytes(data)
        if check_frame:
            check_frame(label, data)
        return data

    def set_value(param, value):
        result = call("set_param", **body, index=param["path"], value=str(value))
        assert float(result["value"]) == value, (name, result)

    neutral = capture("baseline")
    for name, param in params.items():
        assert param["value"] == 0
        # Keep the head markers in frame even with whole-avatar scaling.
        high = {"scale": .09, "male_height": .15, "head": .15}.get(name, .5) * param["max"]
        low = -high if param["min"] < 0 else high / 2
        for suffix, value in (("low", low), ("high", high)):
            set_value(param, value)
            capture(name + "-" + suffix)
        set_value(param, 0)
        assert capture(name + "-reset") == neutral, name + " did not restore the preview"
        print("PASS", out.name, name, low, high, flush=True)

def check_merge(path, probe, package, legacy):
    from merge_face import Glb, rotation_matrix
    glb = Glb(path)
    doc = glb.json
    nodes = doc["nodes"]
    index = {n["name"]: i for i, n in enumerate(nodes) if "name" in n}
    parents = {child: i for i, n in enumerate(nodes) for child in n.get("children", [])}
    world = lambda i: glb.node_world(i, parents)
    node = nodes[index["FaceBridgeAccessories"]]
    skin = doc["skins"][node["skin"]]
    joints = skin["joints"]
    inverse = glb.view(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    assert len(inverse) == len(joints)
    for bone, bind in zip(joints, inverse):
        np.testing.assert_allclose(world(bone) @ bind, np.eye(4), atol=2e-6)
    primitives = doc["meshes"][node["mesh"]]["primitives"]
    assert len(primitives) == 3
    attrs = primitives[0]["attributes"]
    vertices, ids, weights = (glb.view(attrs[k]) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0"))
    assert len(vertices) == 12 and ids.max() < len(joints)
    np.testing.assert_allclose(weights.sum(axis=1), 1, atol=1e-6)
    current = np.array(details(probe)["world_vertices"])
    ext = doc["extensions"]
    table = ext["VRM"]["secondaryAnimation"]["boneGroups"] if legacy else ext["VRMC_springBone"]["springs"]
    chains = {chain["name"]: chain for chain in package["export_springs"]}
    errors = {}
    for part_id, part in enumerate(package["additions"]):
        name, bone = part["name"], part["bone_name"]
        offsets = np.arange(4 * part_id, 4 * part_id + 4)
        np.testing.assert_array_equal(np.unique(glb.view(primitives[part_id]["indices"])), offsets)
        # Independent oracle from the live baked vertices, without the plugin's rebinding maps.
        joint = probe["joints"][bone]
        local = current[offsets] - np.array(joint["position"])
        if legacy:
            local *= [1, 1, -1]
        else:
            local = (local @ rotation_matrix(joint["rotation"])) * [-1, 1, 1]
        parent = index[bone]
        bind = world(parent)
        wanted = local @ bind[:3, :3].T + bind[:3, 3]
        error = abs(vertices[offsets] - wanted).max()
        assert error < 3e-6, (name, error)
        errors[name] = float(error)
        expected = [{bone: 1.}] * 4
        if name in chains:
            recipe = chains[name]
            labels = recipe["bones"]
            chain = [index[label] for label in labels]
            assert [parents[i] for i in chain] == [parent, *chain[:-1]]
            np.testing.assert_allclose([world(i)[:3, 3] for i in chain],
                                       [wanted[0], wanted.mean(axis=0), wanted[2]], atol=3e-6, rtol=0)
            entry = next(t for t in table if t.get("comment" if legacy else "name") == name)
            assert entry["colliderGroups"]
            assert (entry["bones"] == chain[:1] if legacy else [j["node"] for j in entry["joints"]] == chain)
            root, tip = labels[:2]
            expected = ([{bone: 1}, {root: 1}, {tip: 1}, {root: .5, tip: .5}] if bone == CHEST else
                        [{root: 1}, {root: .75, tip: .25}, {tip: 1}, {root: .25, tip: .75}])
        for i, wanted_weights in zip(offsets, expected):
            actual = {nodes[joints[j]]["name"]: float(w) for j, w in zip(ids[i], weights[i]) if w}
            assert actual == wanted_weights, (name, i, actual)
    return dict(max_error_m=errors, joints=len(joints), vertices=len(vertices), chains=len(chains),
                pivots={key: world(index[key])[:3, 3].tolist() for key in (HEAD, CHEST)})


def details(probe):
    extra, = [r for r in probe["renderers"] if r["name"] == "MCPFaceBridge.Details"]
    return extra

def rig(call):
    return {b["name"]: np.array(b["local_to_world"]) for b in read_probe(call, "hair_body_probe")["rig_bones"]}


def check_bound(call, pkg, digest, source):
    status = call("face_bridge_status")
    assert status["stored"] and status["active"] and not status["runtime_error"], status
    assert status["sha256"] == status["active_sha256"] == digest
    probe = read_probe(call)
    assert probe["accessory_binding"]["sha256"] == digest
    extra = details(probe)
    assert extra["materials"] == [a["name"] for a in pkg["additions"]]
    assert not extra["shapes"] and len(extra["weights"]) == status["added_vertices"] == 12
    now = rig(call)
    errors = {}
    for i, part in enumerate(pkg["additions"]):
        bone = part["bone_name"]
        span = slice(4 * i, 4 * i + 4)
        for ids, weights in extra["weights"][span]:
            assert extra["bones"][ids[0]] == bone and weights == [1, 0, 0, 0]
        original = np.column_stack((part["base_world"], np.ones(4)))
        expected = (now[bone] @ np.linalg.solve(source[bone], original.T)).T[:, :3]
        error = abs(expected - extra["world_vertices"][span]).max()
        assert error < 3e-6, (part["name"], error)
        errors[part["name"]] = float(error)
    return probe, errors


def check_pixels(raw, control=None):
    from PIL import ImageFilter
    image = np.array(Image.open(io.BytesIO(raw)).convert("RGB"))
    r, g, b = image.transpose(2, 0, 1)
    masks = [(r > 200) & (g < 50) & (b > 200), (r < 50) & (g > 200) & (b > 200),
             (r < 50) & (g > 200) & (b < 50)]
    counts = [int(m.sum()) for m in masks]
    assert min(counts) > 10, counts
    result = dict(marker_pixels=counts, sha256=hashlib.sha256(raw).hexdigest())
    if control:
        changed = (image != np.asarray(Image.open(control).convert("RGB"))).any(axis=2)
        # Allow a two-pixel antialias fringe around the actual rendered diamonds.
        mask = Image.fromarray(np.logical_or.reduce(masks).astype(np.uint8))
        outside = int((changed & (np.asarray(mask.filter(ImageFilter.MaxFilter(5))) == 0)).sum())
        assert outside == 0 and all(changed[m].all() for m in masks), (control, outside)
        result["outside_pixels"] = outside
    return result


def write(path, report):
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def check_sweep(client, out, body, params):
    call = client.call
    source = rig(call)
    pkg = install(call, out)
    digest = hashlib.sha256((out / "fixture.json").read_bytes()).hexdigest()
    frames = {}

    def check_frame(label, data):
        _, errors = check_bound(call, pkg, digest, source)
        row = check_pixels(data, out / "stock" / (label + ".png"))
        frames[label] = dict(row, max_error_m=errors)
        write(out / "frames.json", frames)

    sweep(client, body, params, out / "bound", check_frame)
    return pkg, digest, source

def persistence(client, out, body, params, pkg, digest, source):
    from handoff import export
    call = client.call
    target = {"legs": .95, "torso": -.5, "waist": -.5}
    for values in ({"legs": .85, "torso": -.4, "waist": -.2}, target):
        for name, value in values.items():
            call("set_param", **body, index=params[name]["path"], value=str(value))
            check_bound(call, pkg, digest, source)

    report = {}

    def record(label):
        current = parameters(call, body)
        values = {name: current[name]["value"] for name in target}
        assert values == target, values
        camera = call("camera", action="frame", region="body", angle="front")
        probe, errors = check_bound(call, pkg, digest, source)
        for bone in (HEAD, CHEST):
            assert probe["joints"][bone]["position"][1] - source[bone][1, 3] > .1
        write(out / (label + ".json"), probe)
        image = client.stable_preview(timeout=40)
        (out / (label + ".png")).write_bytes(image)
        report[label] = dict(check_pixels(image), values=values, max_error_m=errors, camera=camera)
        write(out / "persistence.json", report)
        return probe, image

    before, image = record("edited")
    path = str(out / "edited.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    after, reopened = record("reopened")
    assert before["joints"] == after["joints"]
    assert details(before)["world_vertices"] == details(after)["world_vertices"]
    assert image == reopened, "save/reopen preview changed"
    print("PASS matched-camera save/reopen", flush=True)
    for fmt in ("vrm0", "vrm1"):
        merged, _, stored, info = export(client, out, fmt, fmt, "Stock accessories", "VRoid MCP tests", True)
        assert stored and info["package_sha256"] == digest
        checks = check_merge(merged, after, pkg, fmt == "vrm0")
        check_bound(call, pkg, digest, source)
        report[fmt] = dict(merge=info, checks=checks)
        write(out / "persistence.json", report)
        print("PASS", fmt, checks, flush=True)

    # Import must still reject a source-pose mismatch even when the original package is active.
    status = call("face_bridge_status")
    original = Path(call("face_package_export")["package_path"])
    assert hashlib.sha256(original.read_bytes()).hexdigest() == digest
    response = client.rpc("tools/call", {"name": "face_import", "arguments": {
        "input_path": str(original), "expected_revision": status["revision"]}})
    assert response.get("isError") and "FACE_SOURCE_POSE_MISMATCH" in str(response), response
    check_bound(call, pkg, digest, source)
    assert call("face_bridge_status")["revision"] == status["revision"]
    removed = call("face_restore", expected_revision=status["revision"])
    assert not removed["stored"] and not removed["active"]
    call("set_param", **body, index=params["legs"]["path"], value="0")
    assert not call("face_bridge_status")["stored"]
    print("PASS mismatched import rejected and removal survives rebuild", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New evidence directory")
    out = parser.parse_args().output.resolve()
    client = VroidClient("http://127.0.0.1:17891/mcp")
    call = client.call
    if call("state")["in_edit"]:
        raise RuntimeError("Start at the main menu to protect the open model")
    out.mkdir(parents=True)
    call("create", gender="female")
    try:
        body = dict(section="Body", category=call("categories", section="Body")["categories"][0]["name"])
        params = parameters(call, body)
        sweep(client, body, params, out / "stock")
        binding = check_sweep(client, out, body, params)
        persistence(client, out, body, params, *binding)
    finally:
        if call("state")["in_edit"]:
            call("main_menu")


if __name__ == "__main__":
    main()

