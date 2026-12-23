"""Bake Headset 21's portable nose and upper cheek coloring on a verified 20c copy."""

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fit_reference import Glb
from lines import apply, raw, rgba, slots, verify
from style import RENDER
from transfer import digest, write

PARENTS = {
    "75a858a16a36c7e62651d89d46ce607db17f9e883af6f728885adaf5ff437557",
    "fabdaa0d8a19f429511b2d2331f08f5af0ea79d4debcc46f3e73c19925a718f3",
}


def validate(old, new):
    if (
        old.shape != (1024, 1024, 4)
        or old.shape != new.shape
        or not np.array_equal(old[:, :, 3], new[:, :, 3])
    ):
        raise ValueError("Invalid skin coverage")
    y, x = np.nonzero(np.any(old != new, axis=2))
    x, y = x - 511.5, y - 679.5
    nose = (x / 26) ** 2 + (y / 35) ** 2 <= 1
    cheeks = ((abs(x) - 151) / 88) ** 2 + ((y + 20) / 49) ** 2 <= 1
    if not (nose | cheeks).all() or not nose.any() or not cheeks.any():
        raise ValueError("Unexpected face edit")
    patch = np.s_[665:697, 499:524, 1]
    if new[patch].min() <= old[patch].min() or np.ptp(new[patch]) < 20:
        raise ValueError("Nose contrast outside intended range")
    return {
        "nosePixels": int(nose.sum()),
        "cheekPixels": int(cheeks.sum()),
        "minGreen": [int(img[patch].min()) for img in (old, new)],
    }


def build(source, out):
    if out.exists():
        raise FileExistsError(out)
    if digest(source) not in PARENTS:
        raise ValueError("Expected a Headset 20c portrait")
    m = Glb(source)
    i = m.json["meshes"][0]["primitives"][2]["material"]
    material = m.json["materials"][i]
    indices = {s["index"] for s in slots(material, "midface")}
    if len(indices) != 1 or "_Face_00_SKIN" not in material["name"]:
        raise ValueError("Unexpected skin")
    idx = indices.pop()
    jobs = [{"group": "midface", "indices": [i], "uniforms": {}, "original": idx}]
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        (tmp / f"{i}.png").write_bytes(raw(m, idx))
        write(tmp / "jobs.json", {"controls": {}, "jobs": jobs})
        subprocess.run(
            ["node", str(RENDER / "finish.mjs"), str(tmp)], check=True, timeout=180
        )
        records = apply(m, tmp, jobs, {})
        file = tmp / "Portrait.vrm"
        m.save(file)
        old, new = Glb(source), Glb(file)
        verify(old, new, records)
        checks = validate(rgba(raw(old, idx)), rgba(raw(new, records[0]["new"])))
        out.mkdir(parents=True)
        (out / file.name).write_bytes(file.read_bytes())
        write(
            out / "midface.json",
            {
                "source": digest(source),
                "result": digest(file),
                "shader": digest(RENDER / "midface.frag"),
                "layers": records,
                "checks": checks,
            },
        )
        print(out, checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.source, args.out)
