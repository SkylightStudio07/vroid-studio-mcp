"""Run in factory-startup background Blender with a dedicated app at its model menu."""
import json
import sys
from pathlib import Path
from uuid import uuid4

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vroid_garment as bridge

call = bridge.call


def reject(fn, error):
    try:
        fn()
    except ValueError as exc:
        assert error in str(exc), str(exc)
        return
    raise AssertionError("Expected " + error)


def test(out):
    if call("state")["in_edit"] or not bpy.app.background:
        raise RuntimeError("Use background Blender and a dedicated VRoid instance at the main menu")
    out.mkdir(parents=True)
    call("create", gender="female")
    call("save", path=str(out / "base.vroid"))
    call("camera", action="frame", region="upper", angle="front")
    desc = call("garment_export", group="Tops")
    path = Path(desc["path"])
    base = json.loads(path.read_text("utf-8"))
    target = base["group"]
    args = dict(group=target, expected_revision=base["revision"])
    brush = dict(args, source=base["source"], session=base["session"], vertex=0,
                 radius=.08, dx=0, dy=.002, dz=0)
    for field, val, reason in [
        ("expected_revision", -1, "STALE_GARMENT_REVISION"),
        ("source", "0"*64, "GARMENT_SOURCE"),
        ("session", "other", "STALE_GARMENT_SESSION"),
        ("radius", 0, "GARMENT_BRUSH_RANGE"),
        ("vertex", -1, "GARMENT_BRUSH_RANGE"),
    ]:
        reject(lambda: call("garment_brush", **{**brush, field: val}), reason)
    reject(lambda: call("garment_apply", **args, input_path="../outside.json"), "PATH_NOT_ALLOWED")
    patch = dict(source=base["source"], session=base["session"], indices=[0], offsets=[[0, 0, 0]])
    a, b = base["mesh"]["triangles"][:2]
    collapse = [v-u for u, v in zip(base["mesh"]["vertices"][a], base["mesh"]["vertices"][b])]
    for change, reason in [
        (dict(indices=[0, 0], offsets=[[0, 0, 0]]*2), "GARMENT_RANGE"),
        (dict(offsets=[[.251, 0, 0]]), "GARMENT_RANGE"),
        (dict(indices=[a], offsets=[collapse]), "GARMENT_TRIANGLE"),
        ({}, "GARMENT_NO_CHANGE"),
    ]:
        invalid = path.with_name(uuid4().hex + ".json")
        invalid.write_text(json.dumps({**patch, **change}), encoding="utf-8")
        reject(lambda: call("garment_apply", **args, input_path=str(invalid)), reason)
    assert call("garment_list")["revision"] == base["revision"]
    bridge.register()
    bpy.ops.vroid.garment(action="LIST")
    bpy.ops.vroid.garment(action="PULL", target=target)
    obj = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.object.mode_set(mode="OBJECT")
    reject(lambda: bridge.patch(obj, base), "No vertex changes")
    attr = obj.data.attributes["vroid_vertex"]
    attr.data[0].value = 5
    reject(lambda: bridge.patch(obj, base), "Topology")
    attr.data[0].value = 0
    uv = obj.data.uv_layers.active.data[0]
    old = uv.uv.copy()
    uv.uv.x += .1
    reject(lambda: bridge.patch(obj, base), "UVs")
    uv.uv = old
    for v in obj.data.vertices:
        x, _, z = v.co
        t = min(1, max(0, ((abs(x) - .135)*.86 - (z - 1.21)*.51)/.144))
        if abs(x) > .14 and z > 1.02:
            k = t*t*(3 - 2*t)*min(1, (abs(x) - .14)/.055)
            v.co.x += (.068 if x > 0 else -.068)*k
            v.co.z += (-.053 + (z - 1.14)*.09)*k
            v.co.y *= 1 + .12*k
    result = bridge.push(obj)
    assert Path(result["checkpoint_path"]).is_file()
    _, edited = bridge.snapshot(target)
    assert edited["source"] != base["source"]
    assert all(edited["mesh"][k] == base["mesh"][k] for k in ("triangles", "uv"))
    assert edited["body"] == base["body"]
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "garment.blend"))
    call("save", path=str(out / "edited.vroid"))
    call("main_menu")
    call("open", path=str(out / "edited.vroid"))
    _, reopened = bridge.snapshot(target)
    assert reopened["source"] == edited["source"]
    reject(lambda: bridge.push(obj), "VRoid changed")
    bpy.ops.vroid.garment(action="RECONNECT")
    assert obj["vroid_session"] == reopened["session"]
    brush.update(source=reopened["source"], session=reopened["session"], expected_revision=reopened["revision"])
    change = call("garment_brush", **brush)
    assert change["vertices_changed"] > 1
    assert call("garment_export", group=target)["source"] != edited["source"]
    call("garment_restore", group=target, expected_revision=change["revision"])
    assert call("garment_export", group=target)["source"] == base["source"]
    assert not call("garment_list")["stored_targets"]
    call("main_menu")
    bridge.unregister()
    print("PASS: guards, pull, edit, readback, save/reopen, reconnect, brush, restore", result)


if __name__ == "__main__":
    test(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
