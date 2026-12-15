"""Export opaque Blender additions with optional VRM springs against a native hair_body_probe."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np


def spring_chain(rig):
    settings = json.loads(rig['bridge_spring'])
    bones = list(rig.data.bones)
    if (not bones or any(not b.use_deform for b in bones)
            or any(b.parent != a or not b.use_connect for a, b in zip(bones, bones[1:]))):
        raise ValueError(f'{rig.name}: expected one connected chain in parent order')
    points = []
    for point in [bone.head_local for bone in bones] + [bones[-1].tail_local]:
        x, y, z = rig.matrix_world @ point
        points.append((x, z, -y))
    return dict(settings, name=rig.name, bones=[b.name for b in bones] + [bones[-1].name + '_end'],
                points=np.round(points, 9).tolist(), parts={})


def spring_weights(obj, chain):
    names = chain['bones'][:-1]
    if chain.get('blend_parent'):
        names.insert(0, chain['parent'])
    body = {g.index: [0.] * len(obj.data.vertices) for g in obj.vertex_groups
            if g.name.startswith('J_Bip_') and g.name not in names}
    coords = []
    for vertex in obj.data.vertices:
        weights = sorted((names.index(obj.vertex_groups[g.group].name), g.weight) for g in vertex.groups
                         if g.weight > 0 and obj.vertex_groups[g.group].name in names)
        total = sum(w for i, w in weights)
        extras = [g for g in vertex.groups if g.group in body and g.weight > 0]
        if (not weights or abs(total + sum(g.weight for g in extras) - 1) > 1e-5
                or len(weights) + len(extras) > 4 or weights[-1][0] - weights[0][0] > 1):
            raise ValueError(f'{obj.name} vertex {vertex.index}: invalid spring or body weights')
        for g in extras:
            body[g.group][vertex.index] = round(g.weight, 7)
        coords.append(round(sum(i * w for i, w in weights) / total, 7))
    return coords, {obj.vertex_groups[i].name: values for i, values in body.items() if any(values)}


def export(probe_path, output):
    renderers = json.loads(Path(probe_path).read_bytes())['renderers']
    face = next(r for r in renderers if r['name'] == 'Face')
    count = len(face['world_vertices'])
    topology = hashlib.sha256(struct.pack('<i', count))
    topology.update(np.array(face['uv'], dtype='<f4').tobytes())
    topology.update(struct.pack('<i', len(face['submeshes'])))
    for sub in face['submeshes']:
        topology.update(struct.pack('<i', len(sub['triangles'])))
        topology.update(np.array(sub['triangles'], dtype='<i4').tobytes())
    parts, chains = [], {}
    for obj in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if obj.type != 'MESH' or obj.hide_render or not obj.get('bridge_bone'):
            continue
        mesh = obj.data
        if len(mesh.materials) != 1 or mesh.shape_keys:
            raise ValueError(f'{obj.name}: use one material and no shape keys')
        if obj.modifiers:
            mod = obj.modifiers[0]
            if (len(obj.modifiers) != 1 or mod.type != 'ARMATURE' or not mod.object
                    or not mod.object.get('bridge_spring')
                    or not mod.use_vertex_groups or mod.use_bone_envelopes or mod.vertex_group
                    or mod.use_deform_preserve_volume):
                raise ValueError(f'{obj.name}: apply modifiers except a linear bridge_spring armature')
            rig = mod.object
            if rig.name not in chains:
                chains[rig.name] = spring_chain(rig)
            chain = chains[rig.name]
            parent = chain.get('parent', 'J_Bip_C_Head')
            if parent not in ('J_Bip_C_Head', 'J_Bip_C_UpperChest', 'J_Bip_C_Hips') or parent != obj['bridge_bone']:
                raise ValueError(f'{obj.name}: spring parent must match the head, upper chest or hips binding')
            if chain.get('blend_parent') and 'parent' not in chain:
                raise ValueError(f'{rig.name}: set parent explicitly for blended roots')
            weights, body = spring_weights(obj, chain)
        images = [n.image for n in mesh.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE']
        if len(images) != 1 or not images[0].packed_file:
            raise ValueError(f'{obj.name}: expected one packed RGBA PNG')
        texture = images[0].packed_file.data
        if texture[:8] != b'\x89PNG\r\n\x1a\n' or texture[24:26] != b'\x08\x06':
            raise ValueError(f'{obj.name}: expected 8-bit RGBA PNG')
        uv = mesh.uv_layers['BridgeUV'].data
        mesh.calc_loop_triangles()
        ids, points, mapped, indices = {}, [], [], []
        for tri in mesh.loop_triangles:
            for loop in tri.loops:
                i = mesh.loops[loop].vertex_index
                pair = tuple(uv[loop].uv)
                key = (i, pair)
                if key not in ids:
                    ids[key] = len(points)
                    x, y, z = obj.matrix_world @ mesh.vertices[i].co
                    points.append((x, z, -y))
                    mapped.append(pair)
                indices.append(ids[key])
        if obj.modifiers:
            chain['parts'][obj.name] = [weights[i] for i, pair in ids]
            if body:
                chain.setdefault('body_weights', {})[obj.name] = {
                    name: [values[i] for i, pair in ids] for name, values in body.items()}
        parts.append(dict(name=obj.name, bone_name=obj['bridge_bone'], base_world=np.round(points, 9).tolist(),
                          uv=np.round(mapped, 8).tolist(), triangles=indices,
                          outline_rgb=list(obj.get('outline_rgb', (0, 0, 0))),
                          outline_width_m=obj.get('outline_width_m', 0),
                          rgba_png=base64.b64encode(texture).decode('ascii')))
    vertices = sum(len(p['base_world']) for p in parts)
    if not 1 <= len(parts) <= 64 or vertices > 60000:
        raise ValueError(f'Invalid addition count or vertex budget: {len(parts)} parts, {vertices} vertices')
    package = dict(schema='vroid-face-bridge/1', accessories_only=True, vertex_count=count,
                   topology_sha256=topology.hexdigest(), reference_rest_world=face['world_vertices'], additions=parts)
    if chains:
        package['export_springs'] = list(chains.values())
    data = json.dumps(package, separators=(',', ':'), allow_nan=False).encode()
    if len(data) > 32 * 1024 * 1024:
        raise ValueError('Package exceeds 32 MiB')
    Path(output).write_bytes(data)
    print(json.dumps(dict(parts=len(parts), vertices=vertices, sha256=hashlib.sha256(data).hexdigest())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blend', required=True)
    parser.add_argument('--probe', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()), load_ui=False, use_scripts=False)
    export(args.probe, args.output)
