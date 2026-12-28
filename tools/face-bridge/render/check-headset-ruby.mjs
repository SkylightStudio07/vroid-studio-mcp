import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out,mode]=process.argv.slice(2);
const honey=mode==='--honey';
if(mode && !honey) throw Error('Expected --honey or no mode');
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const page=await browser.newPage({viewport:{width:1450,height:1020}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  await page.goto(pathToFileURL(html).href);
  await page.addStyleTag({content:'#canvas{width:1280px!important;height:720px!important}'});
  await page.waitForFunction(()=>!document.getElementById('loading') ||
    document.getElementById('loading').textContent.includes('WebGL'),null,{timeout:60000});
  assert.deepEqual(errors,[]);
  await page.waitForFunction(()=>document.querySelector('canvas').width===1280);
  const snap=async(name,options={})=>{
    const png=await page.evaluate(({angle=0,grade=0,blink=0,gaze=0,shot,on=true,film=true,
      honey,shade=on,open=on,lit=true,pitch=0})=>{
      const el=id=>document.getElementById(id);
      const switcher=el(honey?'open44':'ruby');
      switcher.checked=open;
      if(honey) {
        el('honey').checked=shade;
        el('iris').checked=lit;
      }
      document.querySelector('[data-grade="'+grade+'"]').click();
      el('film').checked=film;
      el('move42').checked=false;
      if(shot) document.querySelector('[data-shot="'+shot+'"]').click();
      else if(pitch) document.querySelector('[data-angle="0,'+pitch+'"]').click();
      else {
        document.querySelector('[data-gear="eyes"]').click();
        document.querySelector('[data-orbit="'+angle+'"]').click();
      }
      for(const [key,value] of Object.entries({aimX:gaze,blink})) {
        el(key).value=value;
        el(key).dispatchEvent(new Event('input',{bubbles:true}));
      }
      let prev='',count=0;
      for(let i=0;i<36;i++) {
        switcher.dispatchEvent(new Event('input',{bubbles:true}));
        const frame=el('canvas').toDataURL();
        count=prev===frame?count+1:1;
        if(count===3 && frame.length>30000) return frame.split(',')[1];
        prev=frame;
      }
      throw Error('Unstable frame');
    },{...options,honey});
    if(name) writeFileSync(out+'/'+name+'.png',Buffer.from(png,'base64'),{flag:'wx'});
    assert.deepEqual(errors,[]);
    console.log(name||'restore',png.length);
    return png;
  };
  const before=await snap('Before',{on:false});
  const after=await snap(honey?'Honey':'Ruby');
  assert(before!==after);
  if(honey) {
    const shade=await snap('Shade',{open:false});
    const opening=await snap('Opening',{shade:false});
    assert.equal(new Set([before,after,shade,opening]).size,4);
  }
  assert(before===await snap(null,{on:false}));
  assert(after===await snap(null));
  await snap('Studio',{shot:'hero'});
  await snap(honey?'Original43':'Original42',{shot:'hero',on:false});
  await snap('Portrait',{shot:'portrait'});
  await snap('Right',{angle:35});
  await snap('Left',{angle:-35});
  await snap('Half',{blink:50});
  const closed=await snap('Closed',{blink:100});
  if(honey) {
    assert(closed===await snap(null,{blink:100,on:false}));
    assert(await snap('Baked',{lit:false})!==await snap(null,{lit:false,shade:false}));
    await snap('High',{pitch:23});
    await snap('Low',{pitch:-30});
  }
  await snap('Gaze',{gaze:-6});
  await snap('Reverse',{gaze:6});
  await snap('Off',{film:false});
  await snap('Dusk',{grade:1});
  await snap('Night',{grade:2});
} finally {await browser.close()}
