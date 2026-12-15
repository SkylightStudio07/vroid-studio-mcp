"""Check guards and target isolation on an open, prepared brush-hair fixture with a blended fringe and width map."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comfy-bridge"))
from vroid_client import VroidClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    client = VroidClient("http://127.0.0.1:17891/mcp")
    before = client.call("hair_appearance")
    revision = before["revision"]
    results = {}

    def check(key, ok):
        results[key] = bool(ok)
        if args.report:
            args.report.write_text(json.dumps(results, indent=2), encoding="utf-8")
        if not ok:
            raise AssertionError(key)
        print("PASS", key, flush=True)

    def reject(name, reason, **kwargs):
        arguments = {"expected_revision": revision, **kwargs}
        result = client.rpc("tools/call", {"name": name, "arguments": arguments})
        check(reason, result.get("isError") and result.get("content"))

    targets = client.call("texture_targets", section="Hairstyle")["targets"]
    shared = [t for t in targets if t["group_type"] == "SharedHairMaterial"]
    blended = {m["material_id"] for m in before["materials"] if m["blend"]}
    widths = [t for t in shared if "OutlineWidthTexture" in t["keys"] and t["material_id"] in blended]
    check("prepared blended width map", widths)
    material = widths[0]["material_id"]
    groups = client.call("hair_list")["groups"]
    group = next(g["group_id"] for g in groups if (g["native_parameters"] or {}).get("material_id") == material)
    main = next(t for t in shared if t["material_id"] == material and "MainTexture" in t["keys"])
    check("linked shade raster", "ShadeTexture" in main["keys"])
    check("distinct material targets", len({t["target_id"] for t in shared}) == len(shared))
    check("independent width image", all(t == widths[0] or t["image_id"] != widths[0]["image_id"] for t in shared))

    def pixels():
        result = {}
        for t in shared:
            tid = t["target_id"]
            layers = client.call("texture_layers", target_id=tid)["layers"]
            for layer in layers:
                info = client.call("texture_layer_info", target_id=tid, layer_id=layer["layer_id"])
                result[tid, layer["layer_id"]] = info["pixel_sha256"]
        return result

    original = pixels()
    check("readable layers", all(any(k[0] == t["target_id"] for k in original) for t in shared))
    for key, value in [("NormalMapWeight", "NaN"), ("NormalMapWeight", "1.01"), ("NormalMapWeight", "-0.01"),
                       ("ShadeColor", "#12345678"), ("Color", "2,0,0"), ("ZWrite", "0")]:
        reject("hair_material_set", f"reject {key} {value}", material_id=material, key=key, value=value)
    reject("hair_material_copy", "reject unsupported mode", material_id=material, mode="other")
    reject("hair_material_copy", "reject duplicate width map", material_id=material, mode="outline")
    reject("hair_group_material", "reject missing group", material_id=material, group_id="missing")
    reject("hair_texture_prepare", "reject missing material", material_id="missing")
    for name, rest in [("hair_material_set", {"key": "NormalMapWeight", "value": "0.4"}),
                       ("hair_material_copy", {"mode": "keep"}), ("hair_texture_prepare", {}),
                       ("hair_group_material", {"group_id": group})]:
        reject(name, f"{name} stale revision", material_id=material, expected_revision=revision-1, **rest)
    for name, rest in [("hair_texture_prepare", {}), ("hair_group_material", {"group_id": group})]:
        result = client.call(name, material_id=material, expected_revision=revision, **rest)
        check(f"{name} no-op", result["changed"] is False and result["revision"] == revision)
    check("appearance and revision unchanged", client.call("hair_appearance") == before)
    check("group assignments preserved", client.call("hair_list")["groups"] == groups)
    check("all layer hashes unchanged", original == pixels())


if __name__ == "__main__":
    main()
