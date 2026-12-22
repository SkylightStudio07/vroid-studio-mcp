"""Build editable Bezier spines and sweep the cross-sections in Blender."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import interpolate_bezier


def xyz(v):
    return np.stack((v[..., 0], -v[..., 2], v[..., 1]), axis=-1) * 0.001


def loft(job, curves, surfaces):
    name = job["name"]
    original = np.array(job["original"])
    target = np.array(job["points"])
    radii = np.array(job["radii"])
    offsets = np.asarray(job["offsets"])
    curve = bpy.data.curves.new(name + "Guide", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 6
    spline = curve.splines.new("BEZIER")
    chosen = (
        np.arange(len(target))
        if job["key"] == 32
        else np.unique(np.r_[np.arange(0, len(target), 2), len(target) - 1])
    )
    spline.bezier_points.add(len(chosen) - 1)
    control = xyz(target[chosen])
    for j, pt in enumerate(spline.bezier_points):
        pt.co = control[j]
        pt.handle_left_type = pt.handle_right_type = "AUTO"
        pt.radius = float(radii[chosen[j]])
    obj = bpy.data.objects.new(curve.name, curve)
    curves.objects.link(obj)
    bpy.context.view_layer.update()
    spine = []
    for j, (a, b) in enumerate(
        zip(spline.bezier_points, spline.bezier_points[1:], strict=False)
    ):
        step = int(chosen[j + 1] - chosen[j])
        spine.extend(
            interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, step + 1)[:-1]
        )
    spine.append(spline.bezier_points[-1].co.copy())
    spine = np.asarray(spine, dtype=float)[:, [0, 2, 1]] * [1000.0, 1000.0, -1000.0]
    verts = []
    for a, b, section, c, w in zip(
        np.gradient(original, axis=0),
        np.gradient(spine, axis=0),
        offsets,
        spine,
        radii,
        strict=True,
    ):
        rotation = Vector(a).rotation_difference(Vector(b)).to_matrix()
        verts.extend(c + section @ np.array(rotation).T * w)
    verts.extend([spine[0], spine[-1]])
    points = np.asarray(verts)
    data = bpy.data.meshes.new(name)
    data.from_pydata(xyz(points).tolist(), [], job["triangles"])
    data.update()
    if data.validate():
        raise ValueError("Invalid strand mesh")
    data.polygons.foreach_set("use_smooth", [True] * len(data.polygons))
    obj = bpy.data.objects.new(name, data)
    surfaces.objects.link(obj)
    data.materials.append(
        bpy.data.materials["Graphite" if job["key"] == 16 else "Ivory"]
    )
    return points * 0.001


def main(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, rgb in [
        ("Graphite", (0.099, 0.064, 0.071)),
        ("Ivory", (0.87, 0.78, 0.68)),
    ]:
        bpy.data.materials.new(name).diffuse_color = (*rgb, 1)
    curves, surfaces = [
        bpy.data.collections.new(n) for n in ("Bezier spines", "Swept locks")
    ]
    for collection in (curves, surfaces):
        bpy.context.scene.collection.children.link(collection)
    jobs = json.loads((root / "guides.json").read_text(encoding="utf8"))
    result = {j["name"]: loft(j, curves, surfaces) for j in jobs}
    np.savez(root / "locks.npz", **result)
    curves.hide_viewport = True
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "Hair.blend"))


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
