import * as T from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';
import { bindViewFit } from './view-fit.mjs';

const el=id=>document.getElementById(id);
async function comparison(vrm,parser) {
  if (!el('sculpt')) return ()=>{};
  const indices=JSON.parse(el('parent').textContent);
  const attributes=await Promise.all(indices.map(pair=>Promise.all(pair.map(i=>
    i===null?null:parser.getDependency('accessor',i)))));
  const pairs=[];
  vrm.scene.traverse(obj=>{
    if (!obj.isMesh || obj.morphTargetDictionary?.VertexViewOrbitPlus===undefined) return;
    const current=obj.geometry;
    const prior=current.clone();
    for (const [i,key] of ['position','normal'].entries()) {
      if (current.attributes[key].count!==attributes[0][i].count) throw Error('Face layout mismatch');
      prior.setAttribute(key,attributes[0][i]);
      // Match GLTFLoader's fallback for missing target streams in the parent.
      prior.morphAttributes[key]=attributes.slice(1).map(pair=>pair[i]??attributes[0][i]);
    }
    prior.computeBoundingSphere();
    pairs.push({obj,current,prior});
  });
  if (!pairs.length) throw Error('Missing comparison geometry');
  return ()=>{
    for (const {obj,current,prior} of pairs) obj.geometry=el('sculpt').checked?current:prior;
  };
}
async function start() {
  const renderer=new T.WebGLRenderer({canvas:el('canvas'), antialias:true});
  renderer.setPixelRatio(Math.min(2,devicePixelRatio));
  const loader=new GLTFLoader();
  loader.register(parser=>new VRMLoaderPlugin(parser));
  const data=Uint8Array.from(atob(el('model').textContent),c=>c.charCodeAt(0));
  el('model').remove();
  const {userData:{vrm},parser}=await loader.parseAsync(data.buffer,'');
  const compare=await comparison(vrm,parser);
  const fit=bindViewFit(vrm);
  const scene=new T.Scene();
  scene.background=new T.Color(0xf2efe9);
  const sun=new T.DirectionalLight(0xfff7ed,2.1);
  sun.position.set(.45,1,1);
  scene.add(vrm.scene, sun, new T.HemisphereLight(0xfff9ff,0xced7ff,1.8));
  for (const [side,sign] of [['left',1],['right',-1]])
    vrm.humanoid.getNormalizedBoneNode(side+'UpperArm').rotation.z=-sign*1.18;
  vrm.humanoid.update();
  for (const material of vrm.materials ?? []) material.update?.(0);
  const camera=new T.OrthographicCamera(-1,1,1,-1,.01,10);
  const orbit=new OrbitControls(camera,el('canvas'));
  orbit.enablePan=false;
  orbit.minZoom=.35;
  orbit.maxZoom=3.5;
  orbit.minPolarAngle=.28;
  orbit.maxPolarAngle=Math.PI-.28;
  orbit.target.set(0,1.487,.042);
  function render(){
    compare();
    vrm.expressionManager.resetValues();
    if(el('face').value) vrm.expressionManager.setValue(el('face').value,1);
    if(el('face').value==='TalkWarm') vrm.expressionManager.setValue('aa',.48);
    vrm.expressionManager.update();
    if (vrm.lookAt) {
      vrm.lookAt.yaw=Number(el('gaze').value);
      vrm.lookAt.update(0);
    }
    vrm.scene.updateMatrixWorld(true);
    if(el('active').checked) fit.update(camera);
    else fit.release();
    el('angle').textContent=Math.round(orbit.getAzimuthalAngle()*180/Math.PI)+'°  /  '+
      Math.round(90-orbit.getPolarAngle()*180/Math.PI)+'°';
    renderer.render(scene,camera);
  }
  function place(yaw,pitch){
    camera.position.setFromSphericalCoords(2,(90-pitch)*Math.PI/180,yaw*Math.PI/180).add(orbit.target);
    camera.zoom=1;
    camera.updateProjectionMatrix();
    orbit.update();
    render();
  }
  function resize(){
    const w=el('canvas').clientWidth,h=el('canvas').clientHeight;
    const scale=Math.max(.168,.16*h/w);
    camera.top=scale; camera.bottom=-scale;
    camera.right=scale*w/h; camera.left=-camera.right;
    camera.updateProjectionMatrix();
    renderer.setSize(w,h,false);
    render();
  }
  place(34,0);
  resize();
  new ResizeObserver(resize).observe(el('canvas'));
  orbit.addEventListener('change',render);
  for (const e of document.querySelectorAll('button[data-angle]'))
    e.onclick=()=>place(...e.dataset.angle.split(',').map(Number));
  for(const id of ['gaze','active','face']) el(id).oninput=render;
  if(el('sculpt')) el('sculpt').oninput=render;
  el('loading').remove();
  el('controls').disabled=false;
}
start().catch(e=>{el('loading').textContent='WebGL · '+e.message; console.error(e)});
