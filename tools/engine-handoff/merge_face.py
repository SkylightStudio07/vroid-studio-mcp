"""Bake a face-bridge package into VRM 1.0 or head, upper chest and hip accessories into VRM 0.x.

The app's exporter knows nothing about the package, so the exported VRM has the stock face and none
of the added meshes. This reproduces what the plugin's runtime renderer does, on the file:

- face vertices get the package's open-eye correction and neutral offset, and the blink and
  whole-face morph targets are corrected the same way the runtime corrects its blend shapes;
- the face skin texture is replaced by the package's baked one, shaded flat as in the app;
- added meshes become skinned meshes mapped from the editor pose through each binding bone.
  Opaque accessories may also include export-only spring chains.

Inputs are the exported VRM, the package JSON (`face_package_export`) and a `face_probe` JSON
taken from the same model, which supplies the editor-pose joint transforms.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

COMPONENT = {5126: ('<f4', 4), 5123: ('<u2', 2), 5125: ('<u4', 4), 5121: ('<u1', 1)}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])
MATCH_TOLERANCE = 2e-5
HEAD = 'J_Bip_C_Head'


class MergeError(Exception):
    pass


class Glb:
    def __init__(self, path):
        data = Path(path).read_bytes()
        if len(data) < 28 or data[:4] != b'glTF':
            raise MergeError('VRM_INVALID: not a binary glTF container')
        version, total, length, kind = struct.unpack_from('<IIII', data, 4)
        if version != 2 or total != len(data) or kind != 0x4E4F534A or length + 28 > total:
            raise MergeError('VRM_INVALID: bad glTF header or JSON chunk')
        self.json = json.loads(data[20:20 + length])
        start = 20 + length
        size, kind = struct.unpack('<II', data[start:start + 8])
        if kind != 0x004E4942 or start + 8 + size > total:
            raise MergeError('VRM_INVALID: binary chunk missing or truncated')
        self.bin = bytearray(data[start + 8:start + 8 + size])
        if not {'VRMC_vrm', 'VRM'}.intersection(self.json.get('extensions', {})):
            raise MergeError('VRM_FORMAT: expected an app VRM 0.x or 1.0 export')

    def view(self, index):
        accessor = self.json['accessors'][index]
        if 'sparse' in accessor:
            raise MergeError('VRM_INVALID: sparse accessors are not supported')
        buffer_view = self.json['bufferViews'][accessor['bufferView']]
        dtype, size = COMPONENT[accessor['componentType']]
        width = WIDTH[accessor['type']]
        if buffer_view.get('byteStride', size * width) != size * width:
            raise MergeError('VRM_INVALID: interleaved buffers are not supported')
        offset = buffer_view.get('byteOffset', 0) + accessor.get('byteOffset', 0)
        return np.frombuffer(self.bin, dtype=dtype, count=accessor['count'] * width, offset=offset).reshape(accessor['count'], width)

    def write(self, index, values):
        target = self.view(index)
        target[:] = values.astype(target.dtype)
        accessor = self.json['accessors'][index]
        if 'min' in accessor:
            accessor['min'] = [float(v) for v in target.min(0)]
            accessor['max'] = [float(v) for v in target.max(0)]

    def append(self, raw, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        view = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(raw)}
        if target:
            view['target'] = target
        self.bin.extend(raw)
        self.json['bufferViews'].append(view)
        return len(self.json['bufferViews']) - 1

    def accessor(self, values, kind, component, bounds=False, target=None):
        array = np.ascontiguousarray(values, dtype=COMPONENT[component][0])
        entry = {'bufferView': self.append(array.tobytes(), target), 'componentType': component,
                 'count': len(array), 'type': kind}
        if bounds:
            entry['min'] = [float(v) for v in array.reshape(len(array), -1).min(0)]
            entry['max'] = [float(v) for v in array.reshape(len(array), -1).max(0)]
        self.json['accessors'].append(entry)
        return len(self.json['accessors']) - 1

    def texture(self, png):
        self.json.setdefault('images', []).append({'bufferView': self.append(png), 'mimeType': 'image/png'})
        entry = {'source': len(self.json['images']) - 1}
        if self.json.get('samplers'):
            entry['sampler'] = 0
        self.json.setdefault('textures', []).append(entry)
        return len(self.json['textures']) - 1

    def node_world(self, index, parents):
        matrix = np.eye(4)
        while index is not None:
            matrix = local_matrix(self.json['nodes'][index]) @ matrix
            index = parents.get(index)
        return matrix

    def save(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.json['buffers'][0]['byteLength'] = len(self.bin)
        text = json.dumps(self.json, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        text += b' ' * (-len(text) % 4)
        total = 12 + 8 + len(text) + 8 + len(self.bin)
        Path(path).write_bytes(b'glTF' + struct.pack('<II', 2, total) + struct.pack('<II', len(text), 0x4E4F534A) + text
                               + struct.pack('<II', len(self.bin), 0x004E4942) + bytes(self.bin))


def rotation_matrix(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def local_matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], dtype=float).reshape(4, 4).T
    matrix = np.eye(4)
    matrix[:3, :3] = rotation_matrix(node.get('rotation', [0, 0, 0, 1])) * np.array(node.get('scale', [1, 1, 1]), dtype=float)
    matrix[:3, 3] = node.get('translation', [0, 0, 0])
    return matrix


def points(matrix, values):
    return values @ matrix[:3, :3].T + matrix[:3, 3]


def nearest(sources, targets):
    """Index and distance of the nearest source for every target point."""
    index = np.empty(len(targets), dtype=np.int64)
    distance = np.empty(len(targets))
    for start in range(0, len(targets), 512):
        chunk = targets[start:start + 512]
        squared = ((chunk[:, None, :] - sources[None, :, :]) ** 2).sum(2)
        index[start:start + 512] = squared.argmin(1)
        distance[start:start + 512] = np.sqrt(squared.min(1))
    return index, distance


def vertex_normals(positions, triangles):
    normals = np.zeros_like(positions)
    faces = np.cross(positions[triangles[:, 1]] - positions[triangles[:, 0]], positions[triangles[:, 2]] - positions[triangles[:, 0]])
    for corner in range(3):
        np.add.at(normals, triangles[:, corner], faces)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return np.where(length > 1e-12, normals / np.maximum(length, 1e-12), [0.0, 0.0, 1.0])


def flat_material(material, texture, transparent):
    """The runtime look: black base and shade, the texture as emission, no outline."""
    pbr = material.setdefault('pbrMetallicRoughness', {})
    pbr['baseColorFactor'] = [0, 0, 0, 1]
    pbr['baseColorTexture'] = {'index': texture}
    material['emissiveTexture'] = {'index': texture}
    material['emissiveFactor'] = [1, 1, 1]
    material['doubleSided'] = True
    mtoon = material.setdefault('extensions', {}).setdefault('VRMC_materials_mtoon', {'specVersion': '1.0'})
    mtoon['shadeColorFactor'] = [0, 0, 0]
    mtoon['shadeMultiplyTexture'] = {'index': texture}
    mtoon['outlineWidthMode'] = 'none'
    mtoon['outlineWidthFactor'] = 0
    if transparent:
        material['alphaMode'] = 'BLEND'
        material.pop('alphaCutoff', None)
        mtoon['transparentWithZWrite'] = False
        mtoon['renderQueueOffsetNumber'] = 0
    return material


def opaque_material(gltf, part):
    """Baked toon ramps, with a textured unlit fallback for plain glTF viewers."""
    name = 'FaceBridge_' + part['name']
    tex = part['texture']
    width = part['outline_width_m']
    rgb = part['outline_rgb']
    shade = part.get('shade_rgb')
    pbr = {'baseColorTexture': {'index': tex}, 'metallicFactor': 0, 'roughnessFactor': 1}
    extensions = {'KHR_materials_unlit': {}}
    if 'VRM' in gltf['extensions']:
        props = gltf['extensions']['VRM']['materialProperties']
        if len(props) != len(gltf['materials']):
            raise MergeError('VRM_UNEXPECTED: materialProperties out of sync')
        floats = {'_MToonVersion': 34, '_BlendMode': 0, '_CullMode': 2, '_SrcBlend': 1, '_DstBlend': 0,
                  '_ZWrite': 1, '_OutlineWidth': width * 100, '_OutlineWidthMode': int(width > 0),
                  '_OutlineColorMode': 0, '_OutlineCullMode': 1, '_OutlineLightingMix': 0}
        vectors = {'_Color': [0, 0, 0, 1], '_ShadeColor': [0, 0, 0, 1], '_EmissionColor': [1, 1, 1, 1],
                   '_MainTex': [0, 0, 1, 1], '_EmissionMap': [0, 0, 1, 1], '_OutlineColor': rgb + [1]}
        keywords = {'MTOON_OUTLINE_WIDTH_WORLD': True, 'MTOON_OUTLINE_COLOR_FIXED': True} if width else {}
        textures = {'_MainTex': tex, '_EmissionMap': tex}
        if shade is not None:
            vectors.update(_Color=[1, 1, 1, 1], _ShadeColor=shade + [1], _EmissionColor=[0, 0, 0, 1])
            vectors['_ShadeTexture'] = vectors.pop('_EmissionMap')
            textures = {'_MainTex': tex, '_ShadeTexture': tex}
            floats.update(_ShadeShift=-.12, _ShadeToony=.68)
        props.append({'name': name, 'shader': 'VRM/MToon', 'renderQueue': 2000,
                      'textureProperties': textures,
                      'floatProperties': floats, 'vectorProperties': vectors,
                      'keywordMap': keywords, 'tagMap': {'RenderType': 'Opaque'}})
    else:
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
        extensions['VRMC_materials_mtoon'] = {
            'specVersion': '1.0', 'shadeColorFactor': [1, 1, 1], 'shadeMultiplyTexture': {'index': tex},
            'giEqualizationFactor': 1, 'outlineWidthMode': 'worldCoordinates' if width else 'none',
            'outlineWidthFactor': width, 'outlineColorFactor': linear, 'outlineLightingMixFactor': 0}
        if shade is not None:
            extensions['VRMC_materials_mtoon'].update(
                shadeColorFactor=[v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in shade],
                shadingShiftFactor=-.12, shadingToonyFactor=.68)
    return {'name': name, 'pbrMetallicRoughness': pbr, 'extensions': extensions, 'alphaMode': 'OPAQUE'}


def contour_offsets(package, binding, head):
    if not package.get('accessories_only') or not any(a.get('bone_name') == HEAD for a in package['additions']):
        raise MergeError('FACE_PACKAGE_SCHEMA: contour requires a head-bound accessory')
    if not binding:
        raise MergeError('PROBE_OUTDATED: contour requires a live accessory binding')
    delta = np.asarray(package['contour_delta_world'], dtype=float)
    matrix = np.asarray(binding['source_to_current'].get(HEAD), dtype=float)
    if delta.shape != (package['vertex_count'], 3) or not np.isfinite(delta).all() or np.any(np.abs(delta) > .015):
        raise MergeError('FACE_PACKAGE_GEOMETRY: invalid contour offsets')
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-8:
        raise MergeError('RIG_MISMATCH: invalid contour head binding')
    return delta @ (head @ matrix)[:3, :3].T


def merge(vrm_path, package_path, probe_path, output_path):
    glb = Glb(vrm_path)
    gltf = glb.json
    package_bytes = Path(package_path).read_bytes()
    package = json.loads(package_bytes)
    probe = json.loads(Path(probe_path).read_text(encoding='utf-8'))
    if package.get('schema') != 'vroid-face-bridge/1':
        raise MergeError('FACE_PACKAGE_SCHEMA: unsupported face package')
    rigid = package.get('accessories_only') is True
    legacy = 'VRM' in gltf['extensions']
    if legacy and (not rigid or any(a.get('bone_name') not in (HEAD, 'J_Bip_C_UpperChest', 'J_Bip_C_Hips') for a in package['additions'])):
        raise MergeError('MERGE_FORMAT: VRM 0.x requires accessories_only with head, upper chest or hips bindings')
    if rigid and (not package['additions'] or any(not a.get('bone_name') for a in package['additions'])):
        raise MergeError('FACE_PACKAGE_SCHEMA: accessories require explicit bone bindings')
    joints = probe.get('joints') or {}
    if HEAD not in joints:
        raise MergeError('PROBE_OUTDATED: face_probe output has no joint transforms; update the plugin and probe again')

    names = {node.get('name'): index for index, node in enumerate(gltf['nodes'])}
    parents = {child: index for index, node in enumerate(gltf['nodes']) for child in node.get('children', [])}

    def bone_map(name):
        """Editor world space -> export bind space for geometry rigidly attached to this bone."""
        if name not in names or name not in joints:
            raise MergeError(f'RIG_MISMATCH: bone {name} missing from the export or the probe')
        editor = np.eye(4)
        editor[:3, 3] = joints[name]['position']
        if legacy:
            # VRM 0.x normalizes these central bones and bakes rest rotations into the mesh.
            return glb.node_world(names[name], parents) @ np.diag([1., 1., -1., 1.]) @ np.linalg.inv(editor)
        editor[:3, :3] = rotation_matrix(joints[name]['rotation'])
        return glb.node_world(names[name], parents) @ MIRROR @ np.linalg.inv(editor)

    head = bone_map(HEAD)
    face_node = next((i for i, n in enumerate(gltf['nodes']) if 'mesh' in n and n.get('name') == 'Face'), None)
    if face_node is None:
        raise MergeError('VRM_UNEXPECTED: Face mesh node not found')
    mesh = gltf['meshes'][gltf['nodes'][face_node]['mesh']]
    primitives = mesh['primitives']
    position_accessor = primitives[0]['attributes']['POSITION']
    if any(p['attributes']['POSITION'] != position_accessor for p in primitives):
        raise MergeError('VRM_UNEXPECTED: face primitives do not share one vertex buffer')
    target_names = (mesh.get('extras') or {}).get('targetNames') or []
    targets = primitives[0].get('targets', [])
    if len(target_names) != len(targets):
        raise MergeError('VRM_UNEXPECTED: face morph target names missing')

    binding = probe.get('accessory_binding')
    if package.get('source_to_bind') and binding is None:
        raise MergeError('PROBE_OUTDATED: rebased accessories require a live accessory binding')
    if binding is not None:
        if not rigid or binding.get('sha256') != hashlib.sha256(package_bytes).hexdigest():
            raise MergeError('FACE_SOURCE_MISMATCH: accessory probe belongs to another package')
        # Match the native export against the current unposed face. The package's rest face
        # and accessory vertices are still in the original editor pose.
        rest = np.asarray(binding['rest_world'], dtype=float)
        if rest.shape != (package['vertex_count'], 3) or not np.isfinite(rest).all():
            raise MergeError('FACE_SOURCE_MISMATCH: invalid accessory rest face')
    else:
        rest = np.array(package['reference_rest_world'], dtype=float)
    exported = glb.view(position_accessor).astype(float)
    native_of, distance = nearest(points(head, rest), exported)
    matched = distance < MATCH_TOLERANCE
    covered = np.zeros(len(rest), dtype=bool)
    covered[native_of[matched]] = True
    # Vertices the export dropped (cleared highlight/eyelash items) are fine; a face that barely
    # matches at all means the package or probe belongs to another model state.
    if matched.sum() < 0.5 * len(exported):
        raise MergeError(f'FACE_SOURCE_MISMATCH: only {int(matched.sum())} of {len(exported)} exported face vertices match the package source')

    textures = {}

    def texture(encoded):
        png = base64.b64decode(encoded)
        key = hashlib.sha256(png).hexdigest()
        if key not in textures:
            textures[key] = glb.texture(png)
        return textures[key]

    moving = np.zeros(len(rest), dtype=bool)
    corrected = []
    if package.get('contour_delta_world') is not None:
        offset = contour_offsets(package, binding, head)
        moving = np.any(offset != 0, axis=1)
        shaped = exported.copy()
        shaped[matched] += offset[native_of[matched]]
        glb.write(position_accessor, shaped)
    if not rigid:
        moving, corrected = correct_face(glb, package, head, native_of, matched, exported, position_accessor,
                                         primitives, target_names, targets, texture)

    # Added meshes. Face morph deltas come from the exported face vertex nearest the bound source vertex.
    export_of = np.full(len(rest), -1, dtype=np.int64)
    export_of[native_of[matched]] = np.where(matched)[0]
    if not rigid and not covered.all():
        fallback, _ = nearest(rest[covered], rest[~covered])
        export_of[~covered] = export_of[np.where(covered)[0][fallback]]
    face_deltas = [] if rigid else [glb.view(t['POSITION']).astype(float) for t in targets]
    bones = [HEAD] + sorted({a['bone_name'] for a in package['additions'] if a.get('bone_name')} - {HEAD})
    maps = {name: bone_map(name) for name in bones}
    if binding is not None:
        # Both mesh positions and spring chain points pass through the same parent map.
        for name in {a['bone_name'] for a in package['additions']}:
            matrix = np.asarray(binding['source_to_current'].get(name), dtype=float)
            if matrix.shape != (4, 4) or not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-8:
                raise MergeError(f'RIG_MISMATCH: invalid accessory binding for {name}')
            maps[name] = maps[name] @ matrix
    groups = {True: [], False: []}
    for addition in package['additions']:
        bone = addition.get('bone_name') or HEAD
        to_export = maps[bone]
        rotate = to_export[:3, :3]
        base_world = np.array(addition['base_world'], dtype=float)
        skin = addition.get('skin')
        shade = addition.get('shade_rgb')
        if shade is not None and (not rigid or len(shade) != 3 or not all(0 <= v <= 1 for v in shade)):
            raise MergeError('FACE_PACKAGE_GEOMETRY: invalid shade')
        if skin is not None:
            labels = skin['bones']
            idx = np.asarray(skin['joints'])
            weights = np.asarray(skin['weights'], dtype=float)
            rest = np.asarray(skin['export_rest_world'], dtype=float)
            if (not rigid or not 1 <= len(labels) <= 64 or len(set(labels)) != len(labels)
                    or any(b not in names or not b.startswith(('J_Bip_', 'J_Sec_')) for b in labels)
                    or idx.dtype.kind not in 'iu' or idx.shape != (len(base_world), 4)
                    or np.any((idx < 0) | (idx >= len(labels))) or weights.shape != idx.shape
                    or not np.all((weights >= 0) & (weights <= 1))
                    or not np.allclose(weights.sum(1), 1, atol=1e-5, rtol=0)
                    or rest.shape != base_world.shape or not np.all(np.abs(rest) <= 3)):
                raise MergeError('FACE_PACKAGE_GEOMETRY: invalid garment skin or missing joint')
            bones.extend(b for b in labels if b not in bones)
            base_world = rest
        position = points(to_export, base_world)
        deltas = None
        if not addition.get('bone_name'):
            bound = np.array(addition['bind_vertices'], dtype=np.int64)
            positive = base_world[:, 0] >= 0
            open_delta = (np.array(addition['open_world'], dtype=float) - base_world) @ rotate.T
            closed_delta = (np.array(addition['closed_world'], dtype=float) - base_world) @ rotate.T
            deltas = []
            for index, name in enumerate(target_names):
                if name == 'Fcl_ALL_Neutral':
                    delta = open_delta
                elif name == 'Fcl_EYE_Close':
                    delta = closed_delta
                elif name == 'Fcl_EYE_Close_L':
                    delta = np.where(positive[:, None], closed_delta, 0.0)
                elif name == 'Fcl_EYE_Close_R':
                    delta = np.where(~positive[:, None], closed_delta, 0.0)
                else:
                    delta = face_deltas[index][export_of[bound]]
                deltas.append(delta)
            if max(np.abs(d).max() for d in deltas) < 1e-6:
                deltas = None
        triangles = np.array(addition['triangles'], dtype=np.int64).reshape(-1, 3)[:, [0, 2, 1]]
        groups[deltas is not None].append({'name': addition['name'], 'bone': bone, 'position': position, 'deltas': deltas,
                                           'uv': np.array(addition['uv'], dtype=float), 'triangles': triangles,
                                           'outline_width_m': addition.get('outline_width_m', 0),
                                           'outline_rgb': addition.get('outline_rgb') or [0, 0, 0],
                                           'shade_rgb': shade, 'texture': texture(addition['rgba_png'])})
        if skin is not None:
            groups[False][-1]['skin'] = (np.array([bones.index(b) for b in labels])[idx], weights)

    spring_report = []
    if 'export_springs' in package:
        from spring_chains import append_chains
        if not rigid:
            raise MergeError('FACE_PACKAGE_SCHEMA: export springs require accessories_only')
        try:
            spring_report = append_chains(glb, package['export_springs'], HEAD, maps, names, parents, bones, groups[False])
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, np.linalg.LinAlgError) as error:
            raise MergeError(f'SPRING_RIG: {error}') from error
    add_meshes(glb, bones, names, parents, groups, target_names, face_node, rigid)
    glb.save(output_path)
    return {'output': str(output_path), 'bytes': Path(output_path).stat().st_size, 'package_sha256': hashlib.sha256(package_bytes).hexdigest(),
            'face_vertices': len(exported), 'face_vertices_matched': int(matched.sum()),
            'source_vertices_not_exported': int((~covered).sum()), 'moving_source_vertices_not_exported': int((moving & ~covered).sum()),
            'corrected_morph_targets': corrected, 'details_meshes': len(groups[True]), 'accessory_meshes': len(groups[False]),
            'spring_chains': spring_report,
            'added_vertices': int(sum(len(p['position']) for g in groups.values() for p in g)), 'added_textures': len(textures)}


def correct_face(glb, package, head, native_of, matched, exported, position_accessor, primitives, target_names, targets, texture):
    gltf = glb.json
    rest = np.array(package['reference_rest_world'], dtype=float)
    neutral = np.array(package['reference_neutral_offset'], dtype=float)
    opened = np.array(package['delta_open'], dtype=float)
    closed = np.array(package['delta_closed'], dtype=float)
    mask = np.array(package['closure_mask'], dtype=bool)
    turn = head[:3, :3]
    native = native_of[matched]
    left = rest[native, 0] >= 0
    base = exported.copy()
    base[matched] += (opened[native] + neutral[native]) @ turn.T
    glb.write(position_accessor, base)
    close_fix = np.where(mask[native, None], closed[native] - opened[native] - neutral[native], 0.0) @ turn.T
    neutral_fix = -neutral[native] @ turn.T
    corrected = []
    for index, name in enumerate(target_names):
        accessor = targets[index]['POSITION']
        if name == 'Fcl_ALL_Neutral' or name.startswith('Fcl_ALL_'):
            change, side = neutral_fix, np.ones(len(native), dtype=bool)
        elif name == 'Fcl_EYE_Close':
            change, side = close_fix, np.ones(len(native), dtype=bool)
        elif name == 'Fcl_EYE_Close_L':
            change, side = close_fix, left
        elif name == 'Fcl_EYE_Close_R':
            change, side = close_fix, ~left
        else:
            continue
        values = glb.view(accessor).astype(float)
        values[np.where(matched)[0][side]] += change[side]
        glb.write(accessor, values)
        corrected.append(name)

    skin_materials = sorted({p['material'] for p in primitives if '_SKIN' in gltf['materials'][p['material']].get('name', '')})
    if len(skin_materials) != 1:
        raise MergeError('VRM_UNEXPECTED: could not identify the face skin material')
    flat_material(gltf['materials'][skin_materials[0]], texture(package['skin_png']), False)
    return np.abs(opened).max(1) > 1e-7, corrected


def add_meshes(glb, bones, names, parents, groups, target_names, face_node, rigid):
    gltf = glb.json
    skin = {'joints': [names[b] for b in bones],
            'inverseBindMatrices': glb.accessor(np.stack([np.linalg.inv(glb.node_world(names[b], parents)).T.reshape(16) for b in bones]), 'MAT4', 5126)}
    gltf['skins'].append(skin)
    skin_index = len(gltf['skins']) - 1
    added_nodes = {}
    for dynamic, label in ((True, 'FaceBridgeDetails'), (False, 'FaceBridgeAccessories')):
        parts = groups[dynamic]
        if not parts:
            continue
        offsets = np.cumsum([0] + [len(p['position']) for p in parts])
        position = np.concatenate([p['position'] for p in parts])
        triangles = [p['triangles'] + offsets[i] for i, p in enumerate(parts)]
        uv = np.concatenate([p['uv'] for p in parts])
        uv[:, 1] = 1 - uv[:, 1]
        joint = np.zeros((len(position), 4), dtype=np.uint16)
        joint[:, 0] = np.concatenate([np.full(len(p['position']), bones.index(p['bone'])) for p in parts])
        weight = np.zeros((len(position), 4), dtype=np.float32)
        weight[:, 0] = 1
        for i, part in enumerate(parts):
            if 'skin' in part:
                span = slice(offsets[i], offsets[i + 1])
                joint[span], weight[span] = part['skin']
        attributes = {'POSITION': glb.accessor(position, 'VEC3', 5126, bounds=True, target=34962),
                      'NORMAL': glb.accessor(vertex_normals(position, np.concatenate(triangles)), 'VEC3', 5126, target=34962),
                      'TEXCOORD_0': glb.accessor(uv, 'VEC2', 5126, target=34962),
                      'JOINTS_0': glb.accessor(joint, 'VEC4', 5123, target=34962),
                      'WEIGHTS_0': glb.accessor(weight, 'VEC4', 5126, target=34962)}
        morphs = None
        if dynamic:
            morphs = [{'POSITION': glb.accessor(np.concatenate([p['deltas'][i] for p in parts]), 'VEC3', 5126, bounds=True)}
                      for i in range(len(target_names))]
        new_primitives = []
        for part, indices in zip(parts, triangles):
            if rigid:
                material = opaque_material(gltf, part)
            else:
                material = flat_material({'name': 'FaceBridge_' + part['name'],
                                          'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': 1},
                                          'extensions': {'KHR_materials_unlit': {}}}, part['texture'], True)
            gltf['materials'].append(material)
            primitive = {'attributes': attributes, 'indices': glb.accessor(indices.reshape(-1), 'SCALAR', 5125, target=34963),
                         'material': len(gltf['materials']) - 1, 'mode': 4}
            if morphs:
                primitive['targets'] = morphs
            new_primitives.append(primitive)
        new_mesh = {'name': label, 'primitives': new_primitives}
        if morphs:
            new_mesh['extras'] = {'targetNames': target_names}
            new_mesh['weights'] = [0.0] * len(target_names)
        gltf['meshes'].append(new_mesh)
        gltf['nodes'].append({'name': label, 'mesh': len(gltf['meshes']) - 1, 'skin': skin_index})
        added_nodes[dynamic] = len(gltf['nodes']) - 1
        gltf['scenes'][gltf.get('scene', 0)]['nodes'].append(added_nodes[dynamic])

    if True in added_nodes:
        expressions = gltf['extensions']['VRMC_vrm'].get('expressions', {})
        for group in ('preset', 'custom'):
            for expression in (expressions.get(group) or {}).values():
                binds = expression.get('morphTargetBinds') or []
                binds += [{'node': added_nodes[True], 'index': b['index'], 'weight': b['weight']} for b in binds if b['node'] == face_node]
                if binds:
                    expression['morphTargetBinds'] = binds


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--vrm', required=True)
    parser.add_argument('--package', required=True)
    parser.add_argument('--probe', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(merge(args.vrm, args.package, args.probe, args.output), indent=2))
    except MergeError as error:
        print(json.dumps({'ok': False, 'error': str(error)}))
        sys.exit(1)


if __name__ == '__main__':
    main()
