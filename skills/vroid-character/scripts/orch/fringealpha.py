"""Scale fringe transparency on blended hair materials: fringealpha.py <k: fraction of transparency kept> <shot.png>. Uses a-<mat>-out.png as source."""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vc
from PIL import Image
W = "G:/Unity/vroid-studio-mcp/run/game/texture-workspace/round16/"
k = float(sys.argv[1])
blend = {m["material_id"] for m in vc.text("hair_appearance")["materials"] if m.get("blend")}
for x in vc.text("texture_targets", section="Hairstyle")["targets"]:
    if x["material_id"] not in blend or "MainTexture" not in x["keys"]: continue
    l = vc.text("texture_layers", target_id=x["target_id"])["layers"][0]
    a = np.array(Image.open(W + "a-%s-out.png" % x["material_id"][:4])).astype(float)
    a[..., 3] = np.round(255 - (255 - a[..., 3]) * k)
    dst = W + "f%s-%s.png" % (sys.argv[1], x["material_id"][:4]); Image.fromarray(a.astype(np.uint8)).save(dst)
    rev = vc.text("texture_layer_info", target_id=x["target_id"], layer_id=l["layer_id"])["revision"]
    print(x["material_id"][:4], str(vc.text("texture_import", target_id=x["target_id"], layer_id=l["layer_id"], input_path=dst, expected_revision=rev, alpha_mode="replace"))[:50])
vc.text("camera", action="frame", region="face", angle="front"); vc.text("camera", action="zoom", value=5.5); vc.shot(sys.argv[2])
