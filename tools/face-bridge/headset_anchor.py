"""Remove the extra eyelid shear from Headset 36 without rebuilding the face."""

import argparse
import json
from pathlib import Path

import numpy as np

from headset_deck import Glb, digest

SOURCES = {'905c9478abbed36f25562d4ed5ec4cc66fdb0bf0ab253865fa4636640e979716',
           '38e8995c7b0b2ec6da6ce28c0602b6a2f3fce2927da990943ea077cf4a48b340'}
# The append-only 35 build retained both original position/normal pairs.
ORBITS = [('VertexViewOrbitPlus', 859), ('VertexViewOrbitMinus', 861)]
CORNERS = {'screenRight': (1948, 1931), 'screenLeft': (2471, 2432)}
TIPS = {'screenRight': (3353, 3395), 'screenLeft': (3408, 3450)}


def measure(delta, pairs):
    result = {}
    for side, (inner, outer) in pairs.items():
        y = delta[[inner, outer], 1].astype(float)*1000
        result[side] = dict(innerYmm=y[0], outerYmm=y[1], slopeChangeMm=y[1]-y[0])
    return result


def audit(old, new):
    if not np.isfinite(new).all() or not np.array_equal(old[:, [0, 2]], new[:, [0, 2]]):
        raise ValueError('Changed lateral or depth correction')
    report = {}
    for label, pairs in [('canthi', CORNERS), ('lashTips', TIPS)]:
        result = measure(new, pairs)
        for v in result.values():
            if max(map(abs, v.values())) > .05:
                raise ValueError('Excess vertical drift at '+label)
        report[label] = dict(before=measure(old, pairs), after=result)
    report['maxRemovedYmm'] = float(np.max(np.abs(new[:, 1]-old[:, 1]))*1000)
    return report


def apply(model):
    face = model.json['meshes'][0]
    parts = face['primitives']
    names = face['extras']['targetNames']
    checks = {}
    for name, source in ORBITS:
        index = names.index(name)
        target = parts[0]['targets'][index]
        if any(p['targets'][index] != target for p in parts):
            raise ValueError('Inconsistent orbit streams')
        old, new = model.view(target['POSITION']), model.view(source)
        checks[name] = audit(old, new)
        for p in parts:
            p['targets'][index] = dict(POSITION=source, NORMAL=source+1)
    return checks


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('before', 'output', 'report'):
        ap.add_argument(key, type=Path)
    args = ap.parse_args()
    if digest(args.before) not in SOURCES:
        ap.error('Expected verified Headset 36')
    if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
        ap.error('Use distinct new output paths')
    model = Glb(args.before)
    checks = apply(model)
    model.save(args.output)
    check = Glb(args.output)
    if check.json != model.json or check.bin != Glb(args.before).bin:
        raise ValueError('Unexpected VRM readback or binary change')
    hashes = dict(before=digest(args.before), output=digest(args.output))
    args.report.write_text(json.dumps(dict(hashes=hashes, fullWeight=checks), indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
