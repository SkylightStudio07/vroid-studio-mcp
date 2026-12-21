"""Install this single file as a Blender add-on. All I/O is explicitly user-triggered."""
bl_info = {
    "name": "VRoid Garment Bridge",
    "author": "VRoid Studio MCP contributors",
    "version": (1, 5, 0),
    "blender": (4, 2, 0),
    "location": "3D View > Sidebar > VRoid",
    "category": "Import-Export",
}

import json
import base64
import hashlib
import struct
import time
import zlib
import math
import uuid
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

ENDPOINT = "http://127.0.0.1:17891/mcp"


def call(name, **args):
    body = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args))
    request = Request(ENDPOINT, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(request, timeout=100) as response:
        data = json.load(response)
    if "error" in data:
        raise ValueError(data["error"]["message"])
    result = data["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        raise ValueError(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def snapshot(target):
    desc = call("garment_export", group=target)
    path = Path(desc["path"])
    return path, json.loads(path.read_text(encoding="utf-8"))


def faces(data):
    # Unity Y-up to Blender Z-up swaps handedness.
    indices = data["triangles"]
    return [(a, c, b) for a, b, c in zip(*[iter(indices)] * 3)]


def create_mesh(collection, name, data):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, z, y) for x, y, z in data["vertices"]], [], faces(data))
    mesh.update()
    if len(data.get("uv", ())) == len(mesh.vertices):
        layer = mesh.uv_layers.new()
        for loop in mesh.loops:
            layer.data[loop.index].uv = data["uv"][loop.vertex_index]
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def remember(obj, snap):
    for key in ("source", "revision", "group", "session"):
        obj["vroid_" + key] = snap[key]


def pull(target):
    _, snap = snapshot(target)
    collection = bpy.data.collections.new("VRoid · " + target[:16])
    bpy.context.scene.collection.children.link(collection)
    obj = create_mesh(collection, "VRoid " + target[:16], snap["mesh"])
    attr = obj.data.attributes.new("vroid_vertex", "INT", "POINT")
    attr.data.foreach_set("value", list(range(len(attr.data))))
    remember(obj, snap)
    if snap.get("body"):
        body = create_mesh(collection, "Body · reference only", snap["body"])
        body["vroid_reference"] = True
        body.display_type = "WIRE"
        body.hide_select = True
        body.hide_render = True
    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


def patch(obj, snap):
    mesh = obj.data
    if obj.mode != "OBJECT" or obj.modifiers or mesh.shape_keys or obj.matrix_world != Matrix.Identity(4):
        raise ValueError("Use Object Mode, identity transforms and base vertices only")
    data = snap["mesh"]
    attr = mesh.attributes.get("vroid_vertex")
    if (not attr or attr.domain != "POINT" or attr.data_type != "INT"
            or len(mesh.vertices) != len(data["vertices"])
            or any(v.value != i for i, v in enumerate(attr.data))
            or [tuple(p.vertices) for p in mesh.polygons] != faces(data)):
        raise ValueError("Topology or vertex IDs changed. Pull again and edit positions only")
    original = data["uv"]
    if original:
        uv = mesh.uv_layers.active
        if not uv or any((uv.data[l.index].uv - Vector(original[l.vertex_index])).length > 1e-6
                         for l in mesh.loops):
            raise ValueError("UVs changed. Only vertex positions can be sent")
    indices, offsets = [], []
    for i, vert in enumerate(mesh.vertices):
        x, z, y = vert.co
        delta = Vector((x, y, z)) - Vector(data["vertices"][i])
        if not all(map(math.isfinite, delta)) or delta.length > 0.25:
            raise ValueError("Invalid or excessive movement at vertex %d" % i)
        if delta.length > 1e-7:
            indices.append(i)
            offsets.append(list(delta))
    if not indices:
        raise ValueError("No vertex changes")
    return dict(session=snap["session"], source=snap["source"], indices=indices, offsets=offsets)


def push(obj):
    target = obj["vroid_group"]
    path, current = snapshot(target)
    if any(obj.get("vroid_" + k) != current[k] for k in ("source", "revision", "group", "session")):
        raise ValueError("VRoid changed. Pull a fresh copy before editing")
    data = patch(obj, current)
    dest = path.with_name(uuid.uuid4().hex + ".json")
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, allow_nan=False)
    result = call("garment_apply", group=target, expected_revision=current["revision"], input_path=str(dest))
    obj["vroid_checkpoint"] = result["checkpoint_path"]
    _, saved = snapshot(target)
    if result["revision"] != saved["revision"] or any(
        (v.co - Vector((x, z, y))).length > 2e-6
        for v, (x, y, z) in zip(obj.data.vertices, saved["mesh"]["vertices"], strict=True)
    ):
        raise ValueError("Readback mismatch. Checkpoint: " + result["checkpoint_path"])
    remember(obj, saved)
    return result


class VROID_OT_garment(bpy.types.Operator):
    bl_idname = "vroid.garment"
    bl_label = "VRoid Garment Bridge"
    action: bpy.props.StringProperty()
    target: bpy.props.StringProperty()

    def invoke(self, context, event):
        if self.action in {"PUSH", "RESTORE", "RECONNECT"}:
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        try:
            if self.action == "PULL":
                pull(self.target)
            elif self.action == "RECONNECT":
                obj = context.active_object
                _, snap = snapshot(obj["vroid_group"])
                if snap["source"] != obj["vroid_source"] or snap["group"] != obj["vroid_group"]:
                    raise ValueError("The saved source no longer matches this garment")
                remember(obj, snap)
                self.report({"INFO"}, "Reconnected to the matching garment")
            elif self.action == "PUSH":
                result = push(context.active_object)
                self.report({"INFO"}, "Verified. Save As in VRoid. Backup: " + result["checkpoint_path"])
            elif self.action == "RESTORE":
                latest = call("garment_list")
                if latest["session"] != VROID_PT_garment.state.get("session"):
                    raise ValueError("Session changed. Refresh the layer list")
                call("garment_restore", group=self.target, expected_revision=VROID_PT_garment.revision)
                self.report({"INFO"}, "Restored in VRoid. Pull a new copy")
            state = call("garment_list")
            VROID_PT_garment.state = state
            VROID_PT_garment.revision = state["revision"]
            if context.area:
                context.area.tag_redraw()
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class VROID_PT_garment(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "VRoid"
    bl_label = "Garment Bridge"
    state = {}
    revision = -1

    def draw(self, context):
        layout = self.layout
        layout.enabled = context.mode == "OBJECT"
        layout.operator("vroid.garment", text="Refresh layers", icon="FILE_REFRESH").action = "LIST"
        if self.state.get("error"):
            layout.label(text=self.state["error"], icon="ERROR")
        for item in self.state.get("items", []):
            row = layout.row()
            row.enabled = item["editable"]
            name = item["material"].removesuffix("_01_CLOTH") + " · " + item["target"][-6:]
            op = row.operator("vroid.garment", text=name, icon="IMPORT")
            op.action, op.target = "PULL", item["target"]
        layout.separator()
        layout.label(text="Edits change VRoid's save path")
        if context.active_object and context.active_object.get("vroid_group"):
            obj = context.active_object
            if (obj.get("vroid_session") != self.state.get("session")
                    or obj.get("vroid_revision") != self.revision):
                layout.operator("vroid.garment", text="Reconnect matching layer").action = "RECONNECT"
            else:
                layout.operator("vroid.garment", text="Send edit to VRoid", icon="EXPORT").action = "PUSH"
        for target in self.state.get("stored_targets", []):
            op = layout.operator("vroid.garment", text="Restore " + target.split(":")[0] + " · " + target[-6:])
            op.action, op.target = "RESTORE", target


# Free topology uses a separate renderer and never replaces a stock mesh.
class BodySurface:
    def __init__(self, data):
        self.points = [Vector((x, z, y)) for x, y, z in data["vertices"]]
        self.faces = faces(data)
        self.tree = BVHTree.FromPolygons(self.points, self.faces, all_triangles=True)
        self.anchors = {}
        for i, (a, c, b) in enumerate(self.faces):
            for k, vertex in enumerate((a,b,c)):
                self.anchors[vertex] = (i, [int(j == k) for j in range(3)])

    def bind(self, point):
        hit, normal, face, distance = self.tree.find_nearest(point)
        if face is None or distance > 1:
            raise ValueError("Move the garment within one metre of the bind body")
        a, c, b = (self.points[i] for i in self.faces[face])
        # The body triangle order in the app is a,b,c.
        w = barycentric_transform(hit, a, b, c, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        w = [max(0.0, min(1.0, x)) for x in w]
        total = sum(w)
        if total < 1e-6:
            raise ValueError("Degenerate reference triangle")
        return face, [x / total for x in w], (point - hit).dot(normal), distance


def png_for(mat):
    """Bake a constant or direct Base Color image to an opaque, 8-bit RGBA PNG."""
    import numpy as np

    color = mat.diffuse_color if mat else (.14, .23, .45, 1)
    image = None
    if mat and mat.use_nodes and mat.node_tree:
        shader = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader:
            base = shader.inputs["Base Color"]
            color = base.default_value
            if base.is_linked:
                node = base.links[0].from_node
                if node.type != "TEX_IMAGE" or not node.image:
                    raise ValueError("Bake the Base Color graph to an image first")
                image = node.image
    if image:
        w, h = image.size
        if not w or not h or w*h > 4194304 or image.channels != 4:
            raise ValueError("Expected a loaded RGBA image up to 4 megapixels")
        pixels = np.empty(w*h*4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(h, w, 4)[::-1, :, :3]
    else:
        w = h = 4
        rgb = np.broadcast_to(np.array(color[:3]), (h, w, 3))
    rgb = np.clip(rgb, 0, 1)
    rgb = np.where(rgb <= .0031308, rgb*12.92, 1.055*np.power(rgb, 1/2.4)-.055)
    rgba = np.full((h, w, 4), 255, dtype=np.uint8)
    rgba[:, :, :3] = np.rint(rgb*255)

    def chunk(kind, value):
        return struct.pack(">I", len(value)) + kind + value + struct.pack(">I", zlib.crc32(kind + value))

    raw = b"".join(b"\0" + row.tobytes() for row in rgba)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    return base64.b64encode(png + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b"")).decode()


def xyz(v):
    return [v.x, v.z, v.y]


def outfit_data(objects, reference, surface):
    data = dict(body=reference["body"], vertices=[], normals=[], uv=[], anchors=[], bary=[], parts=[])
    report = dict(crossings=0, near_inside=0, max_gap_mm=0)
    parts = {}
    sources = []
    for obj in objects:
        if obj.mode == "EDIT":
            obj.update_from_editmode()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            ids = None
            if obj.get("fit_body"):
                if obj["fit_body"] != reference["body"]:
                    raise ValueError("Refit the garment to the current body first")
                ids = fit_ids(obj, reference, mesh)
            world = evaluated.matrix_world
            normal_matrix = world.to_3x3().inverted().transposed()
            reverse = world.to_3x3().determinant() > 0
            mesh.calc_loop_triangles()
            if not mesh.loop_triangles or len(mesh.loop_triangles) > 200000:
                raise ValueError("Select a garment with 1–200000 triangles")
            positions = [world @ v.co for v in mesh.vertices]
            triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
            cloth = BVHTree.FromPolygons(positions, triangles, all_triangles=True)
            report["crossings"] += len({i for i, _ in cloth.overlap(surface.tree)})
            bindings = {}
            corners = {}
            uv = mesh.uv_layers.active
            for tri in mesh.loop_triangles:
                mat = mesh.materials[tri.material_index] if tri.material_index < len(mesh.materials) else None
                hem = obj.get("vroid_hem", "")
                part_key = (mat, obj if hem else None)
                if part_key not in parts:
                    if len(parts) == 16:
                        raise ValueError("At most 16 materials")
                    parts[part_key] = dict(png=png_for(mat), triangles=[])
                    if hem:
                        if len(mesh.materials) != 1 or not uv or obj.modifiers:
                            raise ValueError("Keep one material, the original UV grid and no modifiers on spring panels")
                        parts[part_key]["hem"] = hem
                for loop in (reversed(tri.loops) if reverse else tri.loops):
                    vertex = mesh.loops[loop].vertex_index
                    coord = positions[vertex]
                    tex = tuple(uv.data[loop].uv) if uv else (0, 0)
                    normal = (normal_matrix @ mesh.corner_normals[loop].vector).normalized()
                    key = (vertex, tex, tuple(normal))
                    if key not in corners:
                        if vertex not in bindings:
                            face, weights, side, distance = surface.bind(coord)
                            if ids is not None:
                                face, weights = surface.anchors[ids[vertex]]
                            bindings[vertex] = (face, weights)
                            report["near_inside"] += int(side < -.0001 and distance < .03)
                            report["max_gap_mm"] = max(report["max_gap_mm"], round(distance*1000, 1))
                        face, weights = bindings[vertex]
                        index = len(data["vertices"])
                        if index >= 65000:
                            raise ValueError("Over 65000 vertices after splitting UVs and normals")
                        corners[key] = index
                        sources.append(ids[vertex] if ids is not None else -1)
                        data["vertices"].append(xyz(coord))
                        data["normals"].append(xyz(normal))
                        data["uv"].append(tex)
                        data["anchors"].append(face)
                        data["bary"].append(weights)
                    parts[part_key]["triangles"].append(corners[key])
        finally:
            evaluated.to_mesh_clear()
    data["parts"] = list(parts.values())
    if any(i >= 0 for i in sources):
        data["source_vertices"] = sources
        data["hide_covered"] = bpy.context.scene.vroid_fit.hide_skin
    return data, report


def clear_body(objects, surface, gap=.003):
    """Narrow-band, explicit edit. Leave deep and ambiguous points for manual review."""
    if any(o.mode != "OBJECT" or o.modifiers or o.data.shape_keys or o.data.users != 1 or
           o.library or o.data.library or o.get("vroid_group") for o in objects):
        raise ValueError("Use local single-user base meshes without modifiers or shape keys")
    changes = []
    for obj in objects:
        inverse = obj.matrix_world.inverted()
        for vert in obj.data.vertices:
            p = obj.matrix_world @ vert.co
            hit, normal, _, distance = surface.tree.find_nearest(p)
            side = (p - hit).dot(normal)
            if distance < .02 and -.02 < side < gap:
                changes.append((vert, inverse @ (p + (gap - side)*normal)))
    for vert, point in changes:
        vert.co = point
    for obj in objects:
        obj.data.update()
    return len(changes)


class OutfitLink:
    prefix = "outfit_"
    def __init__(self):
        self.state = call("outfit_reference")
        path = Path(self.state["path"])
        self.reference = json.loads(path.read_text(encoding="utf-8"))
        self.surface = BodySurface(self.reference)
        self.folder = path.parent
        self.objects = []
        self.last = None
        self.report = None
        self.poses = None

    def args(self):
        return dict(session=self.state["session"], expected_revision=self.state["revision"],
                    preview=self.state["preview"] or "none")

    def check(self):
        current = call(self.prefix + "status")
        if any(current[key] != self.state[key] for key in ("session", "revision", "preview", "saved")):
            raise ValueError("VRoid changed. Connect again and check the body before sending")

    def send(self, objects):
        data, report = outfit_data(objects, self.reference, self.surface)
        self.submit(data, objects)
        self.report = report
        return report

    def submit(self, data, objects):
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        if len(payload) > 24*1024*1024:
            raise ValueError("Mesh JSON exceeds 24 MiB")
        digest = hashlib.sha256(payload).hexdigest()
        if digest != self.last:
            dest = self.folder / (uuid.uuid4().hex + ".json")
            with dest.open("xb") as stream:
                stream.write(payload)
            try:
                result = call(self.prefix + "preview", **self.args(), input_path=str(dest))
            finally:
                dest.unlink(missing_ok=True)
            if result["preview"] != digest or not result["active"]:
                raise ValueError("Preview readback failed")
            self.state.update(result)
            self.last = digest
            self.poses = None
        else:
            self.check()
        self.objects = list(objects)

    def change(self, action):
        result = call(self.prefix + action, **self.args())
        self.state.update(result)
        self.last = None
        self.poses = None
        self.report = None
        return result


_link = None
_dirty = None
_message = ""
_watching = False


def redraw():
    for area in bpy.context.screen.areas if bpy.context.screen else ():
        if area.type == "VIEW_3D":
            area.tag_redraw()


def mark_dirty(scene, depsgraph):
    global _dirty
    if _watching and any(isinstance(update.id, (bpy.types.Object, bpy.types.Mesh, bpy.types.Material,
                                               bpy.types.Image, bpy.types.NodeTree)) for update in depsgraph.updates):
        _dirty = time.monotonic()


def stop_watch():
    global _watching, _dirty
    _watching = False
    _dirty = None
    if mark_dirty in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(mark_dirty)
    if bpy.app.timers.is_registered(sync_tick):
        bpy.app.timers.unregister(sync_tick)


def sync_tick():
    global _dirty, _message, _watching
    if not _watching:
        return None
    if _dirty is not None and time.monotonic() - _dirty >= .35:
        try:
            _link.send(_link.objects)
            _dirty = None
        except Exception as exc:
            _message = str(exc)
            _watching = False
            if mark_dirty in bpy.app.handlers.depsgraph_update_post:
                bpy.app.handlers.depsgraph_update_post.remove(mark_dirty)
        redraw()
    return .15 if _watching else None


@bpy.app.handlers.persistent
def reset_link(_):
    global _link, _message, _hair, _hair_message
    stop_hair()
    _hair = None
    _hair_message = ""
    stop_watch()
    _link = None
    _message = ""


def selected_meshes(context):
    objects = [o for o in context.selected_objects if o.type == "MESH" and not o.get("vroid_reference")
               and not o.get("hair_source") and not o.get("hair_locks")]
    if not objects:
        raise ValueError("Select one or more garment meshes")
    return sorted(objects, key=lambda o: o.name)


class VROID_OT_outfit(bpy.types.Operator):
    bl_idname = "vroid.outfit"
    bl_label = "Custom outfit"
    action: bpy.props.StringProperty()

    def invoke(self, context, event):
        if self.action in {"COMMIT", "REMOVE"}:
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        global _link, _watching, _message
        try:
            _message = ""
            stop_watch()
            if self.action == "STOP":
                return {"FINISHED"}
            if self.action == "PROBE":
                pose_checks(_link)
                return {"FINISHED"}
            if self.action in {"CONNECT", "BODY"}:
                _link = OutfitLink()
                if self.action == "BODY":
                    body = create_mesh(context.collection, "Body · reference only", _link.reference)
                    body["vroid_reference"] = True
                    body.display_type = "WIRE"
                    body.hide_select = True
                    body.hide_render = True
            elif self.action in {"SEND", "WATCH"}:
                _link.send(selected_meshes(context))
                if self.action == "WATCH":
                    _watching = True
                    bpy.app.handlers.depsgraph_update_post.append(mark_dirty)
                    bpy.app.timers.register(sync_tick, first_interval=.15)
            elif self.action in {"COMMIT", "REMOVE"}:
                result = _link.change(self.action.lower())
                self.report({"INFO"}, "Save As in VRoid. Backup: " + result["checkpoint_path"])
            else:
                _link.change(self.action.lower())
        except Exception as exc:
            _message = str(exc)
            self.report({"ERROR"}, _message)
            return {"CANCELLED"}
        return {"FINISHED"}


class VROID_OT_clearance(bpy.types.Operator):
    bl_idname = "vroid.clearance"
    bl_label = "Push out near body (3 mm)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            stop_watch()
            _link.check()
            count = clear_body(selected_meshes(context), _link.surface)
            _link.report = None
            self.report({"INFO"}, "%d vertices adjusted. Preview again to check intersections" % count)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class VROID_OT_hem(bpy.types.Operator):
    bl_idname = "vroid.hem"
    bl_label = "Generate spring panel"
    bl_options = {"REGISTER", "UNDO"}
    style: bpy.props.EnumProperty(items=[("skirt", "Skirt", ""), ("coat", "Coat tails", "")])
    length: bpy.props.IntProperty(name="Length (mm)", min=200, max=850, default=430)
    flare: bpy.props.IntProperty(name="Flare (mm)", min=10, max=240, default=95)
    pleat: bpy.props.IntProperty(name="Pleat depth (mm)", min=0, max=20, default=7)
    gap: bpy.props.FloatProperty(name="Front opening (degrees)", min=15, max=155, default=70)

    def invoke(self, context, event):
        if self.style == "coat":
            self.length, self.pleat = 660, 3
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if not _link or _watching or context.mode != "OBJECT":
            self.report({"ERROR"}, "Connect in Object mode and stop live sync")
            return {"CANCELLED"}
        try:
            _link.check()
            panel = make_hem(context, _link, self)
            panel.select_set(True)
            context.view_layer.objects.active = panel
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


def make_hem(context, link, opt):
    from math import sin, cos, pi
    closed = opt.style == "skirt"
    waist = pivot(link.reference, "C_Spine").y + .018
    hip = pivot(link.reference, "L_UpperLeg").y
    scale = abs(pivot(link.reference, "L_UpperLeg").x) / .077
    if waist - opt.length * .001 < .08:
        raise ValueError("Shorten this panel to clear the floor")
    columns, rows = 72, 24
    stride = columns if closed else columns + 1
    verts, polys, tex = [], [], []
    for j in range(rows + 1):
        t = j / rows
        z = waist - t * opt.length * .001
        s = min(1, (waist - z) / max(.04, waist - hip))
        border = 0 if closed else math.radians(opt.gap * .5) * (.65 + .35 * t)
        for i in range(stride):
            u = i / columns
            a = border + u * (2 * pi - 2 * border)
            pleat = opt.pleat * .001 * sin(u * 2 * pi * (18 if closed else 6)) * t
            extra = opt.flare * .001 * t**1.35 + pleat
            x = ((.139 + .036 * s) * scale + extra) * sin(a)
            y = ((.101 + .016 * s) * scale + extra) * cos(a) + .018 * (1 - s)
            verts.append((x, y, z))
        if j == 0:
            continue
        for i in range(columns):
            a, b = (j-1) * stride + i, (j-1) * stride + (i+1) % stride
            polys.append((a, b, b+stride, a+stride))
            tex.extend([(i/columns, 1-(j-1)/rows), ((i+1)/columns, 1-(j-1)/rows),
                        ((i+1)/columns, 1-t), (i/columns, 1-t)])
    name = "VRoid · " + ("Pleated skirt" if closed else "Open coat tails")
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], polys)
    uv = mesh.uv_layers.new()
    for loop, point in zip(uv.data, tex):
        loop.uv = point
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.update()
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (.024, .056, .115, 1)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj["vroid_hem"] = opt.style
    context.collection.objects.link(obj)
    return obj


class VROID_PT_outfit(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "VRoid"
    bl_label = "Custom Outfit"

    def draw(self, context):
        layout = self.layout

        def op(action, text):
            layout.operator("vroid.outfit", text=text).action = action

        if _message:
            layout.label(text=_message, icon="ERROR")
        if _watching:
            op("STOP", "Stop live sync")
        else:
            op("CONNECT", "Connect / refresh")
            if context.mode == "OBJECT":
                op("BODY", "Load body reference")
        if not _link:
            return
        if _link.state["error"]:
            layout.label(text=_link.state["error"], icon="ERROR")
        if _link.state["preview"] or _link.state["saved"]:
            layout.label(text="Commit / remove changes VRoid's save path")
        if not _watching and context.mode == "OBJECT":
            row = layout.row(align=True)
            row.operator("vroid.hem", text="Spring skirt").style = "skirt"
            row.operator("vroid.hem", text="Coat tails").style = "coat"
            layout.label(text="Select all outfit parts. Physics runs in VRM.")
            op("SEND", "Preview selected meshes")
            op("WATCH", "Live sync selected")
            layout.operator("vroid.clearance")
        if _link.report:
            r = _link.report
            layout.label(text="Body crossings: %d" % r["crossings"])
            layout.label(text="Near inside: %d · Max gap: %.1f mm" % (r["near_inside"], r["max_gap_mm"]))
        if _link.state["preview"]:
            op("CANCEL", "Discard preview")
            if context.mode == "OBJECT":
                op("COMMIT", "Replace saved outfit" if _link.state["saved"] else "Commit preview")
        elif _link.state["saved"]:
            op("REMOVE", "Remove saved outfit")


def pivot(ref, joint):
    for name in ("J_Bip_" + joint, "J_Adj_" + joint + "1", "J_Adj_" + joint):
        for bone in ref["rig"]:
            if bone["name"] == name:
                return Vector(bone["pivot"])
    raise ValueError("Unsupported body rig, missing " + joint)


def fit_field(ref, options):
    """Offsets share a normal and a distance across UV seams."""
    if "rig" not in ref:
        raise ValueError("Update the app plugin and reconnect")
    points = [Vector((x, z, y)) for x, y, z in ref["vertices"]]
    normals = {tuple(p): Vector() for p in points}
    for tri in faces(ref):
        a, b, c = (points[i] for i in tri)
        normal = (b-a).cross(c-a).normalized()
        for p, q, r in ((a,b,c), (b,c,a), (c,a,b)):
            normals[tuple(p)] += normal * (q-p).angle(r-p, 0)
    hip = pivot(ref, "L_UpperLeg").y
    waist = pivot(ref, "C_Spine").y
    chest = pivot(ref, "C_Chest").y
    neck = pivot(ref, "C_Neck")
    shoulder = abs(pivot(ref, "L_UpperArm").x)
    forearm = {}
    for side in ("L", "R"):
        elbow = pivot(ref, side+"_LowerArm")
        axis = pivot(ref, side+"_Hand") - elbow
        forearm[side] = (elbow, axis / axis.length_squared)
    ankle = pivot(ref, "L_Foot").y

    def ramp(a, b, v):
        t = max(0, min(1, (v-a)/(b-a)))
        return t*t*(3-2*t)

    def distance(p):
        leg = ramp(hip, waist, p.z)
        torso = ramp(waist, chest, p.z)
        sleeve = ramp(1.02*shoulder, 1.65*shoulder, abs(p.x)) * ramp(hip, waist, p.z)
        gap = options.legs*(1-leg) + leg*(options.waist*(1-torso) + options.torso*torso)
        return (1-sleeve)*gap + sleeve*options.arms

    def include(tri):
        p = sum((points[i] for i in tri), Vector())/3
        # Use the whole triangle at cuffs and collar to avoid alternating half-quads.
        if p.z < ankle + .04*(hip-ankle) or any(
            points[i].z + .08*(points[i].y-neck.z) > neck.y + .104*(neck.y-chest) for i in tri
        ):
            return False
        if abs(p.x) > 1.65*shoulder:
            elbow, axis = forearm["L" if p.x < 0 else "R"]
            if any((Vector(xyz(points[i])) - elbow).dot(axis) > .88 for i in tri):
                return False
        if options.cut == "TOP":
            return p.z >= waist or abs(p.x) > 1.65*shoulder
        if options.cut == "LEGS":
            return p.z < waist and abs(p.x) < 1.65*shoulder
        return True

    return points, [normals[tuple(p)].normalized() for p in points], [distance(p) for p in points], include


def topology(ref):
    return hashlib.sha256(json.dumps(ref["triangles"]).encode()).hexdigest()


def fit_ids(obj, ref, mesh=None):
    if obj.get("fit_topology") != topology(ref):
        raise ValueError("Body topology changed. Create a new fitted garment")
    if obj.modifiers or obj.data.shape_keys or obj.data.users != 1 or obj.library or obj.data.library:
        raise ValueError("Use a local single-user fitted mesh without modifiers or shape keys")
    source = (mesh or obj.data).attributes.get("fit_vertex")
    if not source or source.domain != "POINT" or source.data_type != "INT":
        raise ValueError("Missing fit_vertex attribute")
    ids = [v.value for v in source.data]
    if not ids or min(ids) < 0 or max(ids) >= len(ref["vertices"]) or len(set(ids)) != len(ids):
        raise ValueError("Fitted vertex IDs changed. Only delete faces or detach the fit")
    return ids


def make_fit(context, link, options, selection=None):
    ref = link.reference
    points, normals, gaps, include = fit_field(ref, options)
    tris = [tri for i,tri in enumerate(faces(ref)) if (i in selection if selection is not None else include(tri))]
    if not tris:
        raise ValueError("Select body faces first")
    ids = sorted({v for tri in tris for v in tri})
    remap = {v:i for i,v in enumerate(ids)}
    mesh = bpy.data.meshes.new("Fitted shell")
    mesh.from_pydata([points[i]+normals[i]*(gaps[i]*.001) for i in ids], [],
                     [tuple(remap[v] for v in tri) for tri in tris])
    mesh.update()
    for face in mesh.polygons:
        face.use_smooth = True
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        uv.data[loop.index].uv = ref["uv"][ids[loop.vertex_index]]
    mesh.attributes.new("fit_vertex", "INT", "POINT").data.foreach_set("value", ids)
    mesh.attributes.new("fit_override_mm", "FLOAT", "POINT").data.foreach_set("value", [-1.0]*len(ids))
    obj = bpy.data.objects.new("VRoid · fitted garment", mesh)
    context.collection.objects.link(obj)
    obj["fit_topology"] = topology(ref)
    obj["fit_body"] = ref["body"]
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj


def refit(obj, ref, options, mode):
    ids = fit_ids(obj, ref)
    points, normals, gaps, _ = fit_field(ref, options)
    overrides = obj.data.attributes.get("fit_override_mm")
    if not overrides:
        raise ValueError("Missing fit_override_mm")
    inverse = obj.matrix_world.inverted()
    selected = {tuple(points[ids[v.index]]) for v in obj.data.vertices if v.select}
    for v, idx, item in zip(obj.data.vertices, ids, overrides.data):
        if mode in {"SELECTED", "RESET"} and tuple(points[idx]) in selected:
            item.value = options.local_gap if mode == "SELECTED" else -1
        gap = item.value if item.value >= 0 else gaps[idx]
        v.co = inverse @ (points[idx] + normals[idx]*(gap*.001))
    obj.data.update()
    obj["fit_body"] = ref["body"]


class VROID_PG_fit(bpy.types.PropertyGroup):
    hide_skin: bpy.props.BoolProperty(name="Hide covered skin", default=False)
    cut: bpy.props.EnumProperty(name="Region", items=[
        ("SUIT", "Suit", "Neck to ankles"), ("TOP", "Top", "Above waist"),
        ("LEGS", "Leggings", "Below waist"), ("CUSTOM", "Selected body faces", "Pick on a body copy")])
    torso: bpy.props.FloatProperty(name="Torso mm", min=.5, max=30, default=4)
    arms: bpy.props.FloatProperty(name="Arms mm", min=.5, max=30, default=3)
    waist: bpy.props.FloatProperty(name="Waist mm", min=.5, max=30, default=3)
    legs: bpy.props.FloatProperty(name="Legs mm", min=.5, max=30, default=2)
    local_gap: bpy.props.FloatProperty(name="Selected mm", min=.5, max=30, default=2)


class VROID_OT_fit(bpy.types.Operator):
    bl_idname = "vroid.fit"
    bl_label = "Fit garment to body"
    bl_options = {"REGISTER", "UNDO"}
    action: bpy.props.StringProperty()

    def execute(self, context):
        stop_watch()
        obj = context.active_object
        edit = context.mode == "EDIT_MESH"
        try:
            _link.check()
            options = context.scene.vroid_fit
            ref = _link.reference
            if self.action == "PICK":
                obj = create_mesh(context.collection, "Select garment faces", ref)
                obj["vroid_reference"] = True
                obj["fit_picker"] = ref["body"]
                obj.hide_render = True
                for other in context.selected_objects:
                    other.select_set(False)
                context.view_layer.objects.active = obj
                obj.select_set(True)
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_mode(type="FACE")
                bpy.ops.mesh.select_all(action="DESELECT")
            elif self.action == "CREATE":
                selected = None
                if options.cut == "CUSTOM":
                    if not obj or obj.get("fit_picker") != ref["body"]:
                        raise ValueError("Pick faces on a fresh body copy")
                    if edit:
                        obj.update_from_editmode()
                    if [tuple(f.vertices) for f in obj.data.polygons] != faces(ref):
                        raise ValueError("Body copy topology changed")
                    selected = {f.index for f in obj.data.polygons if f.select}
                    if not selected:
                        raise ValueError("Select body faces first")
                    if edit:
                        bpy.ops.object.mode_set(mode="OBJECT")
                make_fit(context, _link, options, selected)
                if selected:
                    obj.hide_set(True)
            elif self.action == "CORRECT":
                copy, before, after = correct_fit(context, obj, ref, options)
                if copy:
                    self.report({"INFO"}, f"7 poses (all skin): {sum(before)} → {sum(after)}. Preview the copy")
                else:
                    self.report({"INFO"}, "No improvement across 7 poses. Kept original")
            elif self.action == "DETACH":
                for key in ("fit_body", "fit_topology"):
                    del obj[key]
            else:
                if edit:
                    bpy.ops.object.mode_set(mode="OBJECT")
                try:
                    refit(obj, ref, options, self.action)
                finally:
                    if edit:
                        bpy.ops.object.mode_set(mode="EDIT")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def pose_checks(link):
    """Linear blend skinning of the exact displayed mesh, evaluated offline in app bind space."""
    import numpy as np
    ref = link.reference
    result = call("outfit_probe", **link.args())
    path = Path(result["path"])
    try:
        if result["body"] != ref["body"]:
            raise ValueError("Reconnect to the current body")
        probe = json.loads(path.read_text("utf-8"))
    finally:
        path.unlink(missing_ok=True)
    cloth = probe["garment"]
    hidden = set(probe["hidden_faces"])
    cloth_faces = faces(cloth)
    report = {}
    for name, matrices, body in pose_surfaces(ref):
        vertices = deform(cloth, matrices, np.array(cloth["vertices"]))
        garment = BVHTree.FromPolygons(vertices.tolist(), cloth_faces, all_triangles=True)
        hits = garment.overlap(body)
        report[name] = {"all": len({i for i, _ in hits}),
                        "visible": len({i for i, j in hits if j not in hidden}),
                        "body_faces": sorted({j for _, j in hits if j not in hidden})}
    link.poses = report
    return report


def deform(mesh, matrices, xyz):
    import numpy as np
    points = np.zeros_like(xyz, dtype=float)
    for joints, weights in zip(np.array(mesh["joints"]).T, np.array(mesh["weights"]).T):
        m = matrices[joints]
        points += (np.einsum("nij,nj->ni", m[:,:3,:3], xyz)+m[:,:3,3])*weights[:,None]
    return points


def pose_surfaces(ref):
    import numpy as np
    rig = ref["rig"]
    body_faces = faces(ref)
    poses = {"Bind": {}}
    # Hip, knee and shoulder angles in degrees for the two sides of each stride.
    for kind, lead, trail in [("Walk", (-28, 14, 19), (20, 26, -19)),
                             ("Run", (-61, 65, 38), (30, 76, -38)),
                             ("Sit", (-90, 90, 0), (-90, 90, 0))]:
        for side in ("L", "R") if kind != "Sit" else ("L",):
            pose = {}
            for limb in ("L", "R"):
                hip, knee, shoulder = lead if side == limb else trail
                pose[limb+"_UpperLeg"] = ("X", hip)
                pose[limb+"_LowerLeg"] = ("X", knee)
                pose[limb+"_UpperArm"] = ("X", shoulder)
            poses[kind if kind == "Sit" else kind+" "+side] = pose
    poses["Arms up"] = {"L_UpperArm": ("Z", -115), "R_UpperArm": ("Z", 115)}

    for name, angles in poses.items():
        rotations = {}
        for joint, (axis, degrees) in angles.items():
            center = pivot(ref, joint)
            rotations["J_Bip_"+joint] = (Matrix.Translation(center) @ Matrix.Rotation(
                math.radians(degrees), 4, axis) @ Matrix.Translation(-center))
        if rotations.keys() - {j for bone in rig for j in bone["chain"]}:
            raise ValueError("Missing joint chain for " + name)
        matrices = []
        for bone in rig:
            m = Matrix.Identity(4)
            for joint in bone["chain"]:
                if joint in rotations:
                    m = rotations[joint] @ m
            matrices.append(m)
        matrices = np.array(matrices)
        vertices = deform(ref, matrices, np.array(ref["vertices"]))
        yield name, matrices, BVHTree.FromPolygons(vertices.tolist(), body_faces, all_triangles=True)


def correct_fit(context, obj, ref, options):
    """Search seam-consistent normal offsets, leaving the source and live preview intact."""
    import numpy as np
    if obj.mode != "OBJECT" or obj.get("fit_body") != ref["body"]:
        raise ValueError("Refit the active garment first in Object Mode")
    ids = fit_ids(obj, ref)
    points, normals, _, _ = fit_field(ref, options)
    source = np.array([points[i] for i in ids])
    directions = np.array([normals[i] for i in ids])
    world = obj.matrix_world
    original = np.array([world @ v.co for v in obj.data.vertices])
    gaps = np.sum((original-source)*directions, axis=1)*1000
    if (not obj.data.attributes.get("fit_override_mm") or not np.all(np.isfinite(gaps))
            or gaps.min() < .499 or gaps.max() > 30.001
            or np.max(np.abs(original-source-directions*gaps[:,None]*.001)) > .00001):
        raise ValueError("Use an unsculpted Body Fit garment with 0.5–30 mm clearance")
    tris = [tuple(p.vertices) for p in obj.data.polygons]
    allowed = set(faces(ref))
    if not tris or any(tuple(ids[v] for v in tri) not in allowed for tri in tris):
        raise ValueError("Fitted triangle topology changed")
    skin = {key: np.array(ref[key])[ids] for key in ("joints", "weights")}
    surfaces = list(pose_surfaces(ref))
    triangles = np.asarray(tris)

    def measure(coords):
        result = []
        for _, matrices, body in surfaces:
            vertices = deform(skin, matrices, coords[:, [0, 2, 1]])
            cloth = BVHTree.FromPolygons(vertices.tolist(), tris, all_triangles=True)
            result.append({i for i, _ in cloth.overlap(body)})
        return result

    def area(coords):
        a, b, c = coords[triangles].transpose(1, 0, 2)
        return np.cross(b-a, c-a)

    base_area = area(original)
    collisions = measure(original)
    before = best = list(map(len, collisions))
    best_coords, best_gaps = original, gaps
    _, seam = np.unique(source, axis=0, return_inverse=True)
    seam = seam.ravel()
    waist = pivot(ref, "C_Spine").y
    hips = pivot(ref, "L_UpperLeg").y
    heights = source[triangles, 2].mean(axis=1)
    regions = np.digitize(heights, [hips-.08, hips+.05, waist, pivot(ref, "C_Chest").y])
    for region in sorted(set(regions)):
        hit = [i for i in set.union(*collisions) if regions[i] == region]
        if not hit:
            continue
        active = np.isin(seam, seam[triangles[hit]])
        influence = active.astype(float)
        for strength in (.5, .25):
            neighbors = triangles[active[triangles].any(axis=1)]
            active = np.isin(seam, seam[neighbors])
            influence = np.maximum(influence, active*strength)
        start = best_gaps
        for step in (-.5, .5, -1.5, 1.5, -3, 3):
            trial = np.clip(start+step*influence, np.maximum(.5, gaps-3), np.minimum(30, gaps+3))
            if np.allclose(start, trial, atol=.0001):
                continue
            coords = (original+directions*(trial-gaps)[:,None]*.001).astype(np.float32)
            if np.any(np.sum(area(coords)*base_area, axis=1) < .25*np.sum(base_area**2, axis=1)):
                continue
            hits = measure(coords)
            counts = list(map(len, hits))
            if sum(counts) < sum(best) and all(a <= b for a, b in zip(counts, before)):
                best, best_coords, best_gaps, collisions = counts, coords, trial, hits
        if not sum(best):
            break
    if best == before:
        return None, before, before
    inverse = world.inverted()
    copy = obj.copy()
    copy.data = obj.data.copy()
    copy.name = obj.name + " · pose fit"
    overrides = copy.data.attributes["fit_override_mm"].data
    for i, vertex in enumerate(copy.data.vertices):
        if abs(best_gaps[i]-gaps[i]) > .0001:
            vertex.co = inverse @ Vector(best_coords[i])
            overrides[i].value = best_gaps[i]
    copy.data.update()
    copy["fit_crossings_before"] = before
    copy["fit_crossings_after"] = best
    context.collection.objects.link(copy)
    for other in context.selected_objects:
        other.select_set(False)
    obj.hide_set(True)
    copy.select_set(True)
    context.view_layer.objects.active = copy
    return copy, before, best


class VROID_PT_fit(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "VRoid"
    bl_label = "Body Fit"

    def draw(self, context):
        layout = self.layout
        if not _link:
            layout.operator("vroid.outfit", text="Connect to VRoid").action = "CONNECT"
            return
        options = context.scene.vroid_fit
        obj = context.active_object
        layout.prop(options, "cut")
        row = layout.row(align=True)
        row.prop(options, "torso")
        row.prop(options, "arms")
        row = layout.row(align=True)
        row.prop(options, "waist")
        row.prop(options, "legs")
        edit = context.mode == "EDIT_MESH"
        if options.cut == "CUSTOM" and context.mode == "OBJECT":
            layout.operator("vroid.fit", text="Pick faces on body copy").action = "PICK"
        if context.mode == "OBJECT" or (edit and obj and obj.get("fit_picker")):
            layout.operator("vroid.fit", text="Create fitted mesh").action = "CREATE"
        if obj and obj.get("fit_body"):
            if edit:
                layout.prop(options, "local_gap")
                row = layout.row()
                row.operator("vroid.fit", text="Set selected").action = "SELECTED"
                row.operator("vroid.fit", text="Reset selected").action = "RESET"
            elif context.mode == "OBJECT":
                layout.operator("vroid.fit", text="Refit to current body").action = "REFIT"
                layout.operator("vroid.fit", text="Correct in 7 poses on copy").action = "CORRECT"
                layout.operator("vroid.fit", text="Detach for free editing").action = "DETACH"
        layout.prop(options, "hide_skin")
        if context.mode == "OBJECT":
            layout.operator("vroid.outfit", text="Preview selected meshes").action = "SEND"
        if _link.state["active"]:
            layout.label(text="Linked vertices %d · Hidden faces %d" % (
                _link.state.get("linked_vertices", 0), _link.state.get("hidden_faces", 0)))
            layout.operator("vroid.outfit", text="Check displayed outfit in 7 poses").action = "PROBE"
        if _link.poses:
            layout.label(text="Crossings · visible / all")
            for name, counts in _link.poses.items():
                layout.label(text="%s    %d / %d" % (name, counts["visible"], counts["all"]),
                             icon="ERROR" if counts["visible"] else "CHECKMARK")


def hair_defaults(options, context):
    options.count, options.length, options.width, options.curl, options.sweep = {
        "SIDE": (6, 225, 24, 19, 0.15),
        "BACK": (24, 265, 36, 34, 0.08),
        "BANG": (12, 36, 19, 4, 0.13),
        "PONY": (15, 380, 26, 52, 0.12),
    }[options.style]


class VROID_PG_hair(bpy.types.PropertyGroup):
    style: bpy.props.EnumProperty(
        name="Pattern",
        items=[
            ("SIDE", "Temple locks", "Mirrored side locks"),
            ("BACK", "Back fan", "Layers around the crown and nape"),
            ("BANG", "Fringe", "Fringe swept across the forehead"),
            ("PONY", "Ponytail", "Bundle from a high tie"),
        ],
        update=hair_defaults,
    )
    count: bpy.props.IntProperty(name="Locks", min=2, max=48, default=6)
    segments: bpy.props.IntProperty(name="Length segments", min=8, max=40, default=26)
    sides: bpy.props.IntProperty(name="Cross-section sides", min=4, max=12, default=8)
    length: bpy.props.FloatProperty(name="Drop mm", min=20, max=950, default=225)
    width: bpy.props.FloatProperty(name="Width mm", min=3, max=70, default=24)
    curl: bpy.props.FloatProperty(name="Curl mm", min=-95, max=95, default=19)
    sweep: bpy.props.FloatProperty(name="Sweep", min=-1, max=1, default=0.15)
    seed: bpy.props.IntProperty(name="Seed", min=0, max=100000, default=7)
    color: bpy.props.FloatVectorProperty(
        name="Hair", subtype="COLOR", size=3, min=0, max=1, default=(0.23, 0.078, 0.044)
    )


def lock_material(rgb):
    import numpy as np

    m = bpy.data.materials.new("VRoid · satin strands")
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    shader = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.48
    size = 256
    image = bpy.data.images.new("Strand shading", size, size, alpha=True, float_buffer=True)
    v, u = np.indices((size, size)) / size
    band = np.exp(-(((v - 0.69 - 0.012 * np.cos(u * math.tau * 8)) / 0.034) ** 2))
    streak = 0.038 * np.cos(u * math.tau * 24) + 0.022 * np.sin(u * math.tau * 37)
    light = 0.75 + 0.22 * np.sin(v * math.pi) - 0.25 * np.cos(u * math.tau) ** 8 + streak
    pixels = np.ones((size, size, 4), dtype=np.float32)
    pixels[:, :, :3] = np.clip(
        np.array(rgb) * light[:, :, None] + (0.22 * np.array(rgb) + 0.064) * band[:, :, None], 0, 1
    )
    image.pixels.foreach_set(pixels.ravel())
    image.update()
    image.pack()
    node = m.node_tree.nodes.new("ShaderNodeTexImage")
    node.location = (-310, 290)
    node.image = image
    m.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    return m


def generate_locks(context, link):
    from random import Random
    from math import sin, cos, pi

    opt = context.scene.vroid_hair
    rng = Random(opt.seed)
    scalp = link.layers[link.reference["scalp"]]["vertices"]
    rx = max(abs(v[0]) for v in scalp)
    top = max(v[1] for v in scalp)
    forward = max(v[2] for v in scalp)
    back = -min(v[2] for v in scalp)
    points, faces_out, coords = [], [], []
    steps, sides = opt.segments, opt.sides
    for i in range(opt.count):
        side = 1 if i % 2 else -1
        f = (i + 0.5) / opt.count
        phase = rng.uniform(-0.45, 0.45)
        spread = (i // 2 + 0.5) / math.ceil(opt.count / 2)
        depth = rng.uniform(-0.004, 0.006)
        length = 0.001 * opt.length * rng.uniform(0.87, 1.07)
        width = 0.0005 * opt.width * rng.uniform(0.86, 1.07)

        def center(t):
            curl = opt.curl * 0.001 * t**2 * sin(2 * pi * t + 0.92 + phase)
            if opt.style == "PONY":
                a = f * 2 * pi + t * opt.sweep
                radius = 0.008 + 0.051 * sin(pi * t * 0.92)
                return Vector(
                    (
                        radius * sin(a) + curl,
                        -0.60 * back - 0.102 * sin(t * pi * 0.75) + radius * 0.53 * cos(a),
                        top * 0.81 - length * t * t + 0.041 * sin(t * pi),
                    )
                )
            front = opt.style == "BANG"
            angle = (
                (f - 0.5) * 1.65
                if front
                else 1.17 + f * (2 * pi - 2.34)
                if opt.style == "BACK"
                else side * (0.73 + 0.58 * spread)
            )
            angle += opt.sweep * 0.57 * t + phase * 0.05
            k = min(1, t / 0.53)
            polar = 0.10 + 1.47 * k
            r = sin(polar)
            extra = (0.021 + depth + (0.004 if opt.style == "SIDE" else 0)) * r
            x = (rx * r + extra) * sin(angle)
            y = ((forward if cos(angle) > 0 else back) * r + extra) * cos(angle)
            z = top + 0.012 - (top * 0.46) * (1 - cos(polar))
            tail = max(0, (t - 0.53) / 0.47)
            z -= length * tail
            if front:
                y += 0.012 * tail
            elif opt.style == "BACK":
                drape = min(1, length * tail / 0.228)
                drape = drape * drape * (3 - 2 * drape)
                y -= (0.045 + 0.102 * max(0, cos(angle) + 0.60)) * drape
                x *= 1 + 0.18 * tail
                x += 0.001 * opt.curl * tail * sin(1.5 * pi * tail + 4 * f + phase)
            else:
                x += side * (0.012 * sin(pi * tail) - 0.017 * tail)
                y += (0.042 + 0.044 * spread) * tail**1.5
            return Vector((x + curl * sin(angle), y + curl * cos(angle), z))

        base = len(points)
        path = [center(j / steps) for j in range(steps + 1)]
        previous = None
        for j, p in enumerate(path):
            t = j / steps
            tangent = (path[min(steps, j + 1)] - path[max(0, j - 1)]).normalized()
            if previous is None:
                previous = Vector((p.y, -p.x, 0)).normalized()
            w = (previous - tangent * previous.dot(tangent)).normalized()
            if w.length_squared < 0.5:
                w = tangent.orthogonal().normalized()
            previous = w
            b = tangent.cross(w)
            radius = width * (0.09 + 0.91 * min(1, 0.27 + 3 * t)) * max(0.018, 1 - t**3.5)
            for k in range(sides + 1):
                angle = k * 2 * pi / sides
                points.append(p + radius * (w * cos(angle) + 0.32 * b * sin(angle)))
                coords.append((k / sides, 1 - t))
                if j and k:
                    a = base + (j - 1) * (sides + 1) + k - 1
                    faces_out.append((a, a + 1, a + sides + 2, a + sides + 1))
    mesh = bpy.data.meshes.new("Tapered locks")
    mesh.from_pydata(points, [], faces_out)
    mesh.update()
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        uv.data[loop.index].uv = coords[loop.vertex_index]
    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.materials.append(lock_material(opt.color))
    obj = bpy.data.objects.new("Locks · " + opt.style, mesh)
    context.collection.objects.link(obj)
    obj["hair_locks"] = link.reference["scalp"]
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    context.view_layer.update()
    return obj


def locks_data(objects):
    coords, vertices, indices = [], [], []
    png = None
    dg = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        evaluated = obj.evaluated_get(dg)
        mesh = evaluated.to_mesh()
        try:
            if len(mesh.materials) != 1 or not mesh.uv_layers.active:
                raise ValueError("Generated locks need one material and active UVs")
            texture = png_for(mesh.materials[0])
            if png and texture != png:
                raise ValueError("Use the same strand texture for all generated locks")
            png = texture
            mesh.calc_loop_triangles()
            world = evaluated.matrix_world
            reverse = world.to_3x3().determinant() > 0
            corners = {}
            for tri in mesh.loop_triangles:
                for corner in reversed(tri.loops) if reverse else tri.loops:
                    v = mesh.loops[corner].vertex_index
                    uv = tuple(mesh.uv_layers.active.data[corner].uv)
                    if (v, uv) not in corners:
                        if len(vertices) >= 60000:
                            raise ValueError("Generated locks exceed 60,000 split vertices")
                        corners[v, uv] = len(vertices)
                        vertices.append(xyz(world @ mesh.vertices[v].co))
                        coords.append(uv)
                    indices.append(corners[v, uv])
        finally:
            evaluated.to_mesh_clear()
    return dict(vertices=vertices, uv=coords, triangles=indices, png=png)


class HairLink(OutfitLink):
    prefix = "hair_mesh_"

    def __init__(self):
        self.state = call("hair_mesh_reference")
        path = Path(self.state["path"])
        self.folder = path.parent
        self.reference = json.loads(path.read_text(encoding="utf-8"))
        self.layers = {x["id"]: x for x in self.reference["layers"]}
        self.current = self.reference["current"] or {"edits": [], "scalp": self.reference["scalp"]}
        self.last = None
        self.objects = []

    def positions(self, layer):
        points = [Vector(p) for p in layer["vertices"]]
        for edit in self.current["edits"]:
            if edit["source"] == layer["id"]:
                for idx, delta in zip(edit["indices"], edit["offsets"]):
                    points[idx] += Vector(delta)
        return points

    def pull(self, context):
        collection = bpy.data.collections.new("Hair · " + self.state["session"][:6])
        context.scene.collection.children.link(collection)
        face = create_mesh(collection, "Face · reference", self.reference["face"])
        face["vroid_reference"] = True
        face.hide_select = True
        face.hide_render = True
        face.display_type = "WIRE"
        for layer in self.layers.values():
            data = dict(layer, vertices=self.positions(layer))
            obj = create_mesh(collection, layer["name"], data)
            obj["hair_source"] = layer["id"]
            obj["hair_scalp"] = self.reference["scalp"]
            mesh = obj.data
            mesh.attributes.new("vroid_vertex", "INT", "POINT").data.foreach_set(
                "value", list(range(len(mesh.vertices)))
            )
            for f in mesh.polygons:
                f.use_smooth = True
        if self.current.get("vertices"):
            obj = create_mesh(collection, "Locks · saved", self.current)
            obj["hair_locks"] = self.reference["scalp"]
            material = bpy.data.materials.new("VRoid · saved locks")
            material.use_nodes = True
            nodes = material.node_tree.nodes
            shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
            node = nodes.new("ShaderNodeTexImage")
            path = self.folder / (uuid.uuid4().hex + ".png")
            with path.open("xb") as stream:
                stream.write(base64.b64decode(self.current["png"]))
            try:
                node.image = bpy.data.images.load(str(path))
                node.image.pack()
            finally:
                path.unlink(missing_ok=True)
            material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
            obj.data.materials.append(material)
            for f in obj.data.polygons:
                f.use_smooth = True
        context.view_layer.update()
        return collection

    def send(self, objects):
        if not objects:
            raise ValueError("Select native strands or generated locks")
        data = dict(self.current)
        edits = {x["source"]: x for x in data["edits"]}
        seen = set()
        generated = []
        for obj in objects:
            if obj.mode == "EDIT":
                obj.update_from_editmode()
            if obj.get("hair_locks") == self.reference["scalp"]:
                generated.append(obj)
                continue
            key = obj.get("hair_source")
            if key not in self.layers or obj.get("hair_scalp") != self.reference["scalp"] or key in seen:
                raise ValueError("Stale, duplicate or unlinked strand. Pull a fresh copy")
            seen.add(key)
            layer = self.layers[key]
            if obj.modifiers or obj.data.shape_keys:
                raise ValueError("Native hair edits must preserve vertex IDs, UVs and topology")
            mesh = obj.data
            attr = mesh.attributes.get("vroid_vertex")
            if (
                not attr
                or len(mesh.vertices) != len(layer["vertices"])
                or any(v.value != i for i, v in enumerate(attr.data))
                or [tuple(f.vertices) for f in mesh.polygons] != faces(layer)
            ):
                raise ValueError("Native hair topology or IDs changed")
            uv = mesh.uv_layers.active
            if not uv or any(
                (loopuv.uv - Vector(layer["uv"][l.vertex_index])).length > 1e-5
                for l, loopuv in zip(mesh.loops, uv.data)
            ):
                raise ValueError("Native hair UVs changed")
            indices, offsets = [], []
            for v in mesh.vertices:
                d = Vector(xyz(obj.matrix_world @ v.co)) - Vector(layer["vertices"][v.index])
                if d.length > 0.25:
                    raise ValueError("Move each native vertex by at most 250 mm")
                if d.length > 1e-7:
                    indices.append(v.index)
                    offsets.append(list(d))
            edits.pop(key, None)
            if indices:
                edits[key] = dict(source=key, indices=indices, offsets=offsets)
        data["edits"] = [edits[k] for k in sorted(edits)]
        if generated:
            data.update(locks_data(generated))
        if not data["edits"] and not data.get("vertices"):
            if self.state["saved"]:
                raise ValueError("Use Remove saved hair edits to clear the final edit")
            if self.state["preview"]:
                self.change("cancel")
            self.objects = list(objects)
        else:
            self.submit(data, objects)
        self.current = data

    def change(self, action):
        result = super().change(action)
        if action in {"cancel", "remove"}:
            self.__init__()
        return result

    def mirror(self, obj):
        mesh = obj.data
        if obj.mode != "OBJECT" or mesh.users != 1 or mesh.shape_keys or not obj.hide_select:
            raise ValueError("Mirror is in use. Stop following and create a new mirror")
        points, polys = [], []
        for layer in [*self.layers.values(), self.current]:
            if not layer.get("vertices"):
                continue
            start = len(points)
            coords = self.positions(layer) if "id" in layer else layer["vertices"]
            points.extend((x, z, y) for x, y, z in coords)
            polys.extend(tuple(start + i for i in tri) for tri in faces(layer))
        mesh.clear_geometry()
        mesh.from_pydata(points, [], polys)
        mesh.update()


_hair = None
_hair_message = ""
_hair_mode = None
_hair_dirty = None
_mirror = None


def hair_dirty(scene, depsgraph):
    global _hair_dirty
    if _hair_mode == "WATCH" and any(
        isinstance(
            u.id, (bpy.types.Object, bpy.types.Mesh, bpy.types.Material, bpy.types.Image, bpy.types.NodeTree)
        )
        for u in depsgraph.updates
    ):
        _hair_dirty = time.monotonic()


def stop_hair():
    global _hair_mode, _hair_dirty
    _hair_mode = None
    _hair_dirty = None
    if hair_dirty in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(hair_dirty)
    if bpy.app.timers.is_registered(hair_tick):
        bpy.app.timers.unregister(hair_tick)


def hair_tick():
    global _hair, _hair_dirty, _hair_message, _hair_mode
    if not _hair_mode:
        return None
    try:
        if _hair_mode == "FOLLOW":
            state = call("hair_mesh_status")
            if any(_hair.state[k] != state[k] for k in ("session", "revision", "preview", "saved")):
                _hair = HairLink()
                _hair.mirror(_mirror)
                redraw()
            return 0.65
        if _hair_dirty is not None and time.monotonic() - _hair_dirty >= 0.35:
            _hair.send(_hair.objects)
            _hair_dirty = None
            redraw()
        return 0.15
    except Exception as exc:
        _hair_message = str(exc)
        _hair_mode = None
        if hair_dirty in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.remove(hair_dirty)
        redraw()
        return None


class VROID_OT_hair_mesh(bpy.types.Operator):
    bl_idname = "vroid.hair_mesh"
    bl_label = "Hair mesh bridge"
    action: bpy.props.StringProperty()

    def invoke(self, context, event):
        if self.action in {"COMMIT", "REMOVE"}:
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        global _hair, _hair_mode, _hair_message, _mirror
        stop_hair()
        _hair_message = ""
        try:
            if self.action == "STOP":
                return {"FINISHED"}
            if self.action in {"CONNECT", "PULL", "FOLLOW"}:
                _hair = HairLink()
                if self.action == "PULL":
                    _hair.pull(context)
                elif self.action == "FOLLOW":
                    _mirror = bpy.data.objects.new("VRoid · live mirror", bpy.data.meshes.new("Mirror"))
                    context.collection.objects.link(_mirror)
                    _mirror["vroid_reference"] = True
                    _mirror.hide_select = True
                    _mirror.hide_render = True
                    _hair.mirror(_mirror)
                    _hair_mode = "FOLLOW"
                    bpy.app.timers.register(hair_tick, first_interval=0.65)
            elif self.action == "GENERATE":
                _hair.check()
                generate_locks(context, _hair)
            elif self.action in {"WATCH", "SEND"}:
                objects = [o for o in context.selected_objects if o.get("hair_source") or o.get("hair_locks")]
                _hair.send(sorted(objects, key=lambda o: o.name))
                if self.action == "WATCH":
                    _hair_mode = "WATCH"
                    bpy.app.handlers.depsgraph_update_post.append(hair_dirty)
                    bpy.app.timers.register(hair_tick, first_interval=0.15)
            elif self.action in {"CANCEL", "COMMIT", "REMOVE"}:
                result = _hair.change(self.action.lower())
                if "checkpoint_path" in result:
                    self.report({"INFO"}, "Save As in VRoid. Backup: " + result["checkpoint_path"])
        except Exception as exc:
            _hair_message = str(exc)
            self.report({"ERROR"}, _hair_message)
            return {"CANCELLED"}
        return {"FINISHED"}


class VROID_PT_hair_mesh(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "VRoid"
    bl_label = "Hair Mesh"

    def draw(self, context):
        layout = self.layout

        def op(action, label):
            layout.operator("vroid.hair_mesh", text=label).action = action

        if _hair_message:
            layout.label(text=_hair_message, icon="ERROR")
        if _hair_mode:
            op("STOP", "Stop following" if _hair_mode == "FOLLOW" else "Stop live sync")
        elif context.mode == "OBJECT":
            op("CONNECT", "Connect / refresh")
            op("PULL", "Pull editable hair")
            op("FOLLOW", "Follow VRoid in new mirror")
        if not _hair or _hair_mode == "FOLLOW":
            return
        state = _hair.state
        if state["error"]:
            layout.label(text=state["error"], icon="ERROR")
        layout.label(
            text="Edits %d · Generated vertices %d" % (state["edited_layers"], state["generated_vertices"])
        )
        if context.mode == "OBJECT" and not _hair_mode:
            box = layout.box()
            options = context.scene.vroid_hair
            for key in (
                "style",
                "count",
                "length",
                "width",
                "curl",
                "sweep",
                "seed",
                "color",
                "segments",
                "sides",
            ):
                box.prop(options, key)
            box.label(text="Triangles: %d" % (2 * options.count * options.segments * options.sides))
            box.operator("vroid.hair_mesh", text="Generate locks").action = "GENERATE"
            layout.label(text="Send all generated locks together")
            op("SEND", "Preview selected hair")
            op("WATCH", "Live sync selected hair")
        if state["preview"] or state["saved"]:
            layout.label(text="Commit / remove changes save path")
        if state["preview"]:
            op("CANCEL", "Discard hair preview")
            if context.mode == "OBJECT":
                op("COMMIT", "Commit hair preview")
        elif state["saved"] and not _hair_mode:
            op("REMOVE", "Remove saved hair edits")


def register():
    bpy.utils.register_class(VROID_OT_hem)
    bpy.utils.register_class(VROID_PG_hair)
    bpy.types.Scene.vroid_hair = bpy.props.PointerProperty(type=VROID_PG_hair)
    bpy.utils.register_class(VROID_OT_hair_mesh)
    bpy.utils.register_class(VROID_PT_hair_mesh)
    bpy.utils.register_class(VROID_PG_fit)
    bpy.types.Scene.vroid_fit = bpy.props.PointerProperty(type=VROID_PG_fit)
    bpy.utils.register_class(VROID_OT_fit)
    bpy.utils.register_class(VROID_PT_fit)
    bpy.utils.register_class(VROID_OT_outfit)
    bpy.utils.register_class(VROID_OT_clearance)
    bpy.utils.register_class(VROID_PT_outfit)
    bpy.app.handlers.load_pre.append(reset_link)
    bpy.utils.register_class(VROID_OT_garment)
    bpy.utils.register_class(VROID_PT_garment)


def unregister():
    reset_link(None)
    bpy.utils.unregister_class(VROID_OT_hem)
    bpy.utils.unregister_class(VROID_PT_hair_mesh)
    bpy.utils.unregister_class(VROID_OT_hair_mesh)
    del bpy.types.Scene.vroid_hair
    bpy.utils.unregister_class(VROID_PG_hair)
    bpy.utils.unregister_class(VROID_PT_fit)
    bpy.utils.unregister_class(VROID_OT_fit)
    del bpy.types.Scene.vroid_fit
    bpy.utils.unregister_class(VROID_PG_fit)
    bpy.app.handlers.load_pre.remove(reset_link)
    bpy.utils.unregister_class(VROID_PT_outfit)
    bpy.utils.unregister_class(VROID_OT_clearance)
    bpy.utils.unregister_class(VROID_OT_outfit)
    bpy.utils.unregister_class(VROID_PT_garment)
    bpy.utils.unregister_class(VROID_OT_garment)


if __name__ == "__main__":
    register()
