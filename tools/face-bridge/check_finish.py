"""Reopen the Headset surface pass and render an independent reflection control."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from finish import HAIR, prepare, verify
from PIL import Image
from search_fit import render
from style import Glb, load


def check(source, folder):
    path = folder / "Finish.vrm"
    report = load(folder / "checks.json")
    cfg = report["profile"]
    for file, key in [(source, "sourceSha256"), (path, "sha256")]:
        if hashlib.sha256(file.read_bytes()).hexdigest() != report[key]:
            raise ValueError("Unexpected file: " + str(file))
    original, output = Glb(source), Glb(path)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        jobs = prepare(Glb(source), cfg, root)
        count = verify(original, output, jobs)
        if count != report["verifiedPanelTriangles"]:
            raise ValueError("Triangle count changed")
        for job in jobs:
            if job["group"] in HAIR:
                for i in job["indices"]:
                    toon = output.json["materials"][i]["extensions"][
                        "VRMC_materials_mtoon"
                    ]
                    toon["matcapFactor"] = [0, 0, 0]
        base, control = root / "baseline.vrm", root / "control.vrm"
        original.save(base)
        output.save(control)
        camera = cfg["camera"]
        render(
            camera, root, "control", [base, control], camera["views"], stdout=sys.stderr
        )
        stats = {}
        for view in camera["views"]:

            def pixels(model, view=view):
                with Image.open(str(model) + "." + view + ".png") as image:
                    return np.asarray(image.convert("RGB"), dtype=np.int16)

            after = pixels(path)
            delta = np.abs(after - pixels(control))
            stats[view] = {
                "changedPixels": int((after != pixels(base)).any(axis=2).sum()),
                "reflectionPixels": int(delta.any(axis=2).sum()),
                "peakDifference": int(delta.max()),
            }
        for key in ("hair", "back", "cuff", "cloth"):
            if not stats[key]["changedPixels"]:
                raise ValueError("Missing change in " + key)
        if cfg["matcap"] and not all(
            stats[k]["reflectionPixels"] for k in ("hair", "back")
        ):
            raise ValueError("Missing MToon reflection")
        return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.source, args.folder), indent=2))
