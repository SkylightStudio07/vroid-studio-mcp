import { Vector3 } from 'three';

// Preserve all chunks verbatim except the shared face positions. Refuse edits
// that would require changing the GLB layout or POSITION bounds.
export function sculptedFile({buffer, mesh, rest, position}) {
  const header = new DataView(buffer);
  const size = header.getUint32(12,true);
  const start = 28+size;
  if (header.getUint32(0,true)!==0x46546c67 || header.getUint32(24+size,true)!==0x004e4942)
    throw Error('GLB 형식이 필요합니다.');
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,size)));
  const copy = buffer.slice(0);
  const part = mesh.primitives[0];
  const id = part.attributes.POSITION;
  const entry = doc.accessors[id];
  if (!doc.extensions?.VRMC_vrm || !entry.min || !entry.max || mesh.primitives.some(
      p=>p.attributes.POSITION!==id || p.targets?.length!==part.targets?.length ||
      p.targets?.some((t,i)=>t.POSITION!==part.targets[i].POSITION)))
    throw Error('공유 표정 버퍼를 쓰는 VRM 1.0 파일이 필요합니다.');
  function accessor(index, vector) {
    const a = doc.accessors[index];
    const view = doc.bufferViews[a.bufferView];
    const Type = vector ? Float32Array : ({5121:Uint8Array,5123:Uint16Array,5125:Uint32Array})[a.componentType];
    const count = a.count*(vector?3:1);
    const bytes = Type && Type.BYTES_PER_ELEMENT;
    if (!Type || a.sparse || view.buffer!==0 || (vector && (a.componentType!==5126 || a.type!=='VEC3' || count!==rest.length)) ||
        (!vector && a.type!=='SCALAR') || (view.byteStride && view.byteStride!==bytes*(vector?3:1)) ||
        (a.byteOffset||0)+count*bytes>view.byteLength)
      throw Error('지원하지 않는 정점 버퍼입니다.');
    return new Type(copy,start+(view.byteOffset||0)+(a.byteOffset||0),count);
  }
  const output = accessor(id,true);
  const changed = new Set();
  const next = position.array;
  for(let i=0;i<output.length;i++) {
    if (output[i]!==rest[i]) throw Error('원본 정점 버퍼가 일치하지 않습니다.');
    if (next[i]===rest[i]) continue;
    if (!Number.isFinite(next[i]) || next[i]<=entry.min[i%3] || next[i]>=entry.max[i%3] ||
        rest[i]===entry.min[i%3] || rest[i]===entry.max[i%3])
      throw Error('얼굴 경계를 벗어납니다. 이동량을 줄이세요.');
    changed.add(Math.floor(i/3));
  }
  if (!changed.size) throw Error('저장할 변경이 없습니다.');
  const tris=[];
  for(const p of mesh.primitives) {
    const indices=accessor(p.indices,false);
    for(let i=0;i<indices.length;i+=3) {
      const a=indices[i], b=indices[i+1], c=indices[i+2];
      if(changed.has(a)||changed.has(b)||changed.has(c)) tris.push([a*3,b*3,c*3]);
    }
  }
  const x=new Vector3(), y=new Vector3(), z=new Vector3(), d=new Vector3();
  const before=new Vector3(), after=new Vector3();
  for(const morph of [null,...part.targets]) {
    const delta = morph && accessor(morph.POSITION,true);
    function point(out, data, offset) {
      out.fromArray(data,offset);
      if(delta)out.add(d.fromArray(delta,offset));
    }
    for(const [a,b,c] of tris) {
      function normal(out,data) {
        point(x,data,a);point(y,data,b);point(z,data,c);
        out.crossVectors(y.sub(x),z.sub(x));
      }
      normal(before,rest);normal(after,next);
      if (before.lengthSq()>1e-18 && before.dot(after)<=0)
        throw Error('표정에서 면이 뒤집힙니다. 이동량을 줄이거나 영향 반경을 늘리세요.');
    }
  }
  output.set(next);
  return new Blob([copy],{type:'model/gltf-binary'});
}
