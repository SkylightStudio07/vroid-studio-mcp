"""Read-only eye checker.
  eyecheck.py snapshot <dir>      capture (x5), jitter, iris-crossing check, Face fingerprint -> <dir>/report.json
  eyecheck.py compare <base> <cand>   what changed in the approved Face data and in the eye render
  eyecheck.py selftest <dir>      synthetic line through the iris must be reported, the clean frame must pass
Never writes to the model. The camera and the selected category do move."""
import sys, io, json, base64, hashlib, pathlib
import numpy as np, scipy.ndimage as nd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); import vc
from PIL import Image
W = vc.texture_workspace()
SKIP = {'얼굴 세트', '눈 세트', '입 안', '페이스 페인팅', '표정 편집'}

def grab():
    r = vc.call('screenshot')
    return [np.asarray(Image.open(io.BytesIO(base64.b64decode(c['data']))).convert('RGB')) for c in r['content'] if c['type'] == 'image'][0]

def frame():
    vc.text('camera', action='frame', region='face', angle='front'); vc.text('camera', action='zoom', value=5.5)

def iris_mask(M):
    M = M.astype(int); R, G, B = M[..., 0], M[..., 1], M[..., 2]
    return (R > 150) & (R - G > 45) & (R - B > 25) & (G < 185)

def eyes(M):
    """Per eye: iris box and the columns where a dark run lies between iris pixels (a line through the iris)."""
    iris = nd.binary_opening(iris_mask(M), iterations=2); lab, n = nd.label(iris)
    sizes = nd.sum(iris, lab, range(1, n + 1)); order = [i + 1 for i in np.argsort(sizes)[::-1] if sizes[i] > 3000][:6]
    dark = (M.max(axis=2) < 115) & ~iris_mask(M)
    blobs = []
    for i in order:
        ys, xs = np.where(lab == i)
        if xs.min() < M.shape[1] // 2 + 60 and xs.max() > M.shape[1] // 2 - 60: continue  # mouth
        blobs.append((xs.min(), xs.max(), ys.min(), ys.max(), i))
    mid = M.shape[1] // 2; out = []
    for side, sel in (('image_left', lambda b: (b[0] + b[1]) / 2 < mid), ('image_right', lambda b: (b[0] + b[1]) / 2 >= mid)):
        bs = [b for b in blobs if sel(b)]
        if not bs: out.append(dict(side=side, found=False)); continue
        x0, x1, y0, y1 = min(b[0] for b in bs), max(b[1] for b in bs), min(b[2] for b in bs), max(b[3] for b in bs)
        own = np.isin(lab, [b[4] for b in bs]); cross = np.zeros(x1 - x0 + 1, bool); rows = []
        for k, x in enumerate(range(x0, x1 + 1)):
            col_i = own[y0:y1 + 1, x]; col_d = dark[y0:y1 + 1, x]
            idx = np.where(col_i)[0]
            if len(idx) < 2: continue
            seg = col_d[idx[0]:idx[-1] + 1]; l, m = nd.label(seg)
            for j in range(1, m + 1):
                p = np.where(l == j)[0]
                if len(p) >= 3: cross[k] = True; rows.append(y0 + idx[0] + int(p.mean()))
        l, m = nd.label(cross); longest = int(max([(l == j).sum() for j in range(1, m + 1)], default=0))
        w = int(x1 - x0 + 1)
        out.append(dict(side=side, found=True, iris_box=[int(x0), int(y0), int(x1), int(y1)], iris_w=w, iris_h=int(y1 - y0 + 1),
                        iris_px=int(iris[y0:y1 + 1, x0:x1 + 1].sum()), cross_cols=int(cross.sum()), cross_longest=longest,
                        cross_frac=round(longest / w, 3), cross_y=int(np.median(rows)) if rows else None,
                        line_through_iris=bool(longest / w > 0.15)))
    return out

def fingerprint():
    fp = {'params': {}, 'textures': {}}
    for c in vc.text('categories', section='Face')['categories']:
        if c['name'] in SKIP or not (c['params'] or c['colors']): continue
        e = vc.text('enter', section='Face', category=c['name'])
        for p in e.get('params', e.get('parameters', [])):
            fp['params'][p.get('path') or f"{c['name']}/{p.get('label')}"] = p.get('value')
    for t in vc.text('texture_targets', section='Face')['targets']:
        for L in vc.text('texture_layers', target_id=t['target_id'])['layers']:
            f = W + 'eyecheck-tmp.png'
            pathlib.Path(f).unlink(missing_ok=True)
            r = vc.text('texture_export', target_id=t['target_id'], layer_id=L['layer_id'], output_path=f)
            if not pathlib.Path(f).exists(): raise SystemExit(f'texture_export failed: {r}')
            a = np.asarray(Image.open(f).convert('RGBA'))
            fp['textures'][f"{t['group_type'].split('.')[-1]}#{len([k for k in fp['textures'] if k.startswith(t['group_type'].split('.')[-1])])}"] = hashlib.sha256(a.tobytes()).hexdigest()[:16]
    return fp

def snapshot(out, n=5):
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    fp = fingerprint(); frame(); shots = [grab() for _ in range(n)]
    Image.fromarray(shots[0]).save(out / 'front.png')
    d = [np.abs(s.astype(int) - shots[0].astype(int)).max(axis=2) for s in shots[1:]]
    jitter = dict(frames=n, max_changed_px=int(max((x > 0).sum() for x in d)), max_delta=int(max(x.max() for x in d)))
    rep = dict(state=vc.text('state'), jitter=jitter, eyes=eyes(shots[0]), fingerprint=fp)
    (out / 'report.json').write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(jitter=jitter, eyes=rep['eyes'], params=len(fp['params']), textures=len(fp['textures'])), ensure_ascii=False, indent=1))

def compare(a, b):
    A, B = (json.loads((pathlib.Path(x) / 'report.json').read_text(encoding='utf-8')) for x in (a, b))
    pa, pb = A['fingerprint']['params'], B['fingerprint']['params']; ta, tb = A['fingerprint']['textures'], B['fingerprint']['textures']
    params = {k: [pa.get(k), pb.get(k)] for k in sorted(set(pa) | set(pb)) if pa.get(k) != pb.get(k)}
    tex = {k: [ta.get(k), tb.get(k)] for k in sorted(set(ta) | set(tb)) if ta.get(k) != tb.get(k)}
    Ma, Mb = (np.asarray(Image.open(pathlib.Path(x) / 'front.png').convert('RGB')).astype(int) for x in (a, b))
    tol = max(A['jitter']['max_delta'], B['jitter']['max_delta']) + 2; diff = np.abs(Ma - Mb).max(axis=2) > tol
    render = []
    for e in A['eyes']:
        if not e.get('found'): continue
        x0, y0, x1, y1 = e['iris_box']; mx, my = (x1 - x0) // 2, (y1 - y0) // 2
        box = (max(x0 - mx, 0), max(y0 - my, 0), x1 + mx, y1 + my); reg = diff[box[1]:box[3], box[0]:box[2]]
        render.append(dict(side=e['side'], box=list(map(int, box)), changed_frac=round(float(reg.mean()), 4)))
    vis = Image.fromarray(np.where(diff[..., None], np.array([255, 0, 0]), (Mb * 0.5 + 127).astype(int)).astype(np.uint8))
    vis.save(pathlib.Path(b) / 'diff-vs-base.png')
    detected = all(len(r['eyes']) == 2 and all(e.get('found') for e in r['eyes']) for r in (A, B))
    rep = dict(iris_detection='inspect_boxes' if detected else 'unverified',
               face_data_changed=bool(params or tex), params_changed=params, textures_changed=tex, tolerance=tol,
               eye_render=render, eyes_base=[{k: e.get(k) for k in ('side', 'iris_px', 'line_through_iris')} for e in A['eyes']],
               eyes_cand=[{k: e.get(k) for k in ('side', 'iris_px', 'line_through_iris')} for e in B['eyes']])
    (pathlib.Path(b) / 'compare.json').write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(rep, ensure_ascii=False, indent=1))

def selftest(d):
    M = np.asarray(Image.open(pathlib.Path(d) / 'front.png').convert('RGB')).copy(); clean = eyes(M)
    if not all(e.get('found') for e in clean):
        raise SystemExit('Unverified: calibrate iris color and pixel thresholds on this frame')
    e = clean[0]; x0, y0, x1, y1 = e['iris_box']; yc = (y0 + y1) // 2 + 20
    M[yc - 4:yc + 4, x0 - 30:x1 + 30] = [70, 35, 30]; Image.fromarray(M).save(pathlib.Path(d) / 'selftest-line.png'); bad = eyes(M)
    ok = all(x.get('found') for x in bad) and not any(x['line_through_iris'] for x in clean) and bad[0]['line_through_iris'] and not bad[1]['line_through_iris']
    print(json.dumps(dict(clean=[x['cross_frac'] for x in clean], injected=[x.get('cross_frac') for x in bad], selftest_pass=ok)))
    if not ok:
        raise SystemExit(1)

if __name__ == '__main__':
    {'snapshot': snapshot, 'compare': compare, 'selftest': selftest}[sys.argv[1]](*sys.argv[2:])
