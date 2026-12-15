"""Supervisor captures: fixed cameras, one contact sheet per round."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); import vc
from PIL import Image, ImageDraw
VIEWS = [("face", "front"), ("face", "threequarter_left"), ("face", "left"), ("face", "threequarter_right"),
         ("upper", "front"), ("upper", "back"), ("body", "front"), ("body", "back")]
def main(out):
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    tiles = []
    for region, angle in VIEWS:
        vc.text("camera", action="frame", region=region, angle=angle)
        f = out / f"{region}-{angle}.png"; vc.shot(str(f))
        im = Image.open(f).convert("RGB"); s = im.height
        im = im.crop((im.width // 2 - s // 2, 0, im.width // 2 + s // 2, s)); im.save(f)
        t = im.resize((512, 512)); ImageDraw.Draw(t).text((6, 6), f"{region} {angle}", fill="red"); tiles.append(t)
    sheet = Image.new("RGB", (2048, 1024), "white")
    for i, t in enumerate(tiles): sheet.paste(t, ((i % 4) * 512, (i // 4) * 512))
    sheet.save(out / "contact.png"); print(out / "contact.png")
main(sys.argv[1])
