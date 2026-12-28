import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out]=process.argv.slice(2);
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
    const png=await page.evaluate(({angle=0,grade=0,blink=0,gaze=0,shot,on=true,film=true})=>{
      const el=id=>document.getElementById(id);
      el('ruby').checked=on;
      document.querySelector('[data-grade="'+grade+'"]').click();
      el('film').checked=film;
      el('move42').checked=false;
      if(shot) document.querySelector('[data-shot="'+shot+'"]').click();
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
        el('ruby').dispatchEvent(new Event('input',{bubbles:true}));
        const frame=el('canvas').toDataURL();
        count=prev===frame?count+1:1;
        if(count===3 && frame.length>30000) return frame.split(',')[1];
        prev=frame;
      }
      throw Error('Unstable frame');
    },options);
    if(name) writeFileSync(out+'/'+name+'.png',Buffer.from(png,'base64'),{flag:'wx'});
    assert.deepEqual(errors,[]);
    console.log(name||'restore',png.length);
    return png;
  };
  const before=await snap('Before',{on:false});
  const ruby=await snap('Ruby');
  assert(before!==ruby);
  assert(before===await snap(null,{on:false}));
  assert(ruby===await snap(null));
  await snap('Studio',{shot:'hero'});
  await snap('Original42',{shot:'hero',on:false});
  await snap('Portrait',{shot:'portrait'});
  await snap('Right',{angle:35});
  await snap('Left',{angle:-35});
  await snap('Half',{blink:50});
  await snap('Closed',{blink:100});
  await snap('Gaze',{gaze:-6});
  await snap('Reverse',{gaze:6});
  await snap('Off',{film:false});
  await snap('Dusk',{grade:1});
  await snap('Night',{grade:2});
} finally {await browser.close()}
