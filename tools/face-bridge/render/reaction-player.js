import * as T from 'three';
import { pose } from './lift-pose.mjs';
import { sample, validate } from './reaction.mjs';

const el=id=>document.getElementById(id);
const degrees=Math.PI/180;

export function reactionPlayer(vrm,render) {
  const clips=JSON.parse(el('motionData').textContent).clips.map(validate);
  const bones=['head','leftEye','rightEye'].map(name=>vrm.humanoid.getRawBoneNode(name));
  const rest=bones.map(b=>b.quaternion.clone());
  const rotation=new T.Quaternion(), euler=new T.Euler(0,0,0,'YXZ');
  const seek=el('seek'),play=el('play'),rate=el('rate');
  const aimX=el('aimX'),aimY=el('aimY'),blink=el('blink');
  let clip=clips[0],elapsed=0,started=0,frame=0,running=false;
  function apply(){
    const a=sample(clip,elapsed);
    pose(vrm.expressionManager,a.expression,a.strength,Math.max(a.blink,(blink?.valueAsNumber??0)/100),a.speech);
    rotation.setFromEuler(euler.set(a.pitch*degrees,a.yaw*degrees,a.roll*degrees));
    bones[0].quaternion.copy(rest[0]).multiply(rotation);
    const gaze=aimX?.valueAsNumber?T.MathUtils.clamp(a.gaze+aimX.valueAsNumber,-11,11):a.gaze;
    rotation.setFromEuler(euler.set(-(aimY?.valueAsNumber??0)*degrees,gaze*degrees,0));
    for(let i=1;i<3;i++) bones[i].quaternion.copy(rest[i]).multiply(rotation);
    vrm.scene.updateMatrixWorld(true);
    seek.value=Math.round(elapsed*1000);
    el('time').textContent=elapsed.toFixed(2)+' / '+clip.duration.toFixed(2)+' s';
  }
  function pause(){
    cancelAnimationFrame(frame);
    running=false;
    play.textContent='▶ 재생';
  }
  function advance(now){
    if(!running) return;
    elapsed+=Math.max(0,now-started)*Number(rate.value)/1000;
    started=now;
    if(elapsed>=clip.duration){
      if(el('loop').checked) elapsed%=clip.duration;
      else {elapsed=clip.duration;pause()}
    }
    render();
    if(running) frame=requestAnimationFrame(advance);
  }
  function resume(){
    if(elapsed>=clip.duration) elapsed=0;
    started=performance.now();
    running=true;
    play.textContent='Ⅱ 일시정지';
    frame=requestAnimationFrame(advance);
  }
  function select(index){
    clip=clips[index];elapsed=0;started=performance.now();
    seek.max=Math.round(clip.duration*1000);
    for(const btn of document.querySelectorAll('[data-clip]'))
      btn.setAttribute('aria-pressed',Number(btn.dataset.clip)===index);
    render();
  }
  return {apply,start(){
    play.onclick=()=>running?pause():resume();
    seek.oninput=()=>{pause();elapsed=Number(seek.value)/1000;render()};
    el('restart').onclick=()=>{elapsed=0;started=performance.now();render()};
    for(const btn of document.querySelectorAll('[data-clip]'))
      btn.onclick=()=>select(Number(btn.dataset.clip));
    document.addEventListener('visibilitychange',()=>{if(document.hidden) pause()});
    el('player').disabled=false;
    select(0);pause();
    if(!el('sculpt') && !el('edge') && !matchMedia('(prefers-reduced-motion: reduce)').matches) resume();
  }};
}
