"""Compare two matched, frozen VRM captures to reviewed illustration regions."""

import argparse
import shutil
from pathlib import Path

import numpy as np
from cel import FACE, eye_guard, pixels
from fit_reference import Glb
from PIL import Image
from scipy import ndimage
from skimage.color import deltaE_ciede2000, rgb2lab
from skimage.draw import polygon2mask
from style import load
from transfer import digest, write

PREFIX = "source.vrm."
MIN_AREA = 128


def image(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA"))


class View:
    def __init__(self, folder):
        self.folder = folder
        self.record = load(folder / "capture.json")
        required = ["source.vrm", "camera.json"] + [
            PREFIX + n
            for n in (
                "labels.json",
                "match.png",
                "match.ids.png",
                "match.bones.json",
                "hair.png",
            )
        ]
        if self.record["schema"] != 1 or any(
            digest(folder / n) != self.record["files"][n] for n in required
        ):
            raise ValueError("Capture changed after rendering")
        self.config = load(folder / "camera.json")
        self.omit = self.config.pop("omitForTest", [])
        self.model = Glb(folder / "source.vrm")
        self.labels = load(folder / (PREFIX + "labels.json"))
        self.bones = load(folder / (PREFIX + "match.bones.json"))
        labels = image(folder / (PREFIX + "match.ids.png"))
        self.ids = labels[:, :, 0]
        self.rgb = image(folder / (PREFIX + "match.png"))[:, :, :3]
        expected = np.where(self.ids > 0, 255, 0)
        if (
            self.rgb.shape[:2] != self.ids.shape
            or not self.ids.any()
            or self.ids.max() > len(self.labels)
            or not np.array_equal(expected, labels[:, :, 1])
            or labels[:, :, 2].any()
        ):
            raise ValueError("Empty or invalid material ID pass")
        if list(self.ids.shape[::-1]) != self.config["size"] or self.rgb.std() < 1:
            raise ValueError("Invalid camera frame")

    def mask(self, names):
        return np.isin(
            self.ids, [i for i, n in enumerate(self.labels, 1) if n in names]
        )


def integrity(a, b):
    problems = []
    for field in (
        "meshes",
        "skins",
        "nodes",
        "animations",
        "extensions",
        "accessors",
        "samplers",
        "scenes",
        "scene",
    ):
        if a.json.get(field) != b.json.get(field):
            problems.append(field)
    for field in ("bufferViews", "textures", "images"):
        original = a.json.get(field, [])
        if b.json.get(field, [])[: len(original)] != original:
            problems.append(field)
    if not b.bin.startswith(a.bin):
        problems.append("original buffer prefix")

    def mats(m):
        return {v["name"]: i for i, v in enumerate(m.json["materials"])}

    left, right = mats(a), mats(b)
    if left != right:
        problems.append("material slots")
    if len(left) != len(a.json["materials"]) or len(right) != len(b.json["materials"]):
        problems.append("ambiguous materials")
    for name, i in left.items():
        if name == FACE:
            if name not in right:
                problems.append("missing face")
                continue
            try:
                eye_guard(pixels(a, i), pixels(b, right[name]))
            except ValueError:
                problems.append("protected eye pixels")
        elif (
            "_EYE " in name
            or "FaceEyeline" in name
            or "FaceBrow" in name
            or "FaceMouth" in name
        ) and (
            name not in right
            or a.json["materials"][i] != b.json["materials"][right[name]]
        ):
            problems.append(name)
    if FACE not in left or not any("FaceEyeline" in n for n in left):
        problems.append("unrecognized face")
    return problems


def box(shape, xy):
    x, y, u, v = xy
    if not (0 <= x < u <= shape[1] and 0 <= y < v <= shape[0]):
        raise ValueError("Invalid scope")
    out = np.zeros(shape, bool)
    out[y:v, x:u] = True
    return out


def poly(shape, rings):
    mask = np.zeros(shape, bool)
    for flat in rings:
        xy = np.asarray(flat, float).reshape(-1, 2)
        if len(xy) < 3 or not np.isfinite(xy).all():
            raise ValueError("Invalid polygon")
        mask |= polygon2mask(shape, xy[:, ::-1])
    return mask


def region_masks(art, views, spec, valid):
    roi = box(valid.shape, spec["scope"]) & valid & ~poly(valid.shape, spec["exclude"])
    ref = roi & art & poly(valid.shape, spec["include"])
    if ref.sum() < MIN_AREA:
        raise ValueError("Empty reference region")
    return [ref] + [v.mask(spec["materials"]) & roi for v in views]


def contour(a, b):
    if not a.any() or not b.any():
        return None
    x = a ^ ndimage.binary_erosion(a)
    y = b ^ ndimage.binary_erosion(b)
    if np.array_equal(x, y):
        return 0.0
    bounds = ndimage.find_objects(x | y, max_label=1)[0]
    x, y = x[bounds], y[bounds]
    return round(
        float(
            (
                ndimage.distance_transform_edt(~x)[y].mean()
                + ndimage.distance_transform_edt(~y)[x].mean()
            )
            / 2
        ),
        2,
    )


def fraction(n, d):
    return round(float(n) / float(d), 5) if d else None


def coverage(masks, required=False):
    ref, old, new = masks
    if not ref.any():
        raise ValueError("Empty reference")
    rows = []
    for m in (old, new):
        rows.append(
            {
                "area": int(m.sum()),
                "recall": fraction((m & ref).sum(), ref.sum()),
                "extra": int((m & ~ref).sum()),
                "iou": fraction((ref & m).sum(), (ref | m).sum()),
                "edgePx": contour(m, ref),
            }
        )
    lost = int((old & ~new).sum())
    flags = []
    if required and not new.any():
        flags.append("missing")
    if lost >= max(12, 0.03 * old.sum()):
        flags.append("lost")
    if required and new.any() and not (new & ref).any():
        flags.append("displaced")
    return {
        "views": rows,
        "lost": lost,
        "gained": int((new & ~old).sum()),
        "reference": int(ref.sum()),
        "flags": flags,
    }


def photometry(colors, masks):
    common = np.logical_and.reduce(masks)
    result = {"common": int(common.sum()), "color": None}
    if common.sum() < max(MIN_AREA, 0.05 * masks[0].sum()):
        return result
    labs = [rgb2lab(c[common].astype(float) / 255) for c in colors]
    # Same pixels and exposure across all three images.
    rows = []
    for lab in labs:
        l = lab[:, 0]
        delta = deltaE_ciede2000(labs[0], lab)
        lum = np.zeros(common.shape)
        lum[common] = l
        interior = ndimage.binary_erosion(common)
        slope = np.hypot(*np.gradient(lum))[interior]
        rows.append(
            {
                "medianDE": round(float(np.median(delta)), 3),
                "p90DE": round(float(np.percentile(delta, 90)), 3),
                "lightSpread": round(float(np.ptp(np.percentile(l, [10, 90]))), 2),
                "chroma": round(
                    float(np.median(np.linalg.norm(lab[:, 1:], axis=1))), 2
                ),
                "shadowShare": fraction(
                    (l < np.percentile(labs[0][:, 0], 25)).sum(), len(l)
                ),
                "edgeP90": round(float(np.percentile(slope, 90)), 2)
                if len(slope)
                else None,
            }
        )
    result["color"] = rows
    result["renderChange"] = round(
        float(np.mean(deltaE_ciede2000(labs[1], labs[2]))), 3
    )
    return result


def scan_edges(masks, scope):
    x, y, u, v = scope
    curves = []
    for m in masks:
        r = m[y:v, x:u]
        curves.append(
            np.where(r.any(0), len(r) - 1 - np.argmax(r[::-1], axis=0), np.nan)
        )
    keep = np.isfinite(curves).all(0)
    return {
        "columns": int(keep.sum()),
        "width": u - x,
        "maePx": [
            round(float(np.abs(c[keep] - curves[0][keep]).mean()), 2)
            for c in curves[1:]
        ]
        if keep.sum() >= 8
        else None,
    }


def glints(colors, masks, scope):
    x, y, u, v = scope
    data = []
    for rgb, m in zip(colors, masks, strict=True):
        l = rgb2lab(rgb[y:v, x:u] / 255)[:, :, 0]
        valid = m[y:v, x:u]
        if valid.sum() < MIN_AREA:
            data.append(None)
            continue
        bright = (l > np.median(l[valid]) + 7) & valid
        widths = bright.sum(0)
        data.append(
            {
                "litColumns": fraction((widths > 0).sum(), valid.any(0).sum()),
                "widthPx": float(np.median(widths[widths > 0])) if bright.any() else 0,
            }
        )
    return data


def encode(mask):
    # Horizontal runs for offline canvas overlays. No reference pixels are modified.
    yy, xx = np.where(np.diff(np.pad(mask, ((0, 0), (1, 1))), axis=1))
    return np.column_stack([xx[::2], yy[::2], xx[1::2] - xx[::2]]).ravel().tolist()


def landmarks(view, marks):
    errors = {
        name: round(float(np.linalg.norm(np.subtract(view.bones[name], target))), 3)
        for name, target in marks.items()
    }
    if not errors or not np.isfinite(list(errors.values())).all():
        raise ValueError("Bad landmarks")
    mean = float(np.mean(list(errors.values())))
    return {
        "meanPx": round(mean, 2),
        "heightFraction": fraction(mean, view.ids.shape[0]),
        "points": errors,
    }


def compare(profile, art, baseline, candidate, folder):
    cfg = load(profile)
    if cfg["version"] != 1 or digest(art) != cfg["artSha256"]:
        raise ValueError("Wrong reference version")
    rgba = image(art)
    views = [View(p) for p in (baseline, candidate)]
    left, right = views
    if (
        left.config != right.config
        or left.record["renderer"] != right.record["renderer"]
    ):
        raise ValueError("Camera, pose or renderer changed")
    if cfg["size"] != left.config["size"] or list(rgba.shape[:2][::-1]) != cfg["size"]:
        raise ValueError("Image size mismatch")
    if left.omit:
        raise ValueError("Test omission on baseline")
    expected = {name for spec in cfg["regions"].values() for name in spec["materials"]}
    if not expected.issubset(left.labels):
        raise ValueError("Reference profile does not match the baseline materials")
    if cfg["case"] == "Basic" and any("Nightstick" in n for n in left.labels):
        raise ValueError("Use the Stage profile for a baton baseline")
    fg = rgba[:, :, 3] >= 128
    if fg.all() or not fg.any():
        raise ValueError("Expected transparent art")
    valid = ~poly(fg.shape, [e["polygon"] for e in cfg["ignore"]])
    masks = {"body": [fg & valid] + [(v.ids != 0) & valid for v in views]}
    colors = [rgba[:, :, :3]] + [v.rgb for v in views]
    entries = {"body": coverage(masks["body"])}
    for name, spec in cfg["regions"].items():
        ms = region_masks(fg, views, spec, valid)
        masks[name] = ms
        record = coverage(ms, spec.get("required", False))
        x, y, u, w = spec["scope"]
        record.update(
            photometry([c[y:w, x:u] for c in colors], [m[y:w, x:u] for m in ms])
        )
        if "band" in spec:
            record["glints"] = glints(colors, ms, spec["band"])
        if record["color"] is None:
            record["flags"].append("thin")
        entries[name] = record
    issues = integrity(left.model, right.model)
    pose = [landmarks(v, cfg["marks"]) for v in views]
    if any(
        np.linalg.norm(np.subtract(left.bones[k], right.bones[k])) > 0.5
        for k in cfg["marks"]
    ):
        issues.append("projected landmarks drifted")
    result = {
        "case": cfg["case"],
        "version": 1,
        "size": cfg["size"],
        "art": digest(art),
        "profile": digest(profile),
        "captures": [v.record for v in views],
        "ignore": cfg["ignore"],
        "diagnosticOmissions": right.omit,
        "integrity": issues,
        "pose": pose,
        "regions": entries,
        "jaw": scan_edges(masks["face"], cfg["jaw"]),
        "bangs": scan_edges(masks["hair"], cfg["bangs"]),
    }
    folder.mkdir(exist_ok=False, parents=True)
    write(folder / "metrics.json", result)
    write(
        folder / "mask-runs.json",
        {name: [encode(m) for m in ms] for name, ms in masks.items()},
    )
    shutil.copyfile(art, folder / "art.png")
    for tag, v in zip(("before", "after"), views, strict=True):
        for view in ("match", "hair"):
            shutil.copyfile(
                v.folder / (PREFIX + view + ".png"),
                folder / (tag + "-" + view + ".png"),
            )
    print(
        cfg["case"],
        "integrity",
        issues,
        "flags",
        {k: v["flags"] for k, v in entries.items() if v["flags"]},
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("profile", "art", "baseline", "candidate", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = compare(args.profile, args.art, args.baseline, args.candidate, args.output)
    if result["integrity"]:
        raise SystemExit(2)
