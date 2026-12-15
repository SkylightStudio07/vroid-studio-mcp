"""Live clothing color checks on a fresh stock model. Start at the main menu."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comfy-bridge"))
from vroid_client import VroidClient


def run(out):
    out = out.resolve()
    out.mkdir(parents=True)
    client = VroidClient("http://127.0.0.1:17891/mcp")
    call = client.call
    assert not call("state")["in_edit"]
    call("create", gender="female")
    categories = call("categories", section="Outfit")["categories"]

    def tab(index):
        return dict(section="Outfit", category=categories[index]["name"])

    def colors(index):
        params = call("enter", **tab(index), view="keep")["parameters"]
        return {p["path"]: p["value"] for p in params if p["kind"] == "color"}

    hashes = {}

    def shot(name, region="upper"):
        call("camera", action="frame", region=region, angle="front")
        data = client.stable_preview()
        (out / (name + ".png")).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
        print(name, hashes[name], flush=True)
        return hashes[name]

    original = colors(1)
    other = colors(2)
    assert len(original) == categories[1]["colors"] == 2
    main, shade = (next(k for k in original if k.endswith("/" + name)) for name in ("Main Color", "Shade Color"))
    before = shot("before")
    bad = client.rpc("tools/call", dict(name="set_param", arguments=dict(**tab(1), index=shade, value="#123")))
    assert bad.get("isError") and colors(1) == original
    call("set_param", **tab(1), index=main, value="#87A6CE")
    assert colors(1) == {**original, main: "#87A6CE"}
    lit = shot("lit")
    call("set_param", **tab(1), index=shade, value="#7E393C")
    changed = colors(1)
    assert changed == {main: "#87A6CE", shade: "#7E393C"} and colors(2) == other
    both = shot("both")
    assert len({before, lit, both}) == 3
    for path in (main, shade):
        call("set_param", **tab(1), index=path, value=original[path])
    assert shot("restored") == before
    call("set_param", **tab(1), index=shade, value="#7E393C")
    assert not colors(8)
    socks = call("presets", **tab(8))
    knee = next(p for p in socks if p["index"] == 17)  # 2.14 stock white ribbed knee socks
    call("select_preset", **tab(8), index=knee["index"])
    group = "TransferableGroupType.N00.Level1.Socks"
    call("texture_prepare", group_type=group, expected_revision=call("texture_targets")["revision"])
    sock = next(k for k in colors(8) if k.endswith("/Overlay/Shade Color"))
    plain = shot("plain", "legs")
    call("set_param", **tab(8), index=sock, value="#CCCCCC")
    tinted = shot("tinted", "legs")
    diff = ImageChops.difference(*(Image.open(out / (name + ".png")).convert("RGB") for name in ("plain", "tinted")))
    assert sum(diff.convert("L").histogram()[6:]) > 1000 and colors(8)[sock] == "#CCCCCC"
    path = str(out / "stock.vroid")
    call("save", path=path)
    call("main_menu")
    call("open", path=path)
    assert colors(1) == {**original, shade: "#7E393C"} and colors(2) == other
    assert colors(8)[sock] == "#CCCCCC" and shot("reopened", "legs") == tinted
    call("select_preset", **tab(8), index=0)
    assert not colors(8)
    call("main_menu")
    (out / "result.json").write_text(json.dumps(dict(original=original, changed=changed, hashes=hashes), indent=2),
                                    encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
