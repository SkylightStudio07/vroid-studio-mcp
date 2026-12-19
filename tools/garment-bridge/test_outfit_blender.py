"""Run in factory-startup background Blender with a dedicated app at the model menu."""

import json
import sys
from math import cos, sin, tau
from pathlib import Path
from uuid import uuid4

import bpy
import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vroid_garment as g
from test_live_blender import reject

call = g.call


def garment():
    verts = []
    polys = []
    uvs = []
    materials = []
    N = 160
    rings = [
        (0.956, 0.164, 0.146, 0),
        (0.950, 0.167, 0.149, 0),
        (0.945, 0.166, 0.148, 0),
        (0.906, 0.178, 0.153, 0),
        (0.90, 0.18, 0.155, 0),
        (0.896, 0.18, 0.155, 0),
        (0.873, 0.188, 0.168, 0.002),
        (0.80, 0.212, 0.185, 0.006),
        (0.715, 0.24, 0.199, 0.010),
        (0.602, 0.275, 0.228, 0.016),
        (0.572, 0.284, 0.234, 0.019),
        (0.564, 0.286, 0.236, 0.019),
        (0.551, 0.29, 0.239, 0.019),
        (0.546, 0.291, 0.24, 0.019),
        (0.535, 0.294, 0.243, 0.020),
    ]
    for j, (z, rx, ry, pleat) in enumerate(rings):
        for i in range(N):
            a = i * tau / N
            fold = pleat * (cos(16 * a) + 0.18 * cos(32 * a))
            verts.append(((rx + fold) * sin(a), 0.009 + (ry + fold) * cos(a), z + pleat * 0.11 * cos(16 * a)))
            if not j:
                continue
            k = i + (j - 1) * N
            l = (i + 1) % N + (j - 1) * N
            polys.append((k, l, l + N, k + N))
            materials.append(2 if j in [2, 5, 13] else 3 if j == 11 else 0 if j < 6 else 1)
            u = i / N
            v = (i + 1) / N
            uvs.extend([(u, 1 - (j - 1) / 14), (v, 1 - (j - 1) / 14), (v, 1 - j / 14), (u, 1 - j / 14)])
    mesh = bpy.data.meshes.new("Pleated shell")
    mesh.from_pydata(verts, [], polys)
    mesh.update()
    obj = bpy.data.objects.new("Slate · pleated skirt", mesh)
    bpy.context.collection.objects.link(obj)
    layer = mesh.uv_layers.new()
    for loop, coord in zip(layer.data, uvs):
        loop.uv = coord
    for name, rgb in [
        ("Band", (0.025, 0.029, 0.072)),
        ("Twill", (0.055, 0.086, 0.16)),
        ("Piping", (0.96, 0.45, 0.11)),
        ("Trim", (0.8, 0.85, 0.92)),
    ]:
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*rgb, 1)
        m.use_nodes = True
        shader = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = (*rgb, 1)
        if name == "Twill":
            image = bpy.data.images.new("Woven stripes", 512, 64, alpha=True, float_buffer=True)
            y, x = np.indices((64, 512))
            light = 0.78 + 0.29 * np.cos(tau * (x + 0.5) / 32) + 0.04 * ((x + y) % 3)
            light[:, 4::32] += 0.35
            pixels = np.ones((64, 512, 4), dtype=np.float32)
            pixels[:, :, :3] = light[:, :, None] * rgb
            image.pixels.foreach_set(pixels.ravel())
            image.update()
            image.pack()
            tex = m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = image
            m.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
        mesh.materials.append(m)
    for f, slot in zip(mesh.polygons, materials):
        f.use_smooth = True
        f.material_index = slot
    mod = obj.modifiers.new("Lining", "SOLIDIFY")
    mod.thickness = 0.002
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    return obj


def crossing(link):
    surface = link.surface
    face = max(
        surface.faces,
        key=lambda f: (
            (surface.points[f[1]] - surface.points[f[0]])
            .cross(surface.points[f[2]] - surface.points[f[0]])
            .length
        ),
    )
    a, b, c = (surface.points[i] for i in face)
    center = (a + b + c) / 3
    normal = (b - a).cross(c - a).normalized()
    mesh = bpy.data.meshes.new("Clearance")
    mesh.from_pydata(
        [center.lerp(p, 0.2) + normal * d for p, d in zip((a, b, c), (-0.002, 0.002, 0.002))], [], [(0, 1, 2)]
    )
    mesh.update()
    obj = bpy.data.objects.new("Probe", mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()

    def check():
        return g.outfit_data([obj], link.reference, surface)[1]

    before = check()
    assert before["crossings"] == before["near_inside"] == 1, before
    assert g.clear_body([obj], surface) == 3
    after = check()
    assert after["crossings"] == after["near_inside"] == 0, after
    bpy.data.objects.remove(obj, do_unlink=True)


def check_vrm(path, expected):
    blob = path.read_bytes()
    length = int.from_bytes(blob[12:16], "little")
    doc = json.loads(blob[20 : 20 + length])

    def read(index):
        attr = doc["accessors"][index]
        view = doc["bufferViews"][attr["bufferView"]]
        offset = 28 + length + view.get("byteOffset", 0) + attr.get("byteOffset", 0)
        dtype = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[attr["componentType"]]
        dim = {"SCALAR": 1, "VEC2": 2, "VEC4": 4}[attr["type"]]
        assert "byteStride" not in view or view["byteStride"] == np.dtype(dtype).itemsize * dim
        return np.frombuffer(blob, dtype, attr["count"] * dim, offset).reshape(-1, dim)

    found = set()
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        for part in doc["meshes"][node["mesh"]]["primitives"]:
            material = doc["materials"][part["material"]]
            name = material["name"].split(" ")[0]
            if not name.startswith("MCPOutfit_"):
                continue
            found.add(name)
            indices = read(part["indices"]).ravel()
            assert len(indices) == len(expected["parts"][int(name.split("_")[1])]["triangles"])
            attrs = part["attributes"]
            weights = read(attrs["WEIGHTS_0"])[indices]
            assert np.allclose(weights.sum(axis=1), 1) and np.all(weights >= 0)
            assert read(attrs["JOINTS_0"])[indices].max() < len(doc["skins"][node["skin"]]["joints"])
            assert np.ptp(read(attrs["TEXCOORD_0"])[indices, 0]) > 0.9
            assert "baseColorTexture" in material["pbrMetallicRoughness"]
            assert "normalTexture" not in material or material["normalTexture"].get("scale") == 0
    assert len(found) == len(expected["parts"])


def test(out):
    if not bpy.app.background or call("state")["in_edit"]:
        raise RuntimeError("Use background Blender and a dedicated app at the main menu")
    out.mkdir(parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    g.register()
    call("create", gender="female")
    call("save", path=str(out / "base.vroid"))
    bpy.ops.vroid.outfit(action="BODY")
    link = g._link
    base = link.state.copy()
    crossing(link)
    obj = garment()
    reject(lambda: g.clear_body([obj], link.surface), "single-user")
    bpy.ops.vroid.outfit(action="WATCH")
    token = link.state["preview"]
    assert token and g._watching and link.state["vertices"] > len(obj.data.vertices)
    assert link.state["multi_weight"] > 0 and not link.report["crossings"], link.report
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(obj.data)
    for v in bm.verts:
        if v.co.z < 0.72:
            v.co.x *= 1.01
    bmesh.update_edit_mesh(obj.data)
    bpy.context.view_layer.update()
    assert g._dirty is not None
    g._dirty -= 1
    assert g.sync_tick() and link.state["preview"] != token, g._message
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.vroid.outfit(action="STOP")
    assert not g._watching and not bpy.app.timers.is_registered(g.sync_tick)
    assert link.state["revision"] == base["revision"] and not link.state["saved"]
    for field, value, reason in [
        ("session", "expired", "STALE_OUTFIT_SESSION"),
        ("expected_revision", -1, "STALE_OUTFIT_SESSION"),
        ("preview", token, "STALE_OUTFIT_PREVIEW"),
    ]:
        reject(lambda: call("outfit_cancel", **{**link.args(), field: value}), reason)
    reject(lambda: call("vrm_export", output_path=str(out / "pending.vrm")), "OUTFIT_EXPORT")
    reject(lambda: call("outfit_preview", **link.args(), input_path="../outside.json"), "PATH_NOT_ALLOWED")
    data, _ = g.outfit_data([obj], link.reference, link.surface)
    assert len(data["parts"]) == 4
    for change, reason in [
        (dict(body="wrong"), "fingerprint"),
        (dict(anchors=[-1] * len(data["anchors"])), "anchor"),
        (dict(bary=[[0, 0, 0]] * len(data["anchors"])), "barycentric"),
        (dict(parts=[dict(triangles=[0, 0, 1])]), "zero area"),
    ]:
        path = link.folder / (uuid4().hex + ".json")
        path.write_text(json.dumps({**data, **change}), encoding="utf-8")
        reject(lambda: call("outfit_preview", **link.args(), input_path=str(path)), reason)
        path.unlink()
    link.check()
    bpy.ops.vroid.outfit(action="CANCEL")
    assert not call("outfit_status")["active"] and link.state["revision"] == base["revision"]
    link.send([obj])
    expected = link.state["preview"]
    result = link.change("commit")
    assert result["saved"] == expected and not result["preview"] and result["active"]
    assert Path(result["checkpoint_path"]).is_file() and result["stable_preview_hash"]
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "outfit.blend"))
    call("save", path=str(out / "outfit.vroid"))
    call("main_menu")
    call("open", path=str(out / "outfit.vroid"))
    reopened = call("outfit_status")
    assert reopened["saved"] == expected and reopened["active"], reopened
    reject(link.check, "VRoid changed")
    for fmt in ("vrm0", "vrm1"):
        result = call(
            "vrm_export", output_path=str(out / (fmt + ".vrm")), format=fmt, title="Slate", author="Test"
        )
        assert result["bytes"] > 0 and call("outfit_status")["active"]
        check_vrm(out / (fmt + ".vrm"), data)
    link = g.OutfitLink()
    removed = link.change("remove")
    assert not removed["saved"] and not removed["active"]
    call("save", path=str(out / "removed.vroid"))
    call("main_menu")
    call("open", path=str(out / "removed.vroid"))
    assert not call("outfit_status")["saved"]
    call("main_menu")
    g.unregister()
    print("PASS: body clearance, live edit, guards, cancel, commit, reopen, both VRMs, remove", reopened)


if __name__ == "__main__":
    test(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
