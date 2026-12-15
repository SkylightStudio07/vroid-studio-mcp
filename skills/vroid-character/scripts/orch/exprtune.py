"""Try expression mixes: exprtune.py <outdir> '<json list of [name, category, {key: value}]>'. Edits the open model in memory."""
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); import vc
from raw import raw
from PIL import Image, ImageDraw
def cats(): return raw("expression_list")["result"]
def setv(cat, key, v):
    L = cats(); c = [x for x in L["categories"] if x["key"].endswith("." + cat)][0]
    part = [i for i, p in enumerate(c["parts"]) if any(q["key"] == key for q in p["parameters"])][0]
    raw(f"expression_set {c['key']} {part} {key} {v} {L['revision']}")
    got = [q["value"] for q in [x for x in cats()["categories"] if x["key"] == c["key"]][0]["parts"][part]["parameters"] if q["key"] == key][0]
    if abs(got - v) > 0.01: raise SystemExit(f"{cat}/{key}={v}: got {got}")
    return c["key"]
def shot(path, key):
    r = raw(f"expression_preview {key}")
    if not r.get("ok"): raise SystemExit(r)
    vc.text("camera", action="frame", region="face", angle="front"); vc.text("camera", action="zoom", value=5.5); vc.shot(str(path))
if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); tiles = []
    for name, cat, vals in json.loads(sys.argv[2]):
        for k, v in vals.items(): key = setv(cat, k, v)
        shot(out / f"{name}.png", key)
        t = Image.open(out / f"{name}.png").convert("RGB").crop((650, 1160, 1750, 1400)); ImageDraw.Draw(t).text((8, 8), name, fill="red"); tiles.append(t)
    raw("expression_preview reset")
    s = Image.new("RGB", (2200, 240 * -(-len(tiles) // 2)), "white")
    for i, t in enumerate(tiles): s.paste(t, ((i % 2) * 1100, (i // 2) * 240))
    s.save(out / "sheet.png"); print(out / "sheet.png")
