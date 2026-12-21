"""Capture matched color, material labels and pose evidence on a VRM copy."""

import argparse
import shutil
import subprocess
from pathlib import Path

from style import RENDER, load
from transfer import digest, write


def capture(source, camera, output, omit=()):
    config = load(camera)
    views = config["views"]
    if not isinstance(views["match"][9], dict):
        raise TypeError("Expected a fitted humanoid view")
    cfg = {
        "size": config["size"],
        "focus": config["focus"],
        "views": {k: views[k] for k in ("match", "hair")},
        "labelViews": ["match"],
    }
    if omit:
        cfg["omitForTest"] = list(omit)
    output.mkdir(exist_ok=False, parents=True)
    avatar = output / "source.vrm"
    shutil.copyfile(source, avatar)
    write(output / "camera.json", cfg)
    subprocess.run(
        ["node", str(RENDER / "render.mjs"), str(output / "camera.json"), str(avatar)],
        check=True,
        timeout=300,
    )
    files = [p for p in output.iterdir() if p.is_file()]
    write(
        output / "capture.json",
        {
            "schema": 1,
            "files": {p.name: digest(p) for p in files},
            "renderer": {
                k: digest(RENDER / k)
                for k in ("scene.js", "render.mjs", "package-lock.json")
            },
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "camera", "output"):
        p.add_argument(key, type=Path)
    p.add_argument(
        "--omit-for-test",
        action="append",
        default=[],
        help="Hide one exact material for a diagnostic render only",
    )
    a = p.parse_args()
    capture(a.source, a.camera, a.output, a.omit_for_test)
