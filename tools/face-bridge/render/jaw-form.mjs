// Orthographic inspection of the neutral face, independently of the VRM materials.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {crc32,deflateSync} from 'node:zlib';
import {BufferAttribute,BufferGeometry,Vector3} from 'three';

const [source,preview,out]=process.argv.slice(2);
const bytes=readFileSync(source);
const patch=JSON.parse(readFileSync(preview,'utf8'));
if(createHash('sha256').update(bytes).digest('hex')!==patch.sha256) throw Error('Jaw source mismatch');
const size=bytes.readUInt32LE(12),model=JSON.parse(bytes.subarray(20,20+size).toString());
const face=model.meshes[0].primitives[2];
function stream(index,Type,component,type,width) {
  const a=model.accessors[index],v=model.bufferViews[a.bufferView];
  if(v.byteStride || a.sparse || a.componentType!==component || a.type!==type || v.buffer!==0)
    throw Error('Unexpected Headset face layout');
  return new Type(bytes.buffer,bytes.byteOffset+28+size+v.byteOffset+(a.byteOffset||0),a.count*width);
}
const xyz=stream(face.attributes.POSITION,Float32Array,5126,'VEC3',3);
const indices=stream(face.indices,Uint32Array,5125,'SCALAR',1);
const adjusted=xyz.slice();
for(const [i,x,y,z] of patch.positions) adjusted.set([x,y,z],i*3);
const faces=[xyz,adjusted].map(p=>{
  const g=new BufferGeometry();
  g.setAttribute('position',new BufferAttribute(p,3));
  g.setIndex(new BufferAttribute(indices,1));
  g.computeVertexNormals();
  return g;
});

const w=460,h=240,scale=2.36;
const stride=1+w*3*3;
const sheet=Buffer.alloc(stride*2*h);
const key=new Vector3(-.6,.68,.46).normalize();

function draw(geo,degrees,row) {
  const zBuffer=new Float32Array(w*h).fill(-Infinity);
  const a=degrees*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
  const pos=geo.attributes.position,n=geo.attributes.normal;
  const points=Array.from({length:pos.count},(_,i)=>{
    const x=pos.getX(i)*1000,y=pos.getY(i)*1000,z=pos.getZ(i)*1000;
    return {x:w/2+scale*(c*x-s*(z-24)),y:scale*(1500-y),z:s*x+c*z,
      nx:c*n.getX(i)-s*n.getZ(i),ny:n.getY(i),nz:s*n.getX(i)+c*n.getZ(i)};
  });
  for(let j=0;j<indices.length;j+=3) {
    const p=points[indices[j]],q=points[indices[j+1]],r=points[indices[j+2]];
    const ax=q.x-p.x,ay=q.y-p.y,bx=r.x-p.x,by=r.y-p.y;
    const area=ax*by-ay*bx;
    if(area>=-1e-8) continue;
    const x0=Math.max(0,Math.floor(Math.min(p.x,q.x,r.x))),x1=Math.min(w-1,Math.ceil(Math.max(p.x,q.x,r.x)));
    const y0=Math.max(0,Math.floor(Math.min(p.y,q.y,r.y))),y1=Math.min(h-1,Math.ceil(Math.max(p.y,q.y,r.y)));
    for(let y=y0;y<=y1;y++) for(let x=x0;x<=x1;x++) {
      const dx=x+.5-p.x,dy=y+.5-p.y;
      const u=(dx*by-dy*bx)/area,v=(ax*dy-ay*dx)/area,t=1-u-v;
      if(Math.min(t,u,v)<-1e-7) continue;
      const z=p.z*t+q.z*u+r.z*v;
      if(z<=zBuffer[y*w+x]) continue;
      zBuffer[y*w+x]=z;
      const nx=p.nx*t+q.nx*u+r.nx*v,ny=p.ny*t+q.ny*u+r.ny*v,nz=p.nz*t+q.nz*u+r.nz*v;
      const inv=1/Math.max(1e-8,Math.hypot(nx,ny,nz));
      const gray=Math.round(74+158*Math.max(0,(nx*key.x+ny*key.y+nz*key.z)*inv));
      const depth=Math.round(255*Math.min(1,Math.max(0,(z+55)/165)));
      let k=(y+row*h)*stride+1+x*3;
      sheet[k]=sheet[k+1]=sheet[k+2]=gray;
      k+=w*3;
      sheet[k]=sheet[k+1]=sheet[k+2]=depth;
      k+=w*3;
      sheet[k]=Math.round(127.5*(1+nx*inv));
      sheet[k+1]=Math.round(127.5*(1+ny*inv));
      sheet[k+2]=Math.round(127.5*(1+nz*inv));
    }
  }
  if(zBuffer.filter(Number.isFinite).length<12000) throw Error('Missing skin at '+degrees);
}
function chunk(type,data) {
  const result=Buffer.alloc(data.length+12);
  result.writeUInt32BE(data.length);
  result.write(type,4);
  data.copy(result,8);
  result.writeUInt32BE(crc32(result.subarray(4,-4)),data.length+8);
  return result;
}
const header=Buffer.alloc(13);
header.writeUInt32BE(w*3);
header.writeUInt32BE(h*2,4);
header[8]=8;header[9]=2;
mkdirSync(out,{recursive:true});
for(let i=-12;i<=12;i++) {
  sheet.fill(22);
  for(let j=0;j<h*2;j++) sheet[j*stride]=0;
  faces.forEach((g,row)=>draw(g,i*7.5,row));
  if(sheet.subarray(0,stride*h).equals(sheet.subarray(stride*h))) throw Error('No visible change');
  const png=Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',header),
    chunk('IDAT',deflateSync(sheet)),chunk('IEND',Buffer.alloc(0))]);
  writeFileSync(out+'/Yaw'+i+'.png',png,{flag:'wx'});
}
