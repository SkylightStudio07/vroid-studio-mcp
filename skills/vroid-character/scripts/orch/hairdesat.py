"""Pull hair material colours and main textures toward neutral: hairdesat.py <factor 0..1 chroma kept> [tag]."""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vc
from PIL import Image
W = "G:/Unity/vroid-studio-mcp/run/game/texture-workspace/round16/"
def desat(rgb, f):
    rgb = np.asarray(rgb, float); y = (rgb * [0.299, 0.587, 0.114]).sum(-1, keepdims=True)
    return y + (rgb - y) * f
if __name__ == "__main__":
    f = float(sys.argv[1]); tag = sys.argv[2] if len(sys.argv) > 2 else "d"
    ap = vc.text("hair_appearance")
    for m in ap["materials"]:
        for p in m["parameters"]:
            if p["key"] in ("Color", "ShadeColor"):
                c = np.clip(desat(p["value"][:3], f), 0, 1)
                hx = "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in c)
                r = vc.text("hair_material_set", material_id=m["material_id"], key=p["key"], value=hx, expected_revision=vc.text("hair_appearance")["revision"])
                print(m["material_id"][:4], p["key"], hx, str(r)[:80])
    t = vc.text("texture_targets", section="Hairstyle")
    for x in t["targets"]:
        if "MainTexture" not in x["keys"]: continue
        for l in vc.text("texture_layers", target_id=x["target_id"])["layers"]:
            src = W + "%s-%s-in.png" % (tag, x["material_id"][:4]); dst = W + "%s-%s-out.png" % (tag, x["material_id"][:4])
            for q in (src, dst):
                if os.path.exists(q): os.remove(q)
            vc.text("texture_export", target_id=x["target_id"], layer_id=l["layer_id"], output_path=src)
            a = np.array(Image.open(src).convert("RGBA")); b = a.copy()
            b[..., :3] = np.clip(np.round(desat(a[..., :3], f)), 0, 255)
            Image.fromarray(b).save(dst)
            rev = vc.text("texture_layer_info", target_id=x["target_id"], layer_id=l["layer_id"])["revision"]
            r = vc.text("texture_import", target_id=x["target_id"], layer_id=l["layer_id"], input_path=dst, expected_revision=rev)
            print(x["material_id"][:4], "texture", str(r)[:60])
