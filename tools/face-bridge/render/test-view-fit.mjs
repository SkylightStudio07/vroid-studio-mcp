import assert from 'node:assert/strict';
import { weights } from './view-fit.mjs';
const rest = Array(7).fill(0);
assert.deepEqual(weights(0,0),rest);
assert.deepEqual(weights(180,0),rest);
assert.deepEqual(weights(0,90),rest);
assert.deepEqual(weights(-34,0),[1,0,1,0,0,0,0]);
assert.deepEqual(weights(34,0,1),[0,0,0,1,0,0,0]);
assert.throws(()=>weights(NaN,0));
for(let yaw=-180;yaw<=180;yaw++) {
  for(let pitch=-90;pitch<=90;pitch++) {
    const w=weights(yaw,pitch);
    const mirror=weights(-yaw,pitch);
    assert.ok(w.every(n=>Number.isFinite(n)&&n>=0&&n<=1));
    assert.equal(w[0],mirror[1]);
    assert.equal(w[2],mirror[3]);
    assert.ok(w.slice(2).reduce((a,b)=>a+b,0)<=1.000001);
    for(const other of [weights(yaw+1,pitch),weights(yaw,pitch+1)])
      assert.ok(w.every((n,i)=>Math.abs(n-other[i])<.063));
  }
}
console.log('View-fit angular sweep passed');
