// Offline QA for self-contained VRMs exported by the garment bridge.
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { resolve, extname } from 'node:path';
import { strict as assert } from 'node:assert';
import * as T from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { MeshBVH } from 'three-mesh-bvh';

// Geometry-only evaluation. Skip texture decode and reject external assets.
globalThis.self = globalThis;
globalThis.createImageBitmap = async () => ({ width: 1, height: 1, close() {} });
const manager = new T.LoadingManager();
manager.setURLModifier(url => {
  if (!url.startsWith('blob:')) throw new Error('Expected embedded data');
  return url;
});

function unpack(bytes) {
  assert(bytes.toString('ascii', 0, 4) === 'glTF' && bytes.readUInt32LE(4) === 2 &&
    bytes.readUInt32LE(8) === bytes.length && bytes.readUInt32LE(16) === 0x4e4f534a);
  const end = 20 + bytes.readUInt32LE(12);
  const doc = JSON.parse(bytes.toString('utf8', 20, end));
  assert(bytes.readUInt32LE(end + 4) === 0x004e4942 && end + 8 + bytes.readUInt32LE(end) === bytes.length);
  assert(doc.buffers.length === 1 && !doc.buffers[0].uri && !doc.images?.some(i => i.uri));
  return { doc, bin: bytes.subarray(end) };
}

function pack(doc, bin) {
  const json = Buffer.from(JSON.stringify(doc));
  const size = (json.length + 3) & ~3;
  const header = Buffer.alloc(20 + size, 32);
  [0x46546c67, 2, header.length + bin.length, size, 0x4e4f534a].forEach((v, i) => header.writeUInt32LE(v, 4*i));
  json.copy(header, 20);
  return Buffer.concat([header, bin]);
}

function tune(doc, extra, factor) {
  const ext = doc.extensions;
  const legacy = !!ext.VRM;
  const springs = legacy ? ext.VRM.secondaryAnimation.boneGroups : ext.VRMC_springBone.springs;
  let count = 0;
  for (const s of springs) {
    const name = legacy ? s.comment : s.name;
    if (!/^MCPCloth_\d+_\d+$/.test(name)) continue;
    const nodes = legacy ? s.bones : s.joints.map(j => j.node);
    assert(nodes.every((n, i) => doc.nodes[n].name === name + '_' + i));
    for (const joint of legacy ? [s] : s.joints.slice(0, -1)) {
      joint.hitRadius = Math.min(.065, joint.hitRadius + extra);
      joint[legacy ? 'stiffiness' : 'stiffness'] *= factor;
    }
    count++;
  }
  assert(count, 'No generated cloth chains');
  return count;
}

// Preserve the source triangle IDs for reviewing localized failures in Blender.
function surface(mesh, name) {
  const geo = new T.BufferGeometry();
  const ids = Array.from(new Set(mesh.geometry.index.array));
  const map = new Map(ids.map((v, i) => [v, i]));
  const positions = new T.BufferAttribute(new Float32Array(3 * ids.length), 3);
  geo.setAttribute('position', positions);
  geo.setIndex(Array.from(mesh.geometry.index.array, v => map.get(v)));
  const point = new T.Vector3();
  let bvh;
  function update() {
    ids.forEach((v, i) => {
      mesh.getVertexPosition(v, point).applyMatrix4(mesh.matrixWorld);
      positions.setXYZ(i, point.x, point.y, point.z);
    });
    if (bvh) bvh.refit();
    else bvh = new MeshBVH(geo, { indirect: true, maxLeafSize: 4 });
    return bvh;
  }
  update();
  return { name, bvh, update };
}

function drive(vrm, motion, t) {
  // rotateVRM0 turns the model around Y, including the normalized skeleton.
  const direction = vrm.meta.metaVersion === '0' ? -1 : 1;
  const angle = Math.PI * 2 * t;
  const phase = Math.sin(angle);
  const pulse = Math.sin(angle / 2) ** 2;
  const rotate = (name, x, z = 0) => vrm.humanoid.getNormalizedBoneNode(name).rotation.set(
    x * direction * Math.PI / 180, 0, z * direction * Math.PI / 180);
  for (const side of ['left', 'right']) {
    const sign = side === 'left' ? 1 : -1;
    const s = sign * phase;
    let hip = 0, knee = 0, arm = 0;
    if (motion === 'walk' || motion === 'run') {
      const run = motion === 'run';
      hip = -(run ? 50 : 25) * s - (run ? 13 : 4) * s*s;
      knee = (run ? 76 : 30) * Math.max(0, -sign * Math.cos(angle)) * Math.min(1, 6*t, 6*(1-t));
      arm = (run ? 36 : 20) * s;
    } else if (motion === 'sit') {
      hip = -90 * pulse;
      knee = 90 * pulse;
    } else if (motion === 'kick-' + side) {
      hip = -88 * pulse;
      knee = 50 * Math.max(0, phase);
    }
    rotate(side + 'UpperLeg', hip);
    rotate(side + 'LowerLeg', knee);
    rotate(side + 'UpperArm', arm, -65 * sign);
  }
  vrm.scene.updateMatrixWorld(true);
  vrm.update(1 / 60);
  vrm.scene.updateMatrixWorld(true);
}

async function evaluate(bytes) {
  const loader = new GLTFLoader(manager);
  loader.register(parser => new VRMLoaderPlugin(parser));
  const { parser, userData: { vrm } } = await loader.parseAsync(
    bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), '');
  VRMUtils.rotateVRM0(vrm);
  const panels = [], obstacles = [];
  const doc = parser.json;
  const tagged = p => doc.materials[p.material].extras?.MCPCloth != null;
  vrm.scene.traverse(o => {
    if (!o.isSkinnedMesh) return;
    const assoc = parser.associations.get(o);
    const primitives = doc.meshes[assoc.meshes].primitives;
    if (!primitives.some(tagged)) return;
    const p = primitives[assoc.primitives];
    const name = doc.materials[p.material].name.split(' ')[0];
    if (tagged(p)) panels.push(surface(o, name));
    else if (!/hair/i.test(name)) obstacles.push(surface(o, name));
  });
  assert(panels.length && obstacles.length, 'Expected a tagged panel and body or underlayer');
  const active = [...vrm.springBoneManager.joints].filter(j => j.bone.name.startsWith('MCPCloth_'));
  assert(active.length && active.every(j => j.colliderGroups.length), 'Cloth joints not active');
  const matrix = new T.Matrix4();
  const poses = {};
  let total = 0, peak = 0, samples = 0;
  for (const [name, frames] of Object.entries({ bind: 0, walk: 60, run: 42, sit: 90, 'kick-left': 54, 'kick-right': 54 })) {
    drive(vrm, name, 0);
    vrm.springBoneManager.reset();
    for (let i = 0; i < 30; i++) drive(vrm, name, 0);
    const counts = [];
    let worst = null;
    for (let frame = 0; frame <= frames; frame++) {
      drive(vrm, name, frame / (frames || 1));
      if (frame % 3) continue;
      for (const other of obstacles) other.update();
      let count = 0;
      const hits = {};
      for (const panel of panels) {
        panel.update();
        const ids = new Set();
        for (const other of obstacles) {
          panel.bvh.bvhcast(other.bvh, matrix, {
            intersectsTriangles(a, b, i) {
              if (a.intersectsTriangle(b)) ids.add(panel.bvh.resolveTriangleIndex(i));
              return false;
            }
          });
        }
        count += ids.size;
        if (ids.size) hits[panel.name] = [...ids].sort((a,b) => a-b);
      }
      if (!worst || count > worst.count) worst = { frame, count, hits };
      samples++;
      counts.push(count);
      total += count;
      peak = Math.max(peak, count);
    }
    poses[name] = { total: counts.reduce((a,b) => a+b), counts, worst };
  }
  VRMUtils.deepDispose(vrm.scene);
  return { total, peak, samples, poses };
}

// Only accept a lower total with no regression in any action total or action peak.
function improves(test, base) {
  return test.total < base.total && Object.entries(test.poses).every(([key, pose]) =>
    pose.total <= base.poses[key].total && pose.worst.count <= base.poses[key].worst.count);
}

async function main() {
  const [, , source, report, output] = process.argv;
  assert(source && report && extname(report) === '.json' && (!output || extname(output) === '.vrm'),
    'Usage: node check.mjs input.vrm new-report.json [new-candidate.vrm]');
  for (const path of [report, output].filter(Boolean)) assert(!existsSync(path), 'Already exists: ' + path);
  const bytes = readFileSync(source);
  const {doc, bin} = unpack(bytes);
  const before = await evaluate(bytes);
  const result = { sha256: createHash('sha256').update(bytes).digest('hex'), before, trials: [], selected: null };
  let best = before, candidate;
  const summary = test => Object.fromEntries(Object.entries(test.poses).map(([k,p]) => [k, p.total]));
  console.log('baseline', before.total, summary(before));
  if (output && before.total) {
    for (const [extra, factor] of [[.01, 1], [.022, 1], [.035, .8], [.045, .7], [.049, 1], [.04, 2.4], [.049, 2.8]]) {
      const copy = structuredClone(doc);
      tune(copy, extra, factor);
      const data = pack(copy, bin);
      const test = await evaluate(data);
      console.log('trial', extra, factor, test.total, summary(test));
      const accepted = improves(test, before);
      result.trials.push({ extra, factor, accepted, score: test.total, peak: test.peak, totals: summary(test) });
      if (test.total < best.total && accepted) {
        candidate = data;
        best = test;
        result.selected = { extra, factor };
        if (!best.total) break;
      }
    }
  }
  if (candidate) {
    result.after = best;
    result.outputSha256 = createHash('sha256').update(candidate).digest('hex');
    writeFileSync(output, candidate, {flag:'wx'});
  }
  writeFileSync(report, JSON.stringify(result, null, 2) + '\n', {flag:'wx'});
  console.log('samples', before.samples, 'total', before.total, '->', best.total,
    candidate ? resolve(output) : 'no VRM written');
}
await main();
