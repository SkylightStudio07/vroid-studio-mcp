"""Publish a local report. Keep the HTML beside its case subdirectories."""

import argparse
import json
import re
from pathlib import Path

from style import load
from transfer import digest


def publish(root, manifest):
    entries = []
    for row in manifest:
        key = row["path"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            raise ValueError("Invalid case folder")
        folder = root / key
        metrics = load(folder / "metrics.json")
        if digest(folder / "art.png") != metrics["art"]:
            raise ValueError("Changed report reference")
        for prefix, source in zip(
            ("before", "after"), metrics["captures"], strict=True
        ):
            for view in ("match", "hair"):
                png = folder / f"{prefix}-{view}.png"
                if digest(png) != source["files"][f"source.vrm.{view}.png"]:
                    raise ValueError(f"Changed report render: {png}")
        runs = load(folder / "mask-runs.json")
        entry = {**row, "metrics": metrics, "runs": runs}
        entry["diagnostic"] = bool(metrics["diagnosticOmissions"]) or row.get(
            "diagnostic", False
        )
        entry["unity"] = all(
            (folder / (k + ".png")).is_file() for k in ("unity-before", "unity-after")
        )
        entries.append(entry)
    if not entries:
        raise ValueError("No comparisons")
    html = (Path(__file__).parent / "likeness" / "review.html").read_text(
        encoding="utf8"
    )
    data = json.dumps(
        entries, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    with (root / "Review.html").open("x", encoding="utf8") as f:
        f.write(html.replace("__REPORTS__", data))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    file = p.parse_args().manifest
    publish(file.parent, load(file))
