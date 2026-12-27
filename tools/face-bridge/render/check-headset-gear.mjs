import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1240,height:1300}});
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  await p.goto(pathToFileURL(html).href);
  await p.addStyleTag({content:'canvas{width:1000px!important;height:960px!important}'});
  await p.waitForFunction(()=>document.querySelector('#controls')?.disabled===false ||
    document.querySelector('#loading')?.textContent.startsWith('WebGL · '),null,{timeout:60000});
  assert.deepEqual(errors,[]);
  await p.waitForFunction(()=>document.querySelector('canvas').width===1000);
  const snap=async(name,mode,angle=0,mm=0,on=true,solo=false)=>{
    const result=await p.evaluate(({mode,angle,mm,on,solo})=>{
      const el=id=>document.getElementById(id);
      el('wrench').checked=on;
      el('isolate').checked=solo;
      el('travel').value=mm;
      document.querySelector('[data-gear="'+mode+'"]').click();
      document.querySelector('[data-orbit="'+angle+'"]').click();
      let prev='',count=0;
      for(let i=0;i<12;i++) {
        el('travel').dispatchEvent(new Event('input',{bubbles:true}));
        const frame=el('canvas').toDataURL();
        count=prev===frame?count+1:1;
        if(count===3 && frame.length>30000) return frame.split(',')[1];
        prev=frame;
      }
      throw Error('Unstable frame');
    },{mode,angle,mm,on,solo});
    if(name) writeFileSync(out+'/'+name+'.png',Buffer.from(result,'base64'),{flag:'wx'});
    assert.deepEqual(errors,[]);
    console.log(name||'restore',result.length);
    return result;
  };
  const after=await snap('Front','bust');
  await snap('Grip','hand');
  const a=await snap('Open','wheel');
  const b=await snap('Tight','wheel',0,7);
  assert(a!==b);
  assert(await snap(null,'wheel')===a);
  assert(await snap('Before','bust',0,0,false)!==after);
  assert(await snap(null,'bust')===after);
  for(const yaw of [-90,-35,35,90,180]) await snap('Angle'+yaw,'bust',yaw);
  await snap('Isolated','hand',0,0,true,true);
  await snap('Reverse','hand',180,7,true,true);
  await snap('Full','full');
  await snap('Rear','full',180);
} finally {await browser.close()}
