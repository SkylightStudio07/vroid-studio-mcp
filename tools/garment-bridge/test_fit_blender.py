"""Exercise Body Fit in background Blender with a dedicated app at its main menu."""

import json
import sys
from pathlib import Path
from uuid import uuid4

import bpy
import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vroid_garment as g
from test_live_blender import reject

call = g.call


def verify_weights(link, obj):
    ref = link.reference
    desc = call("outfit_probe", **link.args())
    data = json.loads(Path(desc["path"]).read_text("utf-8"))
    garment = data["garment"]
    payload, _ = g.outfit_data([obj], ref, link.surface)
    ids = payload["source_vertices"]
    assert len(data["hidden_faces"]) == link.state["hidden_faces"]
    assert link.state["linked_vertices"] == len(ids) == len(garment["vertices"])
    for key in ["joints", "weights"]:
        assert np.array_equal(np.asarray(garment[key]), np.asarray(ref[key])[ids])
    return payload


def test(out):
    if not bpy.app.background or call("state")["in_edit"]:
        raise RuntimeError("Use a dedicated app at the main menu and background Blender")
    out.mkdir(parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    g.register()
    call("create", gender="female")
    call("save", path=str(out / "base.vroid"))
    bpy.ops.vroid.outfit(action="CONNECT")
    link = g._link
    options = bpy.context.scene.vroid_fit
    options.cut = "CUSTOM"
    bpy.ops.vroid.fit(action="PICK")
    picker = bpy.context.active_object
    bm = bmesh.from_edit_mesh(picker.data)
    for face in bm.faces:
        face.select_set(face.calc_center_median().z < 0.55)
    bmesh.update_edit_mesh(picker.data)
    bpy.ops.vroid.fit(action="CREATE")
    obj = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    options.local_gap = 6.5
    bpy.ops.vroid.fit(action="SELECTED")
    assert link.send([obj])["max_gap_mm"] == 6.5
    bpy.ops.vroid.fit(action="RESET")
    assert link.send([obj])["max_gap_mm"] == options.legs
    bpy.ops.object.mode_set(mode="OBJECT")
    assert not link.change("cancel")["hidden_faces"]
    obj.data.vertices[0].co.x += .08
    reject(lambda: g.correct_fit(bpy.context, obj, link.reference, options), "unsculpted")
    g.refit(obj, link.reference, options, "REFIT")
    bpy.ops.vroid.fit(action="DETACH")
    assert "source_vertices" not in g.outfit_data([obj], link.reference, link.surface)[0]
    pieces = []
    for cut in ["TOP", "LEGS", "SUIT"]:
        options.cut = cut
        bpy.ops.vroid.fit(action="CREATE")
        pieces.append(bpy.context.active_object)
    obj = pieces[-1]
    assert sum(len(o.data.polygons) for o in pieces[:2]) == len(obj.data.polygons)
    link.send(pieces[:2])
    assert link.state["linked_vertices"] == link.state["vertices"]
    assert not link.state["hidden_faces"]
    link.send([obj])
    before = g.pose_checks(link)
    assert any(p["visible"] for p in before.values())
    coords = [v.co.copy() for v in obj.data.vertices]
    assert bpy.ops.vroid.fit(action="CORRECT") == {"FINISHED"}
    corrected = bpy.context.active_object
    assert corrected != obj and corrected.data != obj.data and obj.hide_get()
    assert [v.co for v in obj.data.vertices] == coords and link.poses == before
    assert max((a-b.co).length for a, b in zip(coords, corrected.data.vertices)) <= .003001
    link.send([corrected])
    fixed = g.pose_checks(link)
    def counts(report):
        return [p["all"] for p in report.values()]

    assert list(corrected["fit_crossings_before"]) == counts(before)
    assert list(corrected["fit_crossings_after"]) == counts(fixed)
    (out / "pose-fit.json").write_text(json.dumps({
        "poses": list(before), "before": counts(before), "after": counts(fixed)
    }, indent=2), encoding="utf-8")
    print("Pose correction", counts(before), counts(fixed))
    assert all(fixed[k]["all"] <= before[k]["all"] for k in before)
    assert sum(counts(fixed)) < sum(counts(before))
    verify_weights(link, corrected)
    g.refit(corrected, link.reference, options, "REFIT")
    link.send([corrected])
    assert counts(g.pose_checks(link)) == counts(fixed)
    link.change("commit")
    call("save", path=str(out / "corrected.vroid"))
    call("main_menu")
    call("open", path=str(out / "corrected.vroid"))
    link = g.OutfitLink()
    assert counts(g.pose_checks(link)) == counts(fixed)
    corrected.hide_set(True)
    obj.hide_set(False)
    options.hide_skin = True
    assert not link.send([obj])["crossings"]
    assert link.state["hidden_faces"] > 0
    original = link.state["preview"]
    after = g.pose_checks(link)
    assert len(after) == 7 and all(p["visible"] == 0 for p in after.values()), after
    assert all(after[k]["all"] == before[k]["visible"] for k in before)
    payload = verify_weights(link, obj)
    for value, reason in [(999999, "invalid source vertices"), (-1, "source topology changed")]:
        broken = list(payload["source_vertices"])
        broken[0] = value
        path = link.folder / (uuid4().hex + ".json")
        path.write_text(json.dumps(dict(payload, source_vertices=broken)), encoding="utf-8")
        reject(lambda: call("outfit_preview", **link.args(), input_path=str(path)), reason)
        path.unlink()
    link.check()
    assert link.change("commit")["saved"] == original
    call("save", path=str(out / "fitted.vroid"))
    call("main_menu")
    call("open", path=str(out / "fitted.vroid"))
    link = g.OutfitLink()
    assert link.state["saved"] == original and link.reference["body"] == payload["body"]
    masked = link.state["hidden_faces"]
    options.hide_skin = False
    link.send([obj])
    assert not link.state["hidden_faces"]
    assert link.change("cancel")["hidden_faces"] == masked
    assert g.pose_checks(link) == after
    category = call("categories", section="Body")["categories"][0]["name"]
    call("set_param", section="Body", category=category, index="thigh_girth", value="0.35")
    link = g.OutfitLink()
    assert link.state["error"] and not link.state["active"], link.state
    reject(lambda: link.send([obj]), "Refit")
    g.refit(obj, link.reference, options, "REFIT")
    options.hide_skin = True
    link.send([obj])
    verify_weights(link, obj)
    assert link.change("commit")["active"]
    call("save", path=str(out / "refit.vroid"))
    call("main_menu")
    call("open", path=str(out / "refit.vroid"))
    link = g.OutfitLink()
    assert link.state["active"] and not link.state["error"]
    assert not link.change("remove")["hidden_faces"]
    call("save", path=str(out / "removed.vroid"))
    call("main_menu")
    g.unregister()
    print("PASS: face selection, gap overrides, split suit, exact weights, 7 poses, mask, refit and restore")


if __name__ == "__main__":
    test(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
