"""Head, upper chest and hip accessory chains. Lengths in metres, source points in editor space."""
import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scalar(value, minimum, maximum):
    require(type(value) in (float, int) and minimum <= value <= maximum, 'invalid spring parameter')
    return float(value)


def skin_coordinates(values, count, joints):
    # The integer part selects a bone, the fractional part blends toward the next one.
    x = np.asarray(values, dtype=float)
    require(x.shape == (count,) and np.all((0 <= x) & (x <= len(joints) - 1)), 'invalid chain weights')
    lo = x.astype(int)
    fraction = x - lo
    idx = np.zeros((count, 4), dtype=np.uint16)
    weights = np.zeros((count, 4), dtype=np.float32)
    idx[:, 0] = np.asarray(joints)[lo]
    idx[:, 1] = np.asarray(joints)[np.ceil(x).astype(int)]
    weights[:, 1] = fraction
    weights[:, 0] = 1 - weights[:, 1]
    return idx, weights


def blend_body(skin, influences, bones, body_node):
    idx, weights = skin
    require(isinstance(influences, dict) and influences, 'invalid body influences')
    remaining = np.ones(len(idx))
    spring = weights > 0
    used = np.count_nonzero(spring, axis=1)
    for bone, values in influences.items():
        body_node(bone)
        w = np.asarray(values, dtype=float)
        require(w.shape == remaining.shape and np.all((w >= 0) & (w < 1)), 'invalid body weights')
        active = w > 0
        require(np.all(used[active] < 4), 'more than four weights on one vertex')
        if bone not in bones:
            bones.append(bone)
        idx[active, used[active]] = bones.index(bone)
        weights[active, used[active]] = w[active]
        remaining -= w
        used[active] += 1
    require(np.all(remaining > 0), 'missing spring contribution')
    np.multiply(weights, remaining[:, None], out=weights, where=spring)


def append_chains(glb, chains, head_name, maps, names, parents, bones, parts):
    """Extend only the accessory skin and the two format-specific spring tables."""
    doc = glb.json
    ext = doc['extensions']
    legacy = 'VRM' in ext
    if legacy:
        table = ext['VRM'].setdefault('secondaryAnimation', {})
    else:
        table = ext.setdefault('VRMC_springBone', {'specVersion': '1.0'})
        used = doc.setdefault('extensionsUsed', [])
        if 'VRMC_springBone' not in used:
            used.append('VRMC_springBone')
    groups = table.setdefault('colliderGroups', [])
    original = len(groups)
    source_nodes = len(doc['nodes'])
    springs = table.setdefault('boneGroups' if legacy else 'springs', [])
    lookup = {p['name']: p for p in parts}
    require(len(lookup) == len(parts), 'duplicate accessory name')
    require(isinstance(chains, list) and 1 <= len(chains) <= 64, 'invalid chain count')
    report = []

    def body_node(name):
        require(name.startswith('J_Bip_') and names.get(name, source_nodes) < source_nodes, f'unknown body bone {name}')
        return names[name]

    def on_bone(group, node):
        if legacy:
            return group['node'] == node
        return any(table['colliders'][i]['node'] == node for i in group['colliders'])

    def colliders(chain):
        indices = []
        for bone in chain.get('reuse', []):
            node = body_node(bone)
            found = [i for i in range(original) if on_bone(groups[i], node)]
            require(found, f'no existing collider group on {bone}')
            indices.extend(i for i in found if i not in indices)
        extra = {}
        for sphere in chain.get('spheres', []):
            node = body_node(sphere['bone'])
            radius = scalar(sphere['radius'], 1e-5, 1)
            offset = np.asarray(sphere['offset'], dtype=float)
            require(offset.shape == (3,) and np.linalg.norm(offset) < 2, 'invalid sphere offset')
            # A bind-pose displacement along Unity world axes. Legacy VRM stores Unity-local XYZ
            # directly, despite the glTF node translations being reflected in Z.
            mirror = np.array([1, 1, -1] if legacy else [-1, 1, 1])
            local = np.linalg.solve(glb.node_world(node, parents)[:3, :3], offset * mirror)
            if legacy:
                value = {'offset': dict(zip('xyz', (local * mirror).tolist())), 'radius': radius}
            else:
                shape = {'sphere': {'offset': local.tolist(), 'radius': radius}}
                coll = table.setdefault('colliders', [])
                value = len(coll)
                coll.append({'node': node, 'shape': shape})
            extra.setdefault(node, []).append(value)
        for node, values in extra.items():
            indices.append(len(groups))
            key = {'node': node} if legacy else {'name': chain['name'] + '_' + doc['nodes'][node]['name']}
            groups.append({**key, 'colliders': values})
        require(indices, 'missing body colliders')
        return indices

    for chain in chains:
        name = chain['name']
        labels = chain['bones']
        points = np.asarray(chain['points'], dtype=float)
        require(isinstance(name, str) and name and isinstance(labels, list) and 2 <= len(labels) <= 64,
                'invalid chain or node count')
        require(points.shape == (len(labels), 3) and np.isfinite(points).all(), 'invalid chain points')
        distances = np.linalg.norm(np.diff(points, axis=0), axis=1)
        require(np.all((distances > 1e-5) & (distances < 1)), 'invalid segment length')
        group_ids = colliders(chain)
        nodes = []
        anchor = chain.get('parent', head_name)
        blend = chain.get('blend_parent', False)
        require(type(blend) is bool and (not blend or 'parent' in chain), 'invalid parent blend')
        require(anchor in (head_name, 'J_Bip_C_UpperChest', 'J_Bip_C_Hips') and anchor in maps, 'unsupported spring parent')
        parent = body_node(anchor)
        start = len(bones)
        for i, (label, point) in enumerate(zip(labels, points)):
            require(isinstance(label, str) and label and label not in names, 'invalid or duplicate bone name')
            local = np.linalg.solve(glb.node_world(parent, parents), maps[anchor] @ np.append(point, 1))
            index = len(doc['nodes'])
            doc['nodes'].append({'name': label, 'translation': local[:3].tolist()})
            doc['nodes'][parent].setdefault('children', []).append(index)
            parents[index] = parent
            names[label] = index
            nodes.append(index)
            parent = index
            if i < len(labels) - 1:
                bones.append(label)
        require(isinstance(chain['parts'], dict) and chain['parts'], 'empty spring chain')
        body = chain.get('body_weights', {})
        require(isinstance(body, dict) and body.keys() <= chain['parts'].keys(), 'unknown body-weighted part')
        indices = ([bones.index(anchor)] if blend else []) + list(range(start, len(bones)))
        for key, values in chain['parts'].items():
            part = lookup[key]
            require(part['bone'] == anchor and 'skin' not in part, f'invalid or repeated spring binding {key}')
            part['skin'] = skin_coordinates(values, len(part['position']), indices)
            if key in body:
                require(isinstance(body[key], dict) and anchor not in body[key], 'invalid body bone')
                blend_body(part['skin'], body[key], bones, body_node)

        stiffness = scalar(chain['stiffness'], 0, 100)
        params = {'hitRadius': scalar(chain['radius'], 0, 1),
                  'gravityPower': scalar(chain['gravity'], 0, 100), 'dragForce': scalar(chain['drag'], 0, 1)}
        if legacy:
            springs.append({'comment': name, 'bones': nodes[:1], 'center': -1, 'colliderGroups': group_ids,
                            'stiffiness': stiffness, 'gravityDir': {'x': 0, 'y': -1, 'z': 0}, **params})
        else:
            joints = [{'node': n, 'stiffness': stiffness, 'gravityDir': [0, -1, 0], **params} for n in nodes[:-1]]
            joints.append({'node': nodes[-1]})
            springs.append({'name': name, 'joints': joints, 'colliderGroups': group_ids})
        report.append({'name': name, 'nodes': nodes, 'collider_groups': group_ids, 'parts': len(chain['parts'])})
    return report
