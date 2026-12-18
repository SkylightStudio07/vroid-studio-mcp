"""Install this single file as a Blender add-on. All I/O is explicitly user-triggered."""
bl_info = {
    "name": "VRoid Garment Bridge",
    "author": "VRoid Studio MCP contributors",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D View > Sidebar > VRoid",
    "category": "Import-Export",
}

import json
import math
import uuid
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener

import bpy
from mathutils import Matrix, Vector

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
    if len(data["uv"]) == len(mesh.vertices):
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


def register():
    bpy.utils.register_class(VROID_OT_garment)
    bpy.utils.register_class(VROID_PT_garment)


def unregister():
    bpy.utils.unregister_class(VROID_PT_garment)
    bpy.utils.unregister_class(VROID_OT_garment)


if __name__ == "__main__":
    register()
