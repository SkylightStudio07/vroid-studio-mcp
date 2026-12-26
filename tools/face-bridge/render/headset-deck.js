import * as T from 'three';

const el=id=>document.getElementById(id);
const map={POSITION:'position',NORMAL:'normal',TEXCOORD_0:'uv',JOINTS_0:'skinIndex',WEIGHTS_0:'skinWeight'};

export async function bindHeadsetDeck(vrm,parser,render) {
  const parts=JSON.parse(el('deckData').textContent);
  const slots=await Promise.all(parts.map(async p=>{
    const geometry=new T.BufferGeometry();
    const name=parser.json.materials[p.material].name;
    for(const [key,index] of Object.entries(p.attributes))
      geometry.setAttribute(map[key],await parser.getDependency('accessor',index));
    geometry.setIndex(await parser.getDependency('accessor',p.indices));
    const objects=[];
    vrm.scene.traverse(o=>{
      if(o.isSkinnedMesh && [o.material].flat().some(m=>m.name===name)) {
        if(o.geometry.groups.length) geometry.groups=o.geometry.groups.map(g=>({...g,count:geometry.index.count}));
        objects.push({o,before:geometry,after:o.geometry});
      }
    });
    if(!objects.length) throw Error('Missing ponytail part '+name);
    return objects;
  }));
  const rig=vrm.springBoneManager;
  const head=vrm.humanoid.getRawBoneNode('head');
  const rest=head.quaternion.clone(),rotation=new T.Quaternion();
  const joints=[...rig.joints].filter(j=>/^VH_(Long_Wave|Underflow|Outer_Wave)_/.test(j.bone.name));
  if(joints.length<30 || !joints.every(j=>j.colliderGroups.length)) throw Error('Incomplete ponytail chains');
  const saved=[...rig.joints].map(j=>[j.bone,j.bone.quaternion.clone()]);
  const sway=el('sway');
  let active=false,step=0,frame=0,elapsed=0,last=0;
  function setPose() {
    const t=(step%240)/60;
    const ease=Math.sin(Math.min(1,t/2.7)*Math.PI)**2;
    const a=ease*Math.sin(t*2*Math.PI/2.7);
    head.quaternion.copy(rest).multiply(rotation.setFromEuler(new T.Euler(.07*ease,.45*a,.06*a)));
  }
  function draw(time) {
    elapsed+=Math.min(.08,(time-last)/1000);
    last=time;
    if(elapsed>=1/60) {
      const ticks=Math.floor(elapsed*60);
      elapsed-=ticks/60;
      for(let i=0;i<ticks;i++) {
        ++step;
        setPose();
        vrm.scene.updateMatrixWorld(true);
        rig.update(1/60);
      }
      render();
    }
    if(active) frame=requestAnimationFrame(draw);
  }
  function stop() {
    active=false;
    cancelAnimationFrame(frame);
    head.quaternion.copy(rest);
    for(const [bone,q] of saved) bone.quaternion.copy(q);
    vrm.scene.updateMatrixWorld(true);
    rig.reset();
    sway.setAttribute('aria-pressed','false');
    sway.textContent='고개 흔들기';
  }
  sway.onclick=()=>{
    if(active) {stop();render();return}
    el('seek').dispatchEvent(new Event('input'));
    active=true;step=elapsed=0;
    last=performance.now();
    sway.setAttribute('aria-pressed','true');
    sway.textContent='동작 정지';
    frame=requestAnimationFrame(draw);
  };
  for(const node of document.querySelectorAll('#play,#seek,#restart,[data-clip]'))
    node.addEventListener(node.id==='seek'?'input':'click',()=>{if(active)stop()},true);
  document.addEventListener('visibilitychange',()=>{if(document.hidden && active){stop();render()}});
  el('deck').oninput=render;
  return {
    pose(){
      if(active) setPose();
      for(const {o,before,after} of slots.flat()) o.geometry=el('deck').checked?after:before;
    }
  };
}
