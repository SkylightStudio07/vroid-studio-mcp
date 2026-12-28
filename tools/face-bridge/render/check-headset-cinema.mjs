import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,dir,frames]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const page=await browser.newPage({viewport:{width:1450,height:1020}});
  const errors=[];
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(html).href);
  await page.waitForFunction(()=>!document.getElementById('loading') || document.getElementById('loading').textContent.includes('WebGL'),null,{timeout:60000});
  assert.deepEqual(errors,[]);
  await page.addStyleTag({content:'#canvas{width:1280px!important;height:720px!important}'});
  await page.waitForFunction(()=>document.querySelector('canvas').width===1280);
  const snap=async(name,shot,grade,options={})=>{
    const png=await page.evaluate(({shot,grade,options})=>{
      const el=id=>document.getElementById(id);
      document.querySelector('[data-shot="'+shot+'"]').click();
      document.querySelector('[data-grade="'+grade+'"]').click();
      el('film').checked=options.on!==false;
      el('mix42').value=options.amount??85;
      el('set42').checked=options.background!==false;
      el('move42').checked=!!options.move;
      el('seek').value=options.t??0;
      let n=0,last='';
      for(let j=0;j<12;j++){
        el('seek').dispatchEvent(new Event('input'));
        const frame=el('canvas').toDataURL();
        n=last===frame?n+1:1;
        if(n===3 && frame.length>60000) return frame.split(',')[1];
        last=frame;
      }
      throw Error('Unstable output');
    },{shot,grade,options});
    assert.deepEqual(errors,[]);
    if(name) writeFileSync(dir+'/'+name+'.png',Buffer.from(png,'base64'),{flag:'wx'});
    console.log(name||'restore',png.length);
    return png;
  };
  const hero=await snap('Studio','hero',0);
  const reference=await snap('Off','hero',0,{on:false});
  const dusk=await snap('Dusk','hero',1);
  const night=await snap('Night','hero',2);
  const plain=await snap('Grade','hero',1,{background:false});
  const mid=await snap(null,'hero',1,{amount:30});
  assert.equal(new Set([hero,reference,dusk,night,plain,mid]).size,6);
  await snap('Portrait','portrait',2);
  await snap('Wrench','work',1);
  await snap('Full','full',0);
  const still=await snap(null,'hero',0,{t:930});
  const moving=await snap('Motion','hero',0,{t:930,move:true});
  assert(still!==moving && moving!==hero);
  assert(hero===await snap(null,'hero',0));
  if(frames) {
    await page.evaluate(()=>{document.getElementById('move42').checked=true});
    for(let i=0;i<106;i++) {
      const data=await page.evaluate(i=>{
        const seek=document.getElementById('seek');
        seek.value=Math.round(Number(seek.max)*i/106);
        seek.dispatchEvent(new Event('input'));
        return document.querySelector('canvas').toDataURL().split(',')[1];
      },i);
      writeFileSync(frames+'/'+String(i).padStart(3,'0')+'.png',Buffer.from(data,'base64'),{flag:'wx'});
    }
    assert.deepEqual(errors,[]);
  }
} finally {await browser.close()}
