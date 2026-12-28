"""Exercise the real preview pass on an open, still model. Writes only to a new output directory."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

from api_tests import Fail, Harness


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--toon', action='store_true', help='Include all Stage 45 groups on a supported model')
    parser.add_argument('--mcp', default='http://127.0.0.1:17891/mcp')
    args = parser.parse_args()
    h = Harness('127.0.0.1:17890', args.mcp, '', 60)

    def grade(name, **fields):
        return json.loads(h.tool_ok('shader_preview', {'preset': name, **fields}))

    def capture(name):
        last = None
        count = 0
        for _ in range(12):
            _, doc = h.tool_raw('screenshot', {'mode': 'inline'})
            data = base64.b64decode(next(x['data'] for x in doc['result']['content'] if x['type'] == 'image'))
            count = count+1 if last == data else 1
            last = data
            if count == 3 and len(data) > 20000:
                (args.output/(name+'.png')).write_bytes(data)
                return hashlib.sha256(data).hexdigest()
        raise Fail('Empty or unstable frame '+name)

    old = grade('status')
    if not old['installed'] or old['active']:
        raise Fail('Expected the installed preview bundle with the effect off')
    args.output.mkdir()
    hashes = {'before': capture('before')}
    try:
        for preset in ('studio', 'dusk', 'night'):
            state = grade(preset, strength=1)
            if state['camera'] != 'NormalLayerCamera' or not state['preview_hash']:
                raise Fail(str(state))
            hashes[preset] = capture(preset)
        for bad in [{'preset': 'night', 'strength': 1.1}, {'preset': 'off', 'strength': .2}, {'preset': 'raw'}]:
            if not h.tool_text('shader_preview', bad)[0]:
                raise Fail('Accepted invalid request')
        if capture('afterInvalid') != hashes['night']:
            raise Fail('Invalid request changed the effect')
        grade('night', strength=.35)
        hashes['mix'] = capture('mix')
        if args.toon:
            for name in ('skin', 'hair', 'fabric', 'toon'):
                state = grade(name)
                slots = state['slots']
                if not state['active'] or any(bool(n) != (name in (k, 'toon')) for k, n in slots.items()):
                    raise Fail(str(state))
                hashes[name] = capture(name)
            grade('toon', strength=.45)
            hashes['partial'] = capture('partial')
            grade('studio')
            if capture('backToGrade') != hashes['studio']:
                raise Fail('Toon pass survived a preset change')
        if len(set(hashes.values())) != len(hashes):
            raise Fail('Expected distinct grades and strength')
    finally:
        grade('off')
    hashes['restored'] = capture('restored')
    if hashes['restored'] != hashes['before'] or grade('status')['active']:
        raise Fail('Failed to restore the original frame')
    (args.output/'results.json').write_text(json.dumps(hashes, indent=2), encoding='utf8')
    print('CINEMA_PREVIEW_SUCCESS')


if __name__ == '__main__':
    main()
