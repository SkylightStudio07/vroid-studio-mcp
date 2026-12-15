"""Stock garment bridge test. Start the prepared editor at the main menu."""
import argparse
import json
from pathlib import Path

import numpy as np

from body_accessory_tests import fixture, read_probe, VroidClient
from merge_face import Glb, merge


def run(out):
    out = out.resolve()
    out.mkdir(parents=True)
    client = VroidClient("http://127.0.0.1:17891/mcp")
    call = client.call
    assert not call("state")["in_edit"]
    call("create", gender="female")
    pkg = fixture(read_probe(call, "hair_body_probe"))
    part = pkg["additions"].pop()
    pkg["additions"] = [part]
    del pkg["export_springs"]
    part["shade_rgb"] = [.91, .92, .94]
    part["skin"] = dict(bones=["J_Bip_C_UpperChest", "J_Bip_C_Chest"],
                        joints=[[0, 1, 0, 0]] * 4, weights=[[.75, .25, 0, 0]] * 4,
                        export_rest_world=part["base_world"])
    path = Path(call("texture_targets")["workspace_root"]) / "face-bridge" / (out.name + ".json")
    path.parent.mkdir(exist_ok=True)
    args = dict(input_path=str(path), expected_revision=call("face_bridge_status")["revision"])
    for field, bad in (("weights", [[1, .25, 0, 0]] * 4), ("joints", [[0, 2, 0, 0]] * 4)):
        original = part["skin"][field]
        part["skin"][field] = bad
        path.write_text(json.dumps(pkg))
        result = client.rpc("tools/call", dict(name="face_import", arguments=args))
        assert result.get("isError") and "FACE_PACKAGE_GEOMETRY" in str(result), result
        part["skin"][field] = original
    path.write_text(json.dumps(pkg))
    call("face_import", **args)
    path.rename(out / "fixture.json")
    file = str(out / "stock.vroid")
    call("save", path=file)
    call("camera", action="frame", region="upper")
    before = client.stable_preview()
    call("main_menu")
    call("open", path=file)
    call("camera", action="frame", region="upper")
    assert before == client.stable_preview()
    probe = call("face_probe")["probe_path"]
    extra = next(r for r in json.loads(Path(probe).read_bytes())["renderers"] if r["name"] == "MCPFaceBridge.Details")
    assert all(w == [.75, .25, 0, 0] for j, w in extra["weights"])
    results = []
    for fmt in ("vrm0", "vrm1"):
        native = out / (fmt + ".vrm")
        dest = out / (fmt + "-merged.vrm")
        call("vrm_export", format=fmt, title="Stock", author="Test", output_path=str(native))
        results.append(merge(native, out / "fixture.json", probe, dest))
        g = Glb(dest)
        attr = g.json["meshes"][-1]["primitives"][0]["attributes"]
        np.testing.assert_allclose(g.view(attr["WEIGHTS_0"]), part["skin"]["weights"])
        if fmt == "vrm0":
            prop = g.json["extensions"]["VRM"]["materialProperties"][-1]
            assert prop["vectorProperties"]["_ShadeColor"][:3] == part["shade_rgb"]
        else:
            mat = g.json["materials"][-1]["extensions"]["VRMC_materials_mtoon"]
            assert all(0 < v < 1 for v in mat["shadeColorFactor"])
    (out / "passed.json").write_text(json.dumps(results, indent=2))
    call("main_menu")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
