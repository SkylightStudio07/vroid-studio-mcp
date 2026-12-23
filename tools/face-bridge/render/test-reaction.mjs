import { readFileSync } from 'node:fs';
import { strict as assert } from 'node:assert';
import { sample, validate } from './reaction.mjs';
import { paired } from './lift-pose.mjs';

const {clips}=JSON.parse(readFileSync(new URL(
  '../../engine-handoff/unity-runtime/Runtime/Resources/HeadsetReactions.json',import.meta.url),'utf8'));
const file=process.argv[2];
const unity=file ? readFileSync(file,'utf8').replace(/^\uFEFF/,'').trim().split(/\r?\n/).map(row=>JSON.parse(row)) : null;
let index=0, maxError=0;
assert.deepEqual(clips.map(c=>c.expression),paired);
for(const clip of clips) {
  validate(clip);
  assert.throws(()=>validate({...clip,blink:[0,0,.1,1.1,.2,0]}));
  assert.throws(()=>validate({...clip,yaw:[0,0,0,0]}));
  assert.throws(()=>sample(clip,NaN));
  const neutral=sample(clip,0);
  assert.deepEqual(sample(clip,-1),neutral);
  assert.deepEqual(sample(clip,clip.duration),neutral);
  assert.deepEqual(sample(clip,clip.duration+1),neutral);
  const first={};
  let closed=0;
  for(let i=0;i<=Math.round(clip.duration*60);i++) {
    const f=sample(clip,i/60);
    if(f.blink>.999) closed++;
    for(const [key,v] of Object.entries(f)) {
      if(key==='expression') continue;
      assert(Number.isFinite(v));
      if(Math.abs(v)>.01) first[key]??=i;
      if(unity) {
        const err=Math.abs(unity[index][key]-v);
        assert(err<.0001,clip.expression+' '+key+' '+i+' '+err);
        maxError=Math.max(err,maxError);
      }
    }
    index++;
  }
  assert(first.gaze<first.yaw && first.yaw<first.strength && first.strength<first.blink);
  assert(closed>=2);
  assert.equal(!!first.speech,clip.expression==='TalkWarm');
}
if(unity) assert.equal(unity.length,index);
console.log(JSON.stringify({samples:index,unity:!!unity,maxError}));
