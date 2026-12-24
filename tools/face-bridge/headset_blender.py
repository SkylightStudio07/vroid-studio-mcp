"""Build an editable, textured Headset face and reproject all absolute poses."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

root = Path(sys.argv[-1])
sys.path.insert(0, str(Path(__file__).resolve().parent))
from headset_surface import transform

meta = json.loads((root / "input.json").read_text())
data = np.load(root / "source.npz")
cfg = meta["controls"]
preposed = cfg.get("preposed", False)
contour = "cheekTrim" in cfg
smile = "lipShift" in cfg
mandible = "jawTaper" in cfg
jaw = "jawFill" in cfg or contour or smile or mandible
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("Headset portrait")


def blender(v):
    return np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])


xyz = data["xyz"].astype(float)
normal = data["normal"].astype(float)
base, ns = (xyz * 1000, normal) if preposed else transform(xyz * 1000, normal, cfg)
base = base * 0.001
mesh.from_pydata(blender(base).tolist(), [], data["tri"].tolist())
mesh.update()
stage = (
    "Upper cheek 25f"
    if "upperStrength" in cfg
    else "Neon 25e"
    if "neonStrength" in cfg
    else "Edge 25d"
    if "edgeStrength" in cfg
    else "Curve 25c"
    if "roundness" in cfg
    else "Cheek 25b"
    if "rearPull" in cfg
    else "Mandible 25"
    if mandible
    else "Lift 23"
    if preposed
    else "Smile 22"
    if smile
    else "Contour 20c"
    if contour
    else "Jaw 20b"
    if jaw
    else "Sculpt 20"
)
obj = bpy.data.objects.new("Headset • " + stage, mesh)
bpy.context.collection.objects.link(obj)
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
uv = mesh.uv_layers.new(name="UVMap")
# Cache arrays outside Blender's loop to avoid reopening NPZ streams.
coords = data["uv"]
for loop in mesh.loops:
    u, v = coords[loop.vertex_index]
    uv.data[loop.index].uv = (u, 1 - v)
start = 0
for i, (label, count) in enumerate(meta["parts"]):
    mat = bpy.data.materials.new(label)
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    image = bpy.data.images.load(str(root / f"{i}.png"))
    image.pack()
    tex.image = image
    tex.location = (-430, 300)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    mesh.materials.append(mat)
    for j in range(start, start + count):
        mesh.polygons[j].material_index = i
        mesh.polygons[j].use_smooth = True
    start += count
mesh.normals_split_custom_set_from_vertices(blender(ns).tolist())
obj.shape_key_add(name="Basis")
dn = []
dp = data["dp"]
deltas = data["dn"]
for i, name in enumerate(meta["names"]):
    # Apply one bind-space offset across expressions to preserve lip motion.
    target, shading = (
        ((xyz + dp[i]) * 1000, normal + deltas[i])
        if preposed or mandible
        else transform((xyz if jaw else xyz + dp[i]) * 1000, normal + deltas[i], cfg)
    )
    if mandible:
        target = base * 1000 + dp[i].astype(float) * 1000
    elif jaw:
        target += dp[i].astype(float) * 1000
    dn.append(shading - ns)
    key = obj.shape_key_add(name=name, from_mix=False)
    key.data.foreach_set("co", blender(target * 0.001).astype("f").ravel())
path = str(root / "Portrait.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=path)
face = bpy.context.view_layer.objects.active.data
keys = face.shape_keys.key_blocks
if [k.name for k in keys] != ["Basis", *meta["names"]]:
    raise ValueError("Shape order")


def positions(k):
    flat = np.empty(xyz.size, "f")
    k.data.foreach_get("co", flat)
    x, y, z = flat.reshape(-1, 3).T
    return np.column_stack([x, z, -y])


points = positions(keys[0])
motion = np.array([positions(k) - points for k in list(keys)[1:]])
if jaw or preposed:
    if not np.allclose(motion, dp, atol=2e-7, rtol=0):
        raise ValueError("Expression changed on Blender round trip")
    motion = dp
np.savez(
    root / "fitted.npz",
    xyz=points,
    normal=ns.astype("f"),
    dp=motion,
    dn=deltas if preposed or mandible else np.array(dn, dtype="f"),
)
