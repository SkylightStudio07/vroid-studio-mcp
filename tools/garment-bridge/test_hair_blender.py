"""Exercise hair live sync with background Blender and a dedicated app at its model menu."""

import sys
import json
from pathlib import Path
from uuid import uuid4

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vroid_garment as g
from test_live_blender import reject

call = g.call


def test(out, fixture=None):
    if not bpy.app.background or call("state")["in_edit"]:
        raise RuntimeError("Use a dedicated app at the main menu and background Blender")
    out.mkdir(parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    g.register()
    if fixture:
        call("open", path=str(fixture))
    else:
        call("create", gender="female")
        front = call("categories", section="Hairstyle")["categories"][1]["name"]
        call("select_preset", section="Hairstyle", category=front, index=1)
    call("save", path=str(out / "base.vroid"))
    baseline = call("outfit_status")["saved"]
    bpy.ops.vroid.hair_mesh(action="PULL")
    link = g._hair
    assert not link.state["saved"], "Use a brush hair fixture without embedded hair edits"
    assert len(link.layers) > 1
    layer = max(
        (s for s in link.layers.values() if s["name"] != "BaseHair"),
        key=lambda s: max(p[2] for p in s["vertices"]),
    )
    obj = next(o for o in bpy.context.scene.objects if o.get("hair_source") == layer["id"])
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    mesh = obj.data
    uv = mesh.uv_layers.active.data[0]
    before = uv.uv.copy()
    uv.uv.x += 0.05
    reject(lambda: link.send([obj]), "UVs changed")
    uv.uv = before
    mesh.attributes["vroid_vertex"].data[0].value = 3
    reject(lambda: link.send([obj]), "topology")
    mesh.attributes["vroid_vertex"].data[0].value = 0
    bpy.ops.vroid.hair_mesh(action="WATCH")
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(mesh)
    for vertex in bm.verts:
        vertex.co.z += 0.005
    bmesh.update_edit_mesh(mesh)
    bpy.context.view_layer.update()
    assert g._hair_dirty
    g._hair_dirty -= 1
    assert g.hair_tick() and link.state["edited_layers"] == 1, g._hair_message
    token = link.state["preview"]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.vroid.hair_mesh(action="STOP")
    assert not bpy.app.timers.is_registered(g.hair_tick)
    bpy.ops.vroid.hair_mesh(action="FOLLOW")
    mirror = g._mirror
    count = len(mirror.data.vertices)
    face = next(i for i, o in enumerate(link.layers.values()) if o["id"] == layer["id"])
    index = sum(len(o["vertices"]) for o in list(link.layers.values())[:face])
    z = mirror.data.vertices[index].co.z
    obj.location.z += 0.002
    bpy.context.view_layer.update()
    link.send([obj])
    assert link.state["preview"] != token
    assert g.hair_tick() and abs(mirror.data.vertices[index].co.z - z - 0.002) < 1e-5
    for field, value, reason in [
        ("session", "stale", "STALE_HAIR_MESH_SESSION"),
        ("expected_revision", -1, "STALE_HAIR_MESH_SESSION"),
        ("preview", token, "STALE_HAIR_MESH_PREVIEW"),
    ]:
        reject(lambda: call("hair_mesh_cancel", **{**link.args(), field: value}), reason)
    reject(lambda: call("vrm_export", output_path=str(out / "pending.vrm")), "HAIR_MESH_EXPORT")
    options = bpy.context.scene.vroid_hair
    options.segments = 14
    options.sides = 6
    locks = []
    for style in ["BACK", "BANG", "PONY", "SIDE"]:
        options.style = style
        options.count = 4
        locks.append(g.generate_locks(bpy.context, link))
    link.send(locks)
    expected = sum(len(o.data.vertices) for o in locks)
    assert link.state["generated_vertices"] == expected and link.state["edited_layers"] == 1
    assert g.hair_tick() and len(mirror.data.vertices) == count + expected
    g.stop_hair()
    for change, reason in [
        (dict(scalp="invalid"), "HAIR_MESH_SCALP"),
        (dict(edits=[dict(source="bad", indices=[1], offsets=[])]), "HAIR_MESH_EDITS"),
        (dict(triangles=[0, 1, 1]), "HAIR_MESH_TRIANGLE"),
    ]:
        path = link.folder / (uuid4().hex + ".json")
        path.write_text(json.dumps(dict(link.current, **change)), encoding="utf8")
        reject(lambda: call("hair_mesh_preview", **link.args(), input_path=str(path)), reason)
        path.unlink()
    link.check()
    link.change("cancel")
    assert not link.state["active"]
    link.send([obj, *locks])
    preview = link.state["preview"]
    result = link.change("commit")
    assert (
        result["saved"] == preview
        and result["stable_preview_hash"]
        and Path(result["checkpoint_path"]).is_file()
    )
    call("save", path=str(out / "hair.vroid"))
    call("main_menu")
    call("open", path=str(out / "hair.vroid"))
    reject(link.check, "VRoid changed")
    link = g.HairLink()
    assert link.state["saved"] == preview and link.state["active"]
    assert call("outfit_status")["saved"] == baseline
    pulled = link.pull(bpy.context)
    saved = next(o for o in pulled.objects if o.get("hair_locks"))
    saved.location.x += 0.002
    bpy.context.view_layer.update()
    link.send([saved])
    assert link.state["generated_vertices"] == expected
    link.change("cancel")
    for fmt in ("vrm0", "vrm1"):
        path = out / (fmt + ".vrm")
        call("vrm_export", output_path=str(path), format=fmt, title="Hair test", author="Test")
        blob = path.read_bytes()
        doc = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])
        material = next(m for m in doc["materials"] if m["name"].startswith("MCPHair_0"))
        assert "baseColorTexture" in material["pbrMetallicRoughness"]
        assert call("hair_mesh_status")["active"]
    removed = g.HairLink().change("remove")
    assert not removed["saved"] and not removed["active"] and call("outfit_status")["saved"] == baseline
    call("save", path=str(out / "removed.vroid"))
    call("main_menu")
    g.unregister()
    print(
        "PASS: native edit, both live directions, guards, 4 generators, commit, reopen, replacement, both VRMs and removal"
    )


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    test(*(Path(x).resolve() for x in args))
