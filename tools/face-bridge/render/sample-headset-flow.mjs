// Collect the actual accessory bone matrices for the offline clearance check.
import {readFileSync,writeFileSync} from 'node:fs';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {VRMLoaderPlugin} from '@pixiv/three-vrm';
import {swayPose} from './headset-deck.js';
import {Texture} from 'three';

const [input,output]=process.argv.slice(2);
const loader=new GLTFLoader();
globalThis.self=globalThis;
globalThis.ProgressEvent=class {};
// No lighting or sampling is needed for skinning.
loader.register(()=>({name:'motionOnly',loadTexture:()=>Promise.resolve(new Texture())}));
loader.register(parser=>new VRMLoaderPlugin(parser));
const {userData:{vrm}}=await loader.parseAsync(Uint8Array.from(readFileSync(input)).buffer,'');
let mesh;
vrm.scene.traverse(o=>{if(o.isSkinnedMesh && o.name.startsWith('FaceBridgeAccessories')) mesh=o});
if(!mesh) throw Error('Missing accessories');
for(const [side,sign] of [['left',1],['right',-1]])
  vrm.humanoid.getNormalizedBoneNode(side+'UpperArm').rotation.z=-sign*1.18;
vrm.humanoid.update();
const head=vrm.humanoid.getRawBoneNode('head');
const rest=head.quaternion.clone();
const frames=[];
for(let step=0;step<=240;step++){
  swayPose(head,rest,step);
  vrm.scene.updateMatrixWorld(true);
  if(step) vrm.springBoneManager.update(1/60);
  vrm.scene.updateMatrixWorld(true);
  const matrices=mesh.skeleton.bones.map((bone,i)=>mesh.matrixWorld.clone()
    .multiply(mesh.bindMatrixInverse).multiply(bone.matrixWorld)
    .multiply(mesh.skeleton.boneInverses[i]).multiply(mesh.bindMatrix).toArray());
  frames.push({step,matrices});
}
writeFileSync(output,JSON.stringify({bones:mesh.skeleton.bones.map(b=>b.name),frames}),{flag:'wx'});
