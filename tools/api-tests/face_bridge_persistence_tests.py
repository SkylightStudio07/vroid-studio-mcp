"""Verify an embedded face package survives engine sweeps and carrier replacement.

Needs a model that already embeds a package. Works on a copy; the source file is not written.
Category labels are language-bound, so pass them as shown by `categories`.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'comfy-bridge'))
from vroid_client import VroidClient


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',required=True)
    p.add_argument('--face-paint-category',required=True)
    p.add_argument('--hair-category',required=True,help='any Hairstyle tab that returns the global colors')
    p.add_argument('--output',default='run/qa/face-bridge-persistence')
    args=p.parse_args()
    root=Path(args.output).resolve()/uuid.uuid4().hex
    root.mkdir(parents=True)
    work=root/'work.vroid'
    shutil.copyfile(args.model,work)
    c=VroidClient('http://127.0.0.1:17891/mcp')
    checks=[]

    def check(name,condition,detail=None):
        checks.append({'name':name,'passed':bool(condition),'detail':detail})
        (root/'result.json').write_text(json.dumps(checks,indent=2,default=str))
        assert condition,(name,detail)
        print('PASS',name,flush=True)

    def reopen(path):
        if c.call('state')['in_edit']:
            c.call('main_menu')
        c.call('open',path=str(path))
        return c.call('face_bridge_status')

    status=reopen(work)
    digest=status['sha256']
    check('fixture embeds an active package',status['stored'] and status['active'],status)

    def live(label):
        s=c.call('face_bridge_status')
        check(label,s['stored'] and s['active'] and s['sha256']==digest and s['active_sha256']==digest,s)
        return s

    def paint(index):
        c.call('select_preset',section='Face',category=args.face_paint_category,index=index)

    def hair(path,value):
        c.call('enter',section='Hairstyle',category=args.hair_category)
        c.call('set_param',section='Hairstyle',category=args.hair_category,index=path,value=value)

    globals_=c.call('enter',section='Hairstyle',category=args.hair_category).get('globals') or []
    colors={g['path']:g['value'] for g in globals_}
    check('hair tab exposes global colors',{'Hairstyle/Main','Hairstyle/Emission'}<=set(colors),colors)
    for path in ('Hairstyle/Main','Hairstyle/Emission'):
        before=c.call('face_bridge_status')['sweeps_survived']
        hair(path,'#3366CC')
        s=live('kept after '+path)
        check('engine sweep was intercepted for '+path,s['sweeps_survived']>before,s['sweeps_survived'])
        hair(path,colors[path])
        live('kept after restoring '+path)

    carried=c.call('face_bridge_status')['carried']
    paint(1)
    check('package carried to the new face paint',live('kept after face paint preset')['carried']==carried+1)
    c.call('save',path=str(root/'painted.vroid'))
    reopen(root/'painted.vroid')
    live('preset change survives save and reopen')
    paint(0)
    live('kept after clearing face paint')
    c.call('save',path=str(root/'cleared.vroid'))
    reopen(root/'cleared.vroid')
    live('cleared face paint survives save and reopen')
    hair('Hairstyle/Main','#3366CC')
    live('kept after a sweep on the fallback carrier')
    paint(2)
    s=live('kept after selecting a face paint again')

    removed=c.call('face_restore',expected_revision=s['revision'])
    check('face_restore removes the package',not removed['stored'] and not removed['active'],removed)
    paint(1)
    s=c.call('face_bridge_status')
    check('removed package is not resurrected',not s['stored'] and not s['active'],s)
    c.call('main_menu')
    print(f'{len(checks)} passed; evidence: {root}')


if __name__=='__main__':
    main()
