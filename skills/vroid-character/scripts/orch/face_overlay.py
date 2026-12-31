"""Register fixed portrait captures to reviewed art. Emit a local SVG review and measurements."""
import argparse
import base64
import hashlib
import html
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image

LANDMARKS = ("eye_left", "eye_right", "nose", "mouth")
COLORS = {"reference": "#ab245a", "baseline": "#935807", "candidate": "#006b72"}


def validate_anchors(p):
    if p.shape != (4, 2) or not np.isfinite(p).all():
        raise ValueError("Need both eyes, nose and mouth as finite (x,y) pairs")
    if p[0, 0] >= p[1, 0] or p[3, 1] <= p[:2, 1].mean():
        raise ValueError("Check screen eye order and mouth position")
    if np.linalg.matrix_rank(p - p.mean(0)) != 2:
        raise ValueError("Degenerate landmark layout")


def align(source, target):
    """Least-squares rotation, translation and uniform scale in image coordinates."""
    source, target = (np.asarray(p, float) for p in (source, target))
    validate_anchors(source)
    validate_anchors(target)
    x, y = (p - p.mean(0) for p in (source, target))
    denom = (x * x).sum()
    a = (x * y).sum() / denom
    b = (x[:, 0] @ y[:, 1] - x[:, 1] @ y[:, 0]) / denom
    if math.hypot(a, b) < 1e-9:
        raise ValueError("Degenerate transform")
    mat = np.array([[a, b], [-b, a]])
    return np.vstack((mat, target.mean(0) - source.mean(0) @ mat))


def transform(points, matrix):
    return np.asarray(points) @ matrix[:2] + matrix[2]


def points(data, size):
    p = np.asarray(data, float)
    if (p.ndim != 2 or p.shape[1] != 2 or len(p) < 2 or not np.isfinite(p).all()
            or (p < 0).any() or (p >= size).any()):
        raise ValueError(f"Invalid points for {size}")
    return p


def polyline(segments, size, matrix):
    # Each segment is one visible arc. Never interpolate across a missing section.
    arcs = []
    for segment in segments:
        p = transform(points(segment, size), matrix)
        if np.any(np.diff(p[:, 1]) <= 0) or (arcs and arcs[-1][-1, 1] >= p[0, 1]):
            raise ValueError("Order visible arcs top to bottom, with no overlap after alignment")
        arcs.append(p)
    return arcs


def at_y(arcs, y):
    for p in arcs:
        if p[0, 1] <= y <= p[-1, 1]:
            return float(np.interp(y, p[:, 1], p[:, 0]))
    return None


def normal_gap(source, other, y, sign):
    """Intersect the local outward normal with the visible model segments."""
    for arc in source:
        if not arc[0, 1] <= y <= arc[-1, 1]:
            continue
        idx = max(1, arc[:, 1].searchsorted(y))
        start, end = arc[idx - 1], arc[idx]
        dx, dy = end - start
        direction = sign * np.array([dy, -dx]) / math.hypot(dx, dy)
        origin = np.array([at_y([arc], y), y])
        hits = []
        for path in other:
            for p, q in zip(path, path[1:]):
                system = np.column_stack([direction, p - q])
                if abs(np.linalg.det(system)) < 1e-9:
                    continue
                distance, fraction = np.linalg.solve(system, p - origin)
                if -1e-8 <= fraction <= 1 + 1e-8:
                    hits.append(float(distance))
        return min(hits, key=abs, default=None)
    return None


def photo(root, record):
    path = root / record["image"]
    with Image.open(path) as im:
        if im.format not in ("PNG", "JPEG") or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Use single-frame PNG or JPEG captures")
        size, mime = im.size, im.get_format_mimetype()
    data = path.read_bytes()
    info = {"sha256": hashlib.sha256(data).hexdigest(), "size": size}
    if record.get("sha256", info["sha256"]) != info["sha256"]:
        raise ValueError(f"Stale image annotation: {path}")
    return info, f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def svg_layer(role, matrix, photo, size, anchors, arcs):
    width, height = size
    coords = " ".join(f"{v:.9g}" for v in matrix.ravel())
    color = COLORS[role]
    paths = []
    for group in arcs.values():
        for p in group:
            pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in p)
            paths.append(f'<polyline points="{pts}"/>')
    pins = "".join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4"/>' for x, y in anchors)
    return (f'<image class="photo {role}" width="{width}" height="{height}" '
            f'transform="matrix({coords})" href="{photo}"/>',
            f'<g class="marks {role}" fill="none" stroke="{color}" stroke-width="2.7" '
            f'vector-effect="non-scaling-stroke">{"".join(paths)}{pins}</g>')


def analyze(view, root):
    roles = ["reference", "baseline"]
    if "candidate" in view:
        roles.append("candidate")
    if view["authority"] not in ("primary", "inferred", "secondary"):
        raise ValueError("Declare primary, secondary or inferred art")
    if not view["camera"] or not view["notes"].strip():
        raise ValueError("Record camera settings and visibility/pose limits")
    info, anchors, photos = {}, {}, {}
    for role in roles:
        item = view[role]
        info[role], photos[role] = photo(root, item)
        anchors[role] = points([item["anchors"][k] for k in LANDMARKS], info[role]["size"])
        validate_anchors(anchors[role])
    if info["baseline"]["size"] != info[roles[-1]]["size"]:
        raise ValueError("Keep the same capture size and crop across models")
    ref = anchors["reference"]
    distance = float(np.linalg.norm(ref[0] - ref[1]))
    fit = align(anchors["baseline"], ref)
    matrices = {r: (np.eye(3, 2) if r == "reference" else fit) for r in roles}
    report = dict(camera=view["camera"], authority=view["authority"], notes=view["notes"],
                  matrix=fit.tolist(), scale=float(np.linalg.norm(fit[0])),
                  rollDeg=math.degrees(math.atan2(fit[0, 1], fit[0, 0])),
                  eyeSpanPx=distance, inputs=info, measurements={})
    traces, pictures, lines = {}, [], []
    for role in roles:
        item = view[role]
        size, matrix = info[role]["size"], matrices[role]
        mapped = transform(anchors[role], matrix)
        delta = mapped - ref
        info[role].update(residualPx=dict(zip(LANDMARKS, delta.tolist())),
                          rmsPx=float(np.sqrt((delta ** 2).sum(1).mean())))
        traces[role] = {key: polyline(value, size, matrix) for key, value in item["arcs"].items()}
        pic, paths = svg_layer(role, matrix, photos[role], size, mapped, traces[role])
        pictures.append(pic)
        lines.append(paths)
    rows = []
    for key, spec in view["samples"].items():
        side = spec["edge"]
        if side not in ("left", "right"):
            raise ValueError("Use screen left or right")
        sign = -1 if side == "left" else 1
        measures = report["measurements"][key] = []
        for y in spec["rows"]:
            if not 0 <= y < info["reference"]["size"][1]:
                raise ValueError("Row outside reference")
            xs = {r: at_y(traces[r][key], y) for r in roles}
            row = {"y": y, "x": xs, "outwardPx": {}, "normalPx": {}, "eyeSpanPercent": {}}
            cells = []
            for role in roles[1:]:
                delta = None
                if xs["reference"] is not None and xs[role] is not None:
                    delta = sign * (xs[role] - xs["reference"])
                row["outwardPx"][role] = delta
                row["eyeSpanPercent"][role] = None if delta is None else 100 * delta / distance
                gap = normal_gap(traces["reference"][key], traces[role][key], y, sign) if delta is not None else None
                row["normalPx"][role] = gap
                cells.append("—" if gap is None else f"{gap:+.1f}")
            measures.append(row)
            rows.append([key, str(y), *cells])
    if not any(all(value is not None for value in row["normalPx"].values())
               for group in report["measurements"].values() for row in group):
        raise ValueError("No shared visible samples")
    width, height = info["reference"]["size"]
    svg = f'<svg viewBox="0 0 {width} {height}">{"".join(pictures + lines)}</svg>'
    return report, svg, rows

def table(rows):
    return "<table>" + "".join("<tr>" + "".join(
        f"<td>{html.escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows) + "</table>"


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Face contour review</title>
<style>
*{box-sizing:border-box}body{font:15px/1.45 system-ui;color:#263040;background:#f5f4f2;margin:auto;max-width:1220px;padding:20px}
h1,h2{margin:0 0 10px;font-weight:650}h2{font-size:18px}p{margin:6px 0 12px}header{position:sticky;top:0;background:#f5f4f2;padding:12px 0;z-index:1}
button{background:white;border:1px solid #b6b3b0;padding:8px 13px;border-radius:7px;cursor:pointer;color:inherit}
button[aria-pressed=true]{background:#263040;color:white}label{display:inline-block;margin-left:10px}
article{background:white;padding:18px;display:grid;grid-template-columns:1.35fr 1fr;gap:22px;border-radius:14px;margin-bottom:16px}
svg{width:100%;background:white;border-radius:8px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;margin-bottom:14px}
td{padding:3px 6px;border-bottom:1px solid #eee;text-align:right}td:first-child{text-align:left}tr:first-child{background:#eceff3;font-weight:600}
.photo{opacity:0}body[data-photo=reference] .photo.reference,body[data-photo=baseline] .photo.baseline,body[data-photo=candidate] .photo.candidate{opacity:1}
body[data-photo=mix] .photo.reference{opacity:1}body[data-photo=mix] .photo.last{opacity:var(--alpha,.5)}
.marks.baseline{stroke-dasharray:7 4}.marks.reference{stroke-width:4}.marks.candidate{stroke-width:3}
@media(max-width:800px){article{display:block}header{position:static}body{padding:8px}}
</style><body data-photo="reference"><h1>Face contour review</h1>
<p>Contour distance along the reference normal, in reference pixels. Positive is outward. Negative is inward. A dash means unmeasured.</p>
<header>CONTROLS</header>SECTIONS
<script>
const choose=mode=>{document.body.dataset.photo=mode;document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.value===mode))}
document.querySelectorAll('button').forEach(b=>b.onclick=()=>choose(b.value))
document.querySelectorAll('[data-line]').forEach(b=>b.onchange=()=>document.querySelectorAll('.marks.'+b.dataset.line).forEach(g=>g.style.display=b.checked?'':'none'))
document.querySelector('input[type=range]').oninput=e=>{choose('mix');document.body.style.setProperty('--alpha',e.target.value/100)}
choose('reference')
</script></body></html>"""


def run(manifest, output, baseline=None):
    spec = json.loads(manifest.read_text(encoding="utf8"))
    views = spec["views"]
    if not views or len({"candidate" in v for v in views.values()}) != 1:
        raise ValueError("Use a consistent set of roles in all views")
    roles = list(COLORS) if "candidate" in next(iter(views.values())) else list(COLORS)[:2]
    previous = {}
    if "candidate" in roles:
        if not baseline:
            raise ValueError("Candidate review requires --baseline pointing to the first evidence directory")
        previous = json.loads((baseline / "annotations.json").read_text(encoding="utf8"))["views"]
        if previous.keys() != views.keys() or any("candidate" in v for v in previous.values()):
            raise ValueError("Use the same views as the baseline-only pass")
    buttons = " ".join(f'<button value="{r}">{r.title()}</button>' for r in [*roles, "mix"])
    buttons += '<label>Blend <input type="range" value="50"></label>'
    buttons += "".join(f'<label style="color:{COLORS[r]}"><input type="checkbox" data-line="{r}" checked>{r.title()}</label>' for r in roles)
    sections, reports = [], {}
    for name, view in views.items():
        report, svg, rows = analyze(view, manifest.parent)
        if previous:
            prior = previous[name]
            if any(view[k] != prior[k] for k in ("authority", "camera", "samples")):
                raise ValueError("Camera, authority or samples changed since baseline")
            for role in ("reference", "baseline"):
                if (report["inputs"][role]["sha256"] != prior[role]["sha256"]
                        or any(view[role][k] != prior[role][k] for k in ("anchors", "arcs"))):
                    raise ValueError(f"Repeat baseline review after changing {name} {role}")
        reports[name] = report
        svg = svg.replace('class="photo ' + roles[-1] + '"', 'class="photo ' + roles[-1] + ' last"')
        landmarks = [["Anchor error", *[r.title() for r in roles[1:]]]]
        for key in LANDMARKS:
            landmarks.append([key, *[f"{math.hypot(*report['inputs'][r]['residualPx'][key]):.1f}" for r in roles[1:]]])
        sections.append(f'<article>{svg}<div><h2>{html.escape(name)} · {report["authority"]}</h2>'
                        f'<p>{html.escape(view["notes"])}</p>{table(landmarks)}'
                        f'{table([["Edge", "Row", *landmarks[0][1:]], *rows])}</div></article>')
    output.mkdir(parents=True, exist_ok=False)
    (output / "overlay.html").write_text(PAGE.replace("CONTROLS", buttons).replace("SECTIONS", "".join(sections)), encoding="utf8")
    (output / "measurements.json").write_text(json.dumps(reports, indent=2, allow_nan=False), encoding="utf8")
    for name, view in views.items():
        for role in roles:
            item = view[role]
            item["sha256"] = reports[name]["inputs"][role]["sha256"]
            path = (manifest.parent / item["image"]).resolve()
            try:
                item["image"] = os.path.relpath(path, output)
            except ValueError:  # Different Windows volumes
                item["image"] = str(path)
    (output / "annotations.json").write_text(json.dumps(spec, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="New evidence directory")
    parser.add_argument("--baseline", type=Path, help="Baseline evidence directory for candidate review")
    args = parser.parse_args()
    run(args.manifest, args.output, args.baseline)
