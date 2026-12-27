"""Blender background build and reopen check for the four-piece Headset wrench."""

import json
from pathlib import Path
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NAMES = ('Grip', 'Frame', 'Jaw', 'Worm')
CONVERT = np.array([[1., 0., 0.], [0., 0., 1.], [0., -1., 0.]])


def axes():
    c, s = np.cos(np.radians(11)), np.sin(np.radians(11))
    return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])


def setup(data, folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    rig = bpy.data.objects.new('Wrench', None)
    scene.collection.objects.link(rig)
    rig.empty_display_size = .014
    rig['Travel_mm'] = 0.
    rig.id_properties_ui('Travel_mm').update(min=0., max=7., description='Sliding jaw displacement')
    for i, name in enumerate(NAMES):
        pos = (data['POSITION'+str(i)]-data['center']) @ data['rotation']
        normal = data['NORMAL'+str(i)] @ data['rotation']
        local = axes() if i >= 2 else np.eye(3)
        pivot = np.zeros(3) if i < 2 else np.array([0, .062, 0])+local @ [.0027, .030, 0]
        vertices = (pos-pivot) @ local @ CONVERT
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices.tolist(), [], data['faces'+str(i)].tolist())
        if mesh.validate():
            raise ValueError('Invalid source mesh '+name)
        mesh.update()
        mesh.normals_split_custom_set_from_vertices((normal @ local @ CONVERT).tolist())
        coords = data['TEXCOORD_0'+str(i)]
        uv = mesh.uv_layers.new(name='Paint')
        for loop in mesh.loops:
            u, v = coords[loop.vertex_index]
            uv.data[loop.index].uv = (u, 1-v)
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        obj.parent = rig
        obj.location = pivot @ CONVERT
        obj.rotation_euler.y = -np.radians(11) if i >= 2 else 0.
        mat = bpy.data.materials.new(name+' finish')
        mat.use_nodes = True
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/(name+'.png')
            path.write_bytes(data['png'+str(i)].tobytes())
            img = bpy.data.images.load(str(path))
            img.pack()
            img.filepath = '//'+path.name
        tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
        tex.image = img
        tex.location = (-490, 230)
        bsdf = mat.node_tree.nodes.get('Principled BSDF')
        mat.node_tree.links.new(tex.outputs[0], bsdf.inputs['Base Color'])
        bsdf.inputs['Metallic'].default_value = .13 if i == 0 else .56
        bsdf.inputs['Roughness'].default_value = .41 if i == 0 else .3
        mesh.materials.append(mat)

        def drive(field, index, formula):
            driver = obj.driver_add(field, index).driver
            var = driver.variables.new()
            var.name = 'travel'
            var.targets[0].id = rig
            var.targets[0].data_path = '["Travel_mm"]'
            driver.expression = formula

        if i == 2:
            for k, direction in enumerate(local[:, 0] @ CONVERT):
                if direction:
                    drive('location', k, f'{obj.location[k]}+travel*{direction/1000}')
        if i == 3:
            drive('rotation_euler', 0, '-travel*2*pi*8.6/24')
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            space = area.spaces.active
            space.clip_start = .0001
            space.shading.color_type = 'TEXTURE'
            space.region_3d.view_distance = .37
            space.region_3d.view_location = (0., 0., .023)
            space.region_3d.view_rotation = Vector((-.25, 1., -.24)).to_track_quat('-Z', 'Y')
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Wrench.blend'))
    bpy.ops.export_scene.gltf(filepath=str(folder/'Wrench.glb'), export_format='GLB', export_animations=False)


def check(data, folder, hand_path):
    rig = bpy.data.objects['Wrench']
    hand = np.load(hand_path, allow_pickle=False)
    def tree(x, f):
        return BVHTree.FromPolygons(x.tolist(), f.tolist(), all_triangles=True)
    palm = tree(hand['vertices'], hand['faces'])
    joints = hand['joints'][hand['faces']]
    thumb = tree(hand['vertices'], hand['faces'][(joints >= 39).all(axis=1)])
    fingers = tree(hand['vertices'], hand['faces'][((joints >= 27) & (joints <= 38)).all(axis=1)])
    report = dict(thumbFingerHits=len(thumb.overlap(fingers)), frames=[])
    assert not report['thumbFingerHits']
    for mm in [0., 1.25, 3.5, 7., 0.]:
        rig['Travel_mm'] = mm
        rig.update_tag()
        bpy.context.view_layer.update()
        errors, hits = [], []
        for i, name in enumerate(NAMES):
            obj = bpy.data.objects[name]
            pos = np.array([obj.matrix_world @ v.co for v in obj.data.vertices]) @ CONVERT.T
            target = (data['POSITION'+str(i)]-data['center']) @ data['rotation']
            if i == 2:
                target += axes()[:, 0]*mm*.001
            if i == 3:
                pivot = np.array([0., .062, 0.])+axes() @ [.0027, .030, 0.]
                angle = -mm*2*np.pi*8.6/24
                c, s = np.cos(angle), np.sin(angle)
                rotate = np.array([[1., 0., 0.], [0., c, -s], [0., s, c]])
                target = (target-pivot) @ axes() @ rotate.T @ axes().T+pivot
            errors.append(float(np.max(np.abs(pos-target))*1000))
            hits.append(len(palm.overlap(tree(pos*1000, data['faces'+str(i)]))))
        report['frames'].append(dict(mm=mm, maxErrorMm=max(errors), intersections=hits))
        if max(errors) > .001 or any(hits):
            raise ValueError(report)
    assert all(bpy.data.images[n+'.png'].packed_file for n in NAMES)
    (folder/'Reopen.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if __name__ == '__main__':
    kit, task, hand = sys.argv[sys.argv.index('--')+1:]
    folder = Path(kit).resolve().parent
    with np.load(kit, allow_pickle=False) as data:
        if task == 'build':
            if any((folder/f).exists() for f in ('Wrench.blend', 'Wrench.glb')):
                raise FileExistsError('Use a new output directory')
            setup(data, folder)
        elif task == 'verify':
            check(data, folder, hand)
        else:
            raise ValueError(task)
