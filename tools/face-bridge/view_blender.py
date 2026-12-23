"""Author Headset view keys on the original indexed VRM face in Blender."""

import json
import math
import sys
from pathlib import Path

import bpy

root = Path(sys.argv[-1])
data = json.loads((root / "input.json").read_text())
points = data["points"]


def ramp(a, b, v):
    t = min(1, max(0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def bell(x):
    return math.exp(-x * x)


def offset(name, point):
    x, y, z = [v * 1000 for v in point]
    r = abs(x)
    side = 1 if x > 0 else -1
    dx = dy = dz = 0
    # Keep the aperture, lash, brow, globe and liner on one moving patch.
    eye = ramp(2, 17, r) * ramp(1459, 1481, y) * ramp(1568, 1539, y) * ramp(2, 35, z)
    lower = ramp(1482, 1459, y) * ramp(-12, 28, z)
    chin = lower * bell((y - 1406) / 19) * bell(x / 32)
    cheek = lower * bell((y - 1446) / 28) * ramp(16, 50, r)
    if name.startswith("Orbit"):
        if (x > 0) == name.endswith("Plus"):
            span = ramp(18, 68, r)
            dx = side * (-1.33 + 1.97 * span) * eye
            dz = (0.12 + 1.61 * span) * eye
    elif name.startswith("Turn"):
        if (x > 0) == name.endswith("Plus"):
            dx = side * 1.37 * cheek
            corner = (
                bell((r - 14) / 9)
                * bell((y - 1447) / 9)
                * ramp(23, 55, z)
                * ramp(0, 10, r)
            )
            dy = 0.4 * corner
            dz = 0.65 * corner
        dy += 0.94 * chin
        dz -= 1.59 * chin
    elif name == "Profile":
        nose = bell(x / 9) * ramp(65, 81, z)
        dz = nose * (-1.56 * bell((y - 1466) / 5.2) + 0.48 * bell((y - 1476) / 6))
        dz -= 0.49 * bell(x / 17) * bell((y - 1447) / 8) * ramp(32, 61, z)
        dz -= 0.96 * chin
    elif name == "High":
        dy = 1.04 * chin - 1.28 * eye
        dz = -1.5 * chin
        dx = side * 0.74 * lower * bell((y - 1422) / 15) * ramp(0, 22, r)
    elif name == "Low":
        dx = -side * 1.8 * cheek
        dy = 1.32 * chin + 0.56 * eye
        dz = -0.44 * chin - 0.79 * eye
    else:
        raise ValueError(name)
    return dx, dy, dz


def blender(p):
    return (p[0], -p[2], p[1])


bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("Headset face")
mesh.from_pydata([blender(p) for p in points], [], data["triangles"])
mesh.update()
obj = bpy.data.objects.new("Headset view correctives", mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
obj.shape_key_add(name="Basis")
for label, count in data["parts"]:
    mat = bpy.data.materials.new(label)
    mesh.materials.append(mat)
start = 0
for index, (_, count) in enumerate(data["parts"]):
    for i in range(start, start + count):
        mesh.polygons[i].material_index = index
        mesh.polygons[i].use_smooth = True
    start += count
uv = mesh.uv_layers.new(name="UVMap")
for loop in mesh.loops:
    u, v = data["uv"][loop.vertex_index]
    uv.data[loop.index].uv = u, 1 - v
for name in data["keys"]:
    key = obj.shape_key_add(name="VertexView" + name, from_mix=False)
    for i, p in enumerate(points):
        delta = offset(name, p)
        key.data[i].co = blender([v + d * 0.001 for v, d in zip(p, delta, strict=True)])
bpy.ops.wm.save_as_mainfile(filepath=str(root / "HeadsetView.blend"))
bpy.ops.wm.open_mainfile(filepath=str(root / "HeadsetView.blend"))
keys = bpy.context.view_layer.objects.active.data.shape_keys.key_blocks
result = {}
for name in data["keys"]:
    delta = []
    for a, b in zip(keys[0].data, keys["VertexView" + name].data, strict=True):
        x, y, z = b.co - a.co
        delta.append([x, z, -y])
    result[name] = delta
(root / "keys.json").write_text(json.dumps(result))
