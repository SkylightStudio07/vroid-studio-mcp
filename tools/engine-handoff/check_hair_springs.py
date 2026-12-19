"""Compare paired hair_physics=off and enabled exports of one long-haired avatar."""
import argparse
from pathlib import Path

import numpy as np

from merge_face import Glb, HEAD


def check(off_path, enabled_path):
    off, enabled = Glb(off_path), Glb(enabled_path)
    a, b = off.json, enabled.json
    assert a["meshes"] == b["meshes"] and a["materials"] == b["materials"]
    legacy = "VRM" in a["extensions"]

    def physics(doc):
        ext = doc["extensions"]
        return ext["VRM"]["secondaryAnimation"] if legacy else ext["VRMC_springBone"]

    old, new = physics(a), physics(b)
    spring_key = "boneGroups" if legacy else "springs"
    for key in (spring_key, "colliderGroups", "colliders"):
        assert old.get(key, []) == new.get(key, [])[:len(old.get(key, []))]
    springs = new[spring_key][len(old.get(spring_key, [])):]
    assert 1 <= len(springs) <= 12
    groups = new["colliderGroups"]
    first_group = len(old.get("colliderGroups", []))
    assert len(groups) == first_group + 4
    spheres = []
    for group in groups[first_group:]:
        for ref in group["colliders"]:
            sphere = ref if legacy else new["colliders"][ref]["shape"]["sphere"]
            node = group["node"] if legacy else new["colliders"][ref]["node"]
            assert 0 < sphere["radius"] < .2
            spheres.append(b["nodes"][node]["name"])
    assert len(spheres) == 6 and set(spheres) == {
        "J_Bip_C_UpperChest", "J_Bip_C_Chest", "J_Bip_L_UpperArm", "J_Bip_R_UpperArm"}

    nodes = b["nodes"]
    parents = {child: i for i, node in enumerate(nodes) for child in node.get("children", [])}
    weighted = []
    for spring in springs:
        assert set(range(first_group, len(groups))) <= set(spring["colliderGroups"]) <= set(range(len(groups)))
        if legacy:
            chain = spring["bones"].copy()
            while nodes[chain[-1]].get("children"):
                child, = nodes[chain[-1]]["children"]
                assert child not in chain
                chain.append(child)
        else:
            chain = [j["node"] for j in spring["joints"]]
        assert len(chain) == 5 and nodes[parents[chain[0]]]["name"] == HEAD
        assert all(parents[c] == p for p, c in zip(chain, chain[1:]))
        weighted.extend(chain[:-1])

    (mesh, hair), = [(i, p) for i, m in enumerate(b["meshes"]) for p in m["primitives"]
                     if b["materials"][p["material"]]["name"].startswith("MCPHair_")]
    skin_id, = [n["skin"] for n in nodes if n.get("mesh") == mesh]
    skin = b["skins"][skin_id]
    original = a["skins"][skin_id]
    assert skin["joints"] == original["joints"] + weighted
    matrices = enabled.view(skin["inverseBindMatrices"]).reshape(-1, 4, 4)
    assert len(matrices) == len(skin["joints"])
    np.testing.assert_array_equal(matrices[:-len(weighted)].reshape(-1, 16), off.view(original["inverseBindMatrices"]))
    for bone, inverse in zip(weighted, matrices[-len(weighted):]):
        np.testing.assert_allclose(enabled.node_world(bone, parents) @ inverse.T, np.eye(4), atol=2e-5)

    attr = hair["attributes"]
    ids = np.unique(enabled.view(hair["indices"]))
    active = ids[enabled.view(attr["TEXCOORD_0"])[ids, 1] > .53]
    joints = enabled.view(attr["JOINTS_0"])
    weights = enabled.view(attr["WEIGHTS_0"])
    assert np.all(weights[ids] >= 0) and joints[ids].max() < len(matrices)
    np.testing.assert_allclose(weights[ids].sum(axis=1), 1, atol=1e-6)
    used = set(joints[ids][weights[ids] > 0])
    assert set(range(len(original["joints"]), len(matrices))) <= used
    # Restore just the eligible hair rows. Every original byte should now match.
    for key in ("JOINTS_0", "WEIGHTS_0"):
        enabled.view(attr[key])[active] = off.view(attr[key])[active]
    assert enabled.bin[:len(off.bin)] == off.bin
    print(f"{enabled_path.name} passed, {len(springs)} chains, {len(weighted)} bones, {len(spheres)} spheres")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("off", type=Path)
    parser.add_argument("enabled", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.enabled:
        check(args.off, path)
