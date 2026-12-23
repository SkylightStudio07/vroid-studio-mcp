import assert from 'node:assert/strict';
import { paired, pose } from './lift-pose.mjs';

for (const name of paired) {
  for (const w of [0,.25,.5,.75,1]) {
    for (const t of [0,.25,.5,.75,1]) {
      const values={};
      const manager={getExpression:k=>k===name+'Closed',setValue:(k,x)=>{values[k]=x}};
      pose(manager,name,w,t,name==='TalkWarm' ? .48 : 0);
      const shut=values[name+'Closed']??0;
      assert.equal(values[name]+shut,w);
      const blink=(values.blink??0)*(name==='TalkWarm'?1:1-w);
      assert.equal(blink+shut,t);
      if(name==='TalkWarm') assert.equal(values.aa,w*.48);
    }
  }
}
assert.throws(()=>pose({},'Signature',1,NaN));
assert.throws(()=>pose({getExpression:()=>false},'Signature',1,.2));
console.log('Smile and blink weights passed');
