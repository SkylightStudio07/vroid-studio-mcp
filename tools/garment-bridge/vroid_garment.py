"""Install this single file as a Blender add-on. All I/O is explicitly user-triggered."""
bl_info = {
    "name": "VRoid Garment Bridge",
    "author": "VRoid Studio MCP contributors",
    "version": (1, 1, 0),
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
    for obj in objects:
        if obj.mode == "EDIT":
            obj.update_from_editmode()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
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
                if mat not in parts:
                    if len(parts) == 16:
                        raise ValueError("At most 16 materials")
                    parts[mat] = dict(png=png_for(mat), triangles=[])
                for loop in (reversed(tri.loops) if reverse else tri.loops):
                    vertex = mesh.loops[loop].vertex_index
                    coord = positions[vertex]
                    tex = tuple(uv.data[loop].uv) if uv else (0, 0)
                    normal = (normal_matrix @ mesh.corner_normals[loop].vector).normalized()
                    key = (vertex, tex, tuple(normal))
                    if key not in corners:
                        if vertex not in bindings:
                            face, weights, side, distance = surface.bind(coord)
                            bindings[vertex] = (face, weights)
                            report["near_inside"] += int(side < -.0001 and distance < .03)
                            report["max_gap_mm"] = max(report["max_gap_mm"], round(distance*1000, 1))
                        face, weights = bindings[vertex]
                        index = len(data["vertices"])
                        if index >= 65000:
                            raise ValueError("Over 65000 vertices after splitting UVs and normals")
                        corners[key] = index
                        data["vertices"].append(xyz(coord))
                        data["normals"].append(xyz(normal))
                        data["uv"].append(tex)
                        data["anchors"].append(face)
                        data["bary"].append(weights)
                    parts[mat]["triangles"].append(corners[key])
        finally:
            evaluated.to_mesh_clear()
    data["parts"] = list(parts.values())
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
    def __init__(self):
        self.state = call("outfit_reference")
        path = Path(self.state["path"])
        self.reference = json.loads(path.read_text(encoding="utf-8"))
        self.surface = BodySurface(self.reference)
        self.folder = path.parent
        self.objects = []
        self.last = None
        self.report = None

    def args(self):
        return dict(session=self.state["session"], expected_revision=self.state["revision"],
                    preview=self.state["preview"] or "none")

    def check(self):
        current = call("outfit_status")
        if any(current[key] != self.state[key] for key in ("session", "revision", "preview", "saved")):
            raise ValueError("VRoid changed. Connect again and check the body before sending")

    def send(self, objects):
        data, report = outfit_data(objects, self.reference, self.surface)
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        if len(payload) > 24*1024*1024:
            raise ValueError("Outfit JSON exceeds 24 MiB")
        digest = hashlib.sha256(payload).hexdigest()
        if digest != self.last:
            dest = self.folder / (uuid.uuid4().hex + ".json")
            with dest.open("xb") as stream:
                stream.write(payload)
            try:
                result = call("outfit_preview", **self.args(), input_path=str(dest))
            finally:
                dest.unlink(missing_ok=True)
            if result["preview"] != digest or not result["active"]:
                raise ValueError("Preview readback failed")
            self.state.update(result)
            self.last = digest
        else:
            self.check()
        self.report = report
        self.objects = list(objects)
        return report

    def change(self, action):
        result = call("outfit_" + action, **self.args())
        self.state.update(result)
        self.last = None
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
    global _link, _message
    stop_watch()
    _link = None
    _message = ""


def selected_meshes(context):
    objects = [o for o in context.selected_objects if o.type == "MESH" and not o.get("vroid_reference")]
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


def register():
    bpy.utils.register_class(VROID_OT_outfit)
    bpy.utils.register_class(VROID_OT_clearance)
    bpy.utils.register_class(VROID_PT_outfit)
    bpy.app.handlers.load_pre.append(reset_link)
    bpy.utils.register_class(VROID_OT_garment)
    bpy.utils.register_class(VROID_PT_garment)


def unregister():
    reset_link(None)
    bpy.app.handlers.load_pre.remove(reset_link)
    bpy.utils.unregister_class(VROID_PT_outfit)
    bpy.utils.unregister_class(VROID_OT_clearance)
    bpy.utils.unregister_class(VROID_OT_outfit)
    bpy.utils.unregister_class(VROID_PT_garment)
    bpy.utils.unregister_class(VROID_OT_garment)


if __name__ == "__main__":
    register()
