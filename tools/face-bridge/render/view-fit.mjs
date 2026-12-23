import { Vector3 } from 'three';
import { paired } from './lift-pose.mjs';

const keys=['OrbitPlus','OrbitMinus','TurnPlus','TurnMinus','Profile','High','Low'];
function ramp(a,b,value) {
  const t=Math.min(1,Math.max(0,(value-a)/(b-a)));
  return t*t*(3-2*t);
}

export function weights(yaw,pitch,blink=0) {
  if (![yaw,pitch,blink].every(Number.isFinite)) throw Error('Nonfinite view');
  const a=Math.abs(yaw), t=Math.abs(pitch);
  const power=(1-ramp(92,120,a))*(1-ramp(48,75,t));
  const vertical=ramp(4,28,t), side=ramp(37,78,a);
  const turn=power*ramp(4,32,a)*(1-side)*(1-vertical);
  const socket=turn*(1-ramp(.15,.95,blink));
  // glTF retains source X, so the far orbit has the opposite sign.
  return [yaw<0?socket:0,yaw>0?socket:0,yaw<0?turn:0,yaw>0?turn:0,
    power*side*(1-vertical),pitch>0?power*vertical:0,pitch<0?power*vertical:0];
}

export function bindViewFit(vrm) {
  const slots=[];
  vrm.scene.traverse(obj=>{
    const map=obj.morphTargetDictionary;
    if (!map || !Object.hasOwn(map,'VertexViewOrbitPlus')) return;
    const indices=keys.map(name=>map['VertexView'+name]);
    if (!indices.every(Number.isInteger)) throw Error('Incomplete Headset view keys');
    const values=obj.morphTargetInfluences;
    const blinks=paired.map(k=>map[k+'Closed']).filter(Number.isInteger);
    slots.push({indices,values,blinks,saved:indices.map(i=>values[i])});
  });
  if (!slots.length) throw Error('Expected Headset View.vrm');
  const head=vrm.humanoid.getRawBoneNode('head');
  const left=vrm.humanoid.getRawBoneNode('leftEye'), right=vrm.humanoid.getRawBoneNode('rightEye');
  const v=new Vector3(), other=new Vector3();
  return {
    update(camera) {
      if (camera.isOrthographicCamera) camera.getWorldDirection(v).negate();
      else {
        left.getWorldPosition(v).lerp(right.getWorldPosition(other),.5);
        v.sub(camera.getWorldPosition(other)).negate();
      }
      if (v.lengthSq()<1e-8) throw Error('Invalid camera position');
      v.transformDirection(head.matrixWorld.clone().invert());
      const blink=Math.max(...['blink','blinkLeft','blinkRight'].map(k=>vrm.expressionManager.getValue(k)??0));
      const {values,blinks}=slots[0];
      const closed=blinks.length?Math.max(blink,blinks.reduce((sum,i)=>sum+values[i],0)+(values[13]??0)):blink;
      const w=weights(Math.atan2(v.x,v.z)*180/Math.PI,Math.asin(Math.max(-1,Math.min(1,v.y)))*180/Math.PI,closed);
      for (const {values,indices} of slots) indices.forEach((idx,j)=>{values[idx]=w[j]});
    },
    release() {
      for (const {values,indices,saved} of slots) indices.forEach((idx,j)=>{values[idx]=saved[j]});
    }
  };
}
