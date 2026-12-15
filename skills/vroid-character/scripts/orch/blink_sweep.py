"""Expression sweep: partial blink, winks and stock expressions. Edits the open model in memory only; reopen afterwards."""
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); import vc
from raw import raw
from PIL import Image, ImageDraw
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
L = raw("expression_list")["result"]; cats = L["categories"]; rev = L["revision"]
NEU = cats[0]["key"]; part = [i for i, p in enumerate(cats[0]["parts"]) if any(q["key"] == "Fcl_EYE_Close" for q in p["parameters"])][0]
print("categories:", [(c["label"], c["key"].split(".")[-1]) for c in cats])
def setp(key, v):
    global rev
    r = raw(f"expression_set {NEU} {part} {key} {v} {rev}")
    L = raw("expression_list")["result"]; rev = L["revision"]
    got = [q["value"] for q in L["categories"][0]["parts"][part]["parameters"] if q["key"] == key][0]
    if abs(got - v) > 0.01: raise SystemExit(f"set {key}={v}: got {got}; {r}")
tiles = []
def cap(name, key=NEU):
    r = raw(f"expression_preview {key}")
    if not r.get("ok"): print("preview failed", name, r); return
    vc.text("camera", action="frame", region="face", angle="front"); vc.text("camera", action="zoom", value=5.5)
    f = out / f"{name}.png"; vc.shot(str(f))
    t = Image.open(f).convert("RGB").crop((450, 603, 1950, 1447)).resize((750, 422)); ImageDraw.Draw(t).text((8, 8), name, fill="red"); tiles.append(t)
cap("close-000")
for v in (25, 50, 75, 100): setp("Fcl_EYE_Close", v); cap(f"close-{v:03d}")
setp("Fcl_EYE_Close", 0)
for k, n in (("Fcl_EYE_Close_L", "winkL"), ("Fcl_EYE_Close_R", "winkR")):
    for v in (50, 100): setp(k, v); cap(f"{n}-{v:03d}")
    setp(k, 0)
for c in cats[1:]: cap("expr-" + c["key"].split(".")[-1], c["key"])
raw("expression_preview reset")
cols = 4; rows = -(-len(tiles) // cols); sheet = Image.new("RGB", (750 * cols, 422 * rows), "white")
for i, t in enumerate(tiles): sheet.paste(t, ((i % cols) * 750, (i // cols) * 422))
sheet.save(out / "sheet.png"); print(out / "sheet.png", len(tiles))
