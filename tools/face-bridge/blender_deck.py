"""Blender background pass for headset_deck.py."""

import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np


def to_blender(x):
    return x[:, [0, 2, 1]] * [1, -1, 1]


def build(folder, output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = json.loads((folder / 'rig.json').read_text(encoding='utf8'))
    atlas = bpy.data.images.load(str(folder / 'Hair.png'))
    atlas.pack()
    atlas.filepath = '//Hair.png'
    scene = bpy.context.scene
    controls = bpy.data.collections.new('VRM bind guides')
    scene.collection.children.link(controls)
    controls.hide_viewport = True
    for name, path in rig['guides'].items():
        curve = bpy.data.curves.new(name, 'CURVE')
        curve.dimensions = '3D'
        spline = curve.splines.new('POLY')
        spline.points.add(len(path) - 1)
        for point, xyz in zip(spline.points, to_blender(np.array(path))):
            point.co = (*xyz, 1)
        controls.objects.link(bpy.data.objects.new(name, curve))
    for i, group in enumerate(rig['groups']):
        name = group['name']
        with np.load(folder / f'{i}.npz') as data:
            x, faces = data['x'], data['faces']
            uv, joints, weights = data['uv'], data['joints'], data['weights']
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(to_blender(x).tolist(), [], faces.tolist())
            if mesh.validate():
                raise ValueError('Invalid input geometry ' + name)
            bm = bmesh.new()
            bm.from_mesh(mesh)
            if not all(e.is_manifold for e in bm.edges):
                raise ValueError('Open strand ' + name)
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            if bm.calc_volume(signed=True) <= 0:
                raise ValueError('Inverted strand ' + name)
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(name, mesh)
            scene.collection.objects.link(obj)
            obj['HairDeck'] = json.dumps(group['locks'])
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            texture = nodes.new('ShaderNodeTexImage')
            texture.image = atlas
            texture.location = (-350, 300)
            mat.node_tree.links.new(texture.outputs[0], nodes.get('Principled BSDF').inputs['Base Color'])
            mesh.materials.append(mat)
            groups = {j: obj.vertex_groups.new(name=rig['names'][j]) for j in np.unique(joints)}
            for v, (slots, values) in enumerate(zip(joints, weights)):
                for slot, value in zip(slots, values):
                    if value > 0:
                        groups[slot].add([v], float(value), 'ADD')
            uvs = mesh.uv_layers.new()
            for loop in mesh.loops:
                u, v = uv[loop.vertex_index]
                uvs.data[loop.index].uv = (u, 1 - v)
            if 'flow' in data:
                shade = mesh.uv_layers.new(name='Cavity and arc')
                flow = data['flow']
                for loop in mesh.loops:
                    u, v = flow[loop.vertex_index]
                    shade.data[loop.index].uv = (u, 1 - v)
                mesh.uv_layers.active_index = 0
            else:
                colors = mesh.color_attributes.new(name='HairDeck', type='FLOAT_COLOR', domain='POINT')
                colors.data.foreach_set('color_srgb', np.c_[data['color'], np.ones(len(x))].astype('f').ravel())
            for poly in mesh.polygons:
                poly.use_smooth = True
            mesh.update()
            coords = np.array([v.co[:] for v in mesh.vertices])[:, [0, 2, 1]] * [1, 1, -1]
            normals = np.array([v.normal[:] for v in mesh.vertices])[:, [0, 2, 1]] * [1, 1, -1]
            if not np.allclose(coords, x):
                raise ValueError('Blender vertex order changed')
            np.savez(folder / f'clean{i}.npz', x=coords, normal=normals, uv=uv, joints=joints, weights=weights,
                     faces=np.array([p.vertices[:] for p in mesh.polygons]))
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


build(*map(Path, sys.argv[sys.argv.index('--') + 1:]))
