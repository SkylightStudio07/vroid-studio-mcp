import * as T from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';
import { sculptedFile } from './save-vrm.js';

const el = id => document.getElementById(id);
const renderer = new T.WebGLRenderer({antialias:true});
renderer.setClearColor(0xf9f9f8);
renderer.setPixelRatio(Math.min(2,devicePixelRatio));
const scene = new T.Scene();
const light = new T.DirectionalLight(0xfff7ed,2.1);
light.position.set(.45,1,1);
scene.add(light,new T.HemisphereLight(0xfff9ff,0xced7ff,1.8));
const camera = new T.OrthographicCamera(-1,1,1,-1,.01,10);
const anchors = [[.55,.385],[.715,.436],[.875,.406],[.689,.482],[.672,.058],[.801,.54]];
const edits = new Map();
const controls = {};
let model;
function slider(parent,key,label,min,max,initial,step,units) {
  const box = document.createElement('div');
  box.innerHTML = `<div class="row"><label for="${key}">${label}</label><output></output></div>
    <input type="range" id="${key}" min="${min}" max="${max}" step="${step}" value="${initial}">`;
  el(parent).append(box);
  const input = el(key);
  controls[key] = { input, initial, update:()=>box.querySelector('output').textContent=input.value+units };
  input.oninput = parent==='brush' ? change : draw;
}
for(const [key,label] of [['x','바깥쪽'],['y','위쪽'],['z','앞쪽']])
  slider('brush',key,label,-2,2,0,.05,' mm');
slider('brush','radius','영향 반경',0,20,9,.5,' mm');
slider('camera','yaw','회전',-60,60,0,1,'°');
slider('camera','pitch','높이',-26,32,0,1,'°');
slider('camera','zoom','확대',1,4,1.6,.1,'×');
slider('camera','blink','눈 감기',0,100,0,1,'%');
slider('camera','gaze','시선',-85,85,0,1,'°');
const value = key => Number(el(key).value);
const selection = () => el('anchor').selectedIndex+'-'+el('side').value;
function select() {
  const edit = edits.get(selection());
  for(const [i,key] of ['x','y','z'].entries()) el(key).value = edit?.deltaMm[i] ?? 0;
  el('radius').value = edit?.radiusMm ?? 9;
  el('liner').checked = edit?.surface==='liner';
  draw();
}
function change() {
  const deltaMm = ['x','y','z'].map(value);
  if (deltaMm.some(n=>n!==0)) edits.set(selection(),{
    uv:anchors[el('anchor').selectedIndex],side:el('side').value,deltaMm,
    radiusMm:value('radius'),surface:el('liner').checked?'liner':'lid'
  });
  else edits.delete(selection());
  el('before').checked=false;
  draw();
}
function apply(edit) {
  const {rest,position,uv,liner,all}=model;
  for(const sign of edit.side==='both'?[-1,1]:[edit.side==='left'?1:-1]) {
    const u=.5+sign*(edit.uv[0]-.5);
    let best=Infinity, at;
    for(const id of liner) {
      const d=Math.hypot(uv.getX(id)-u,uv.getY(id)-edit.uv[1]);
      if (d<best) {at=id;best=d;}
    }
    if(best>.04) throw Error('이 모델에는 해당 눈선 위치가 없습니다.');
    for(const id of edit.surface==='liner'?liner:all) {
      const a=id*3,b=at*3;
      if(sign*rest[a]<=0) continue;
      const distance=Math.hypot(rest[a]-rest[b],rest[a+1]-rest[b+1],rest[a+2]-rest[b+2]);
      const t=edit.radiusMm?Math.max(0,1-1000*distance/edit.radiusMm):Number(id===at);
      const w=.001*t*t*(3-2*t);
      position.array[a]+=sign*w*edit.deltaMm[0];
      position.array[a+1]+=w*edit.deltaMm[1];
      position.array[a+2]+=w*edit.deltaMm[2];
    }
  }
}
function draw() {
  for(const item of Object.values(controls)) item.update();
  if(!model)return;
  const {vrm,rest,position,center}=model;
  el('error').textContent='';
  position.array.set(rest);
  el('save').disabled=true;
  try {
    for(const e of edits.values()) apply(e);
    for(const id of model.all) {
      const n=id*3;
      if(Math.hypot(...[0,1,2].map(i=>position.array[n+i]-rest[n+i]))>.00401)
        throw Error('겹친 변형이 4 mm를 넘었습니다. 이동량을 줄이세요.');
    }
    el('save').disabled=!edits.size;
  } catch(e) {el('error').textContent=e.message;}
  if(el('before').checked || el('error').textContent)position.array.set(rest);
  el('export').disabled=el('save').disabled || el('before').checked;
  position.needsUpdate=true;
  const {clientWidth:w,clientHeight:h}=el('viewport');
  renderer.setSize(w,h,false);
  const scale=Math.min(w/.27,h/.20)*value('zoom')/1.6;
  Object.assign(camera,{left:-w/2/scale,right:w/2/scale,top:h/2/scale,bottom:-h/2/scale});
  camera.updateProjectionMatrix();
  camera.position.setFromSphericalCoords(2,(90-value('pitch'))*Math.PI/180,value('yaw')*Math.PI/180).add(center);
  camera.lookAt(center);
  vrm.expressionManager.setValue('blink',value('blink')/100);
  if(vrm.lookAt)vrm.lookAt.yaw=value('gaze');
  vrm.humanoid.update();
  vrm.expressionManager.update();
  vrm.lookAt?.update(0);
  renderer.render(scene,camera);
  el('status').textContent=model.name+'　·　편집 '+edits.size+'개';
}
let generation=0;
async function open(buffer,name) {
  const token=++generation;
  el('status').textContent='모델을 읽고 있습니다…';
  try {
    const manager=new T.LoadingManager();
    manager.setURLModifier(url=>{
      if(!/^(blob:|data:)/.test(url)) throw Error('외부 파일이 포함된 모델은 지원하지 않습니다.');
      return url;
    });
    const loader=new GLTFLoader(manager);
    loader.register(parser=>new VRMLoaderPlugin(parser));
    const {parser,userData:{vrm}}=await loader.parseAsync(buffer,'');
    const mesh=parser.json.meshes.find(m=>m.extras?.targetNames?.includes('Fcl_EYE_Close'));
    if(!vrm||!mesh)throw Error('VRoid 얼굴 메시가 필요합니다.');
    const get=tag=>mesh.primitives.find(p=>parser.json.materials[p.material].name.includes(tag));
    const main=get('_Face_'), stroke=get('_FaceEyeline_'), iris=get('_EyeIris_');
    const read=n=>parser.getDependency('accessor',n);
    if(!main||!stroke||!iris||main.attributes.POSITION!==stroke.attributes.POSITION)
      throw Error('공유 얼굴 버퍼를 쓰는 VRoid 모델만 지원합니다.');
    const [position,uv,i,j,k]=await Promise.all([main.attributes.POSITION,main.attributes.TEXCOORD_0,
      main.indices,stroke.indices,iris.indices].map(read));
    if(token!==generation)return;
    const liner=[...new Set(j.array)].sort((a,b)=>a-b);
    const all=[...new Set([...i.array,...liner])];
    const mid=[...new Set(k.array)].map(id=>position.getY(id)).sort((x,y)=>x-y);
    if(model) {
      scene.remove(model.vrm.scene);
      model.vrm.scene.traverse(node=>{
        node.geometry?.dispose();
        for(const mat of [node.material].flat())if(mat){
          for(const slot of Object.values(mat))if(slot?.isTexture)slot.dispose();
          mat.dispose();
        }
      });
    }
    model={name,vrm,position,uv,liner,all,buffer,mesh,rest:position.array.slice(),
      center:new T.Vector3(0,mid[Math.floor(mid.length/2)],.05)};
    scene.add(vrm.scene);
    el('viewport').replaceChildren(renderer.domElement);
    el('controls').disabled=false;
    edits.clear();
    el('before').checked=false;
    select();
  }catch(e){el('status').textContent='불러오기 실패';el('error').textContent=e.message;}
}
el('anchor').onchange=el('side').onchange=select;
el('liner').onchange=change;
el('before').onchange=draw;
el('reset').onclick=()=>{edits.clear();el('before').checked=false;select();};
el('clear').onclick=()=>{edits.delete(selection());select();};
function download(blob,name) {
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
el('save').onclick=()=>download(new Blob([JSON.stringify({edits:[...edits.values()]},null,2)],
  {type:'application/json'}),'eye-edits.json');
el('export').onclick=()=>{
  try {
    download(sculptedFile(model),model.name.replace(/\.vrm$/i,'')+'-eyes.vrm');
  }catch(e){el('error').textContent=e.message;}
};
async function loadFile(f){if(f)await open(await f.arrayBuffer(),f.name);}
el('file').onchange=e=>loadFile(e.target.files[0]);
document.ondragover=e=>e.preventDefault();
document.ondrop=e=>{e.preventDefault();loadFile(e.dataTransfer.files[0]);};
new ResizeObserver(draw).observe(el('viewport'));
const sample=el('sample').textContent.trim();
if(sample)open(Uint8Array.from(atob(sample),s=>s.charCodeAt(0)).buffer,'Headset');
draw();
