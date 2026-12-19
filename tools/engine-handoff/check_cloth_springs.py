"""Verify spring skinning and a selected motion correction for a garment bridge export."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from merge_face import Glb


def check(source, report, candidate):
    src, fixed = Glb(source), Glb(candidate)
    result = json.loads(report.read_text(encoding="utf-8"))
    assert hashlib.sha256(source.read_bytes()).hexdigest() == result["sha256"]
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == result["outputSha256"]
    assert src.bin == fixed.bin
    assert result["after"]["total"] < result["before"]["total"]
    for key, before in result["before"]["poses"].items():
        after = result["after"]["poses"][key]
        assert len(before["counts"]) == len(after["counts"])
        assert sum(after["counts"]) <= sum(before["counts"])
        assert max(after["counts"]) <= max(before["counts"])

    def strip_settings(doc):
        ext = doc["extensions"]
        legacy = "VRM" in ext
        table = ext["VRM"]["secondaryAnimation"] if legacy else ext["VRMC_springBone"]
        for spring in table["boneGroups" if legacy else "springs"]:
            if not spring.get("comment" if legacy else "name", "").startswith("MCPCloth_"):
                continue
            assert len(spring["colliderGroups"]) == 7
            for joint in [spring] if legacy else spring["joints"][:-1]:
                assert 0 < joint.pop("hitRadius") <= .065
                assert joint.pop("stiffiness" if legacy else "stiffness") > 0

    strip_settings(src.json)
    strip_settings(fixed.json)
    assert src.json == fixed.json
    doc = src.json
    nodes = doc["nodes"]
    parents = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    checked = 0
    for node in nodes:
        if "skin" not in node:
            continue
        skin = doc["skins"][node["skin"]]
        binds = src.view(skin["inverseBindMatrices"]).reshape(-1, 4, 4)
        assert len(binds) == len(skin["joints"])
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            part = doc["materials"][p["material"]].get("extras", {}).get("MCPCloth")
            if part is None:
                continue
            ids = np.unique(src.view(p["indices"]))
            attr = p["attributes"]
            weights = src.view(attr["WEIGHTS_0"])[ids]
            joints = src.view(attr["JOINTS_0"])[ids]
            assert np.all(weights >= 0) and joints.max() < len(binds)
            np.testing.assert_allclose(weights.sum(axis=1), 1, atol=1e-6)
            used = set(joints[weights > 0])
            names = {nodes[skin["joints"][j]]["name"] for j in used}
            names.remove("J_Bip_C_Hips")
            assert len(names) in (48, 52) and all(n.startswith(f"MCPCloth_{part}_") for n in names)
            for j in used:
                world = src.node_world(skin["joints"][j], parents)
                np.testing.assert_allclose(world @ binds[j].T, np.eye(4), atol=2e-5)
            checked += 1
    assert checked
    print(f"{source.name} passed, {checked} panel(s)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["source", "report", "candidate"]:
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    check(args.source, args.report, args.candidate)
