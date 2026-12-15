"""Silhouette tools for turnaround sheets: split, measure, compare. Needs numpy and Pillow."""
import argparse, json, pathlib, sys
import numpy as np
from PIL import Image

ROWS = 40


def mask(img, tol=28):
    a = np.asarray(img.convert("RGBA")).astype(np.int16)
    if (a[..., 3] < 250).mean() > 0.02:
        return a[..., 3] > 8
    c = np.concatenate([a[:6, :6, :3].reshape(-1, 3), a[:6, -6:, :3].reshape(-1, 3),
                        a[-6:, :6, :3].reshape(-1, 3), a[-6:, -6:, :3].reshape(-1, 3)])
    bg = np.median(c, axis=0)
    return np.abs(a[..., :3] - bg).max(axis=2) > tol


def bbox(m):
    ys, xs = np.where(m)
    if not len(ys):
        raise SystemExit("empty silhouette")
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def profile(m):
    x0, y0, x1, y1 = bbox(m)
    h = y1 - y0
    rows = []
    for i in range(ROWS):
        band = m[y0 + i * h // ROWS: y0 + max((i + 1) * h // ROWS, i * h // ROWS + 1), x0:x1]
        cols = np.where(band.any(axis=0))[0]
        rows.append(0.0 if not len(cols) else (cols.max() - cols.min() + 1) / h)
    return {"bbox": [int(v) for v in (x0, y0, x1, y1)], "height": int(h), "width": int(x1 - x0),
            "profile": [round(v, 4) for v in rows]}


def split(path, out, count, names):
    img = Image.open(path)
    m = mask(img)
    cols = m.any(axis=0)
    runs, start = [], None
    for x, v in enumerate(np.append(cols, False)):
        if v and start is None:
            start = x
        elif not v and start is not None:
            runs.append([start, x]); start = None
    while len(runs) > count:
        gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1)]
        i = int(np.argmin(gaps))
        runs[i] = [runs[i][0], runs.pop(i + 1)[1]]
    density = m.sum(axis=0)
    while len(runs) < count:
        i = max(range(len(runs)), key=lambda k: runs[k][1] - runs[k][0])
        x0, x1 = runs[i]
        q = (x1 - x0) // 4
        if q < 8:
            raise SystemExit(f"found {len(runs)} figures, expected {count}")
        cut = x0 + q + int(np.argmin(density[x0 + q:x1 - q]))
        runs[i:i + 1] = [[x0, cut], [cut, x1]]
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    cuts = [0] + [(runs[i][1] + runs[i + 1][0]) // 2 for i in range(count - 1)] + [img.width]
    files = []
    for i, n in enumerate(names):
        f = out / f"{n}.png"
        img.crop((cuts[i], 0, cuts[i + 1], img.height)).save(f)
        files.append(str(f))
    return files


def measure(views):
    data = {n: profile(mask(Image.open(p))) for n, p in views.items()}
    hs = [d["height"] for d in data.values()]
    checks = {"height_spread": round((max(hs) - min(hs)) / max(hs), 4)}
    if "front" in data and "back" in data:
        f, b = np.array(data["front"]["profile"]), np.array(data["back"]["profile"])
        checks["front_back_profile_diff"] = round(float(np.abs(f - b).mean()), 4)
        checks["front_back_worst_row"] = int(np.abs(f - b).argmax())
    ok = checks["height_spread"] <= 0.02 and checks.get("front_back_profile_diff", 0) <= 0.02
    return {"ok": bool(ok), "checks": checks, "limits": {"height_spread": 0.02, "front_back_profile_diff": 0.02},
            "views": data}


def fit(img, height):
    m = mask(img)
    x0, y0, x1, y1 = bbox(m)
    s = height / (y1 - y0)
    size = (max(1, round((x1 - x0) * s)), height)
    rgba = img.convert("RGBA").crop((x0, y0, x1, y1)).resize(size, Image.LANCZOS)
    mm = Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8)).resize(size, Image.NEAREST)
    return rgba, np.asarray(mm) > 127


def centre(arr, width, fill):
    pad = width - arr.shape[1]
    l = pad // 2
    shape = [(0, 0), (l, pad - l)] + [(0, 0)] * (arr.ndim - 2)
    return np.pad(arr, shape, constant_values=fill)


def compare(ref, render, out, height=1024):
    a, ma = fit(Image.open(ref), height)
    b, mb = fit(Image.open(render), height)
    w = max(a.width, b.width) + 16
    ma, mb = centre(ma, w, False), centre(mb, w, False)
    white = lambda im: Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
    a, b = centre(np.asarray(white(a)), w, 255), centre(np.asarray(white(b)), w, 255)
    diff = np.full((height, w, 3), 255, np.uint8)
    diff[ma & mb] = (200, 200, 200)
    diff[ma & ~mb] = (220, 40, 40)
    diff[~ma & mb] = (40, 80, 220)
    overlay = ((a.astype(np.uint16) + b) // 2).astype(np.uint8)
    Image.fromarray(np.concatenate([a, b, overlay, diff], axis=1)).save(out)
    rows = np.abs(ma.sum(1).astype(float) - mb.sum(1)) / height
    return {"iou": round(float((ma & mb).sum() / (ma | mb).sum()), 4),
            "reference_only": round(float((ma & ~mb).sum() / ma.sum()), 4),
            "render_only": round(float((~ma & mb).sum() / ma.sum()), 4),
            "worst_height_fraction": round(float(rows.argmax() / height), 3),
            "panels": "reference | render | overlay | diff (red = reference only, blue = render only)",
            "output": str(out)}


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("split"); a.add_argument("sheet"); a.add_argument("--out", required=True)
    a.add_argument("--names", default="front,side,back,quarter")
    a = s.add_parser("measure"); a.add_argument("views", nargs="+", help="name=path")
    a = s.add_parser("compare"); a.add_argument("reference"); a.add_argument("render"); a.add_argument("--out", required=True)
    a = p.parse_args()
    if a.cmd == "split":
        names = a.names.split(",")
        r = {"files": split(a.sheet, a.out, len(names), names)}
    elif a.cmd == "measure":
        r = measure(dict(v.split("=", 1) for v in a.views))
    else:
        r = compare(a.reference, a.render, a.out)
    print(json.dumps(r, indent=1))
    sys.exit(0 if r.get("ok", True) else 1)


if __name__ == "__main__":
    main()
