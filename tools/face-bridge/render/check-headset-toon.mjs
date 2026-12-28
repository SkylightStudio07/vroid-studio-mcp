import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,dir]=process.argv.slice(2);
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
      if(typeof shot==='number') {
        document.querySelector('[data-gear="eyes"]').click();
        document.querySelector('[data-orbit="'+shot+'"]').click();
      } else if(['hand','wheel','temple','earL','earR'].includes(shot)) {
        document.querySelector('[data-gear="'+shot+'"]').click();
        if(options.orbit!==undefined) document.querySelector('[data-orbit="'+options.orbit+'"]').click();
      }
      else document.querySelector('[data-shot="'+shot+'"]').click();
      if(el('on47')) {
        el('on47').checked=options.hybrid!==false;
        for(const s of el('hybrid47').querySelectorAll('input[type=range]'))
          s.value=options[s.id]??s.defaultValue;
      }
      if(el('templeLocks')) el('templeLocks').checked=options.locks!==false;
      if(el('auricles')) el('auricles').checked=options.ears!==false;
      if(el('scale46')) el('scale46').checked=options.scale!==false;
      document.querySelector('[data-grade="'+grade+'"]').click();
      el('apply45').checked=options.toon!==false;
      for(const [i,id] of ['skin45','hair45','fabric45','soft45'].entries()) {
        el(id).value=options.weights?.[i]??el(id).defaultValue;
      }
      el('film').checked=options.on!==false;
      el('mix42').value=options.amount??85;
      el('set42').checked=options.background!==false;
      el('move42').checked=!!options.move;
      el('seek').value=options.t??0;
      const trigger=typeof shot==='number' ? el('blink') : el('seek');
      if(trigger.id==='blink') trigger.value=options.blink??0;
      let n=0,last='';
      for(let j=0;j<12;j++){
        trigger.dispatchEvent(new Event('input',{bubbles:true}));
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
  if(process.argv[4]==='--ears') await checkEars(snap,await page.locator('#auricles').count());
  else if(await page.locator('#on47').count()) await checkHybrid(snap);
  else await checkToon(snap,await page.locator('#templeLocks').count());
} finally {await browser.close()}

async function checkEars(snap,compare) {
  for(const [name,shot,orbit] of [
    ['Left','earL'],['Right','earR'],['Front','earL',0],['Side','earR',90],
    ['Reverse','earL',-90],['Rear','earR',125],['Portrait','portrait'],['Studio','hero']
  ]) {
    const image=await snap(name,shot,0,{orbit});
    if(compare) {
      assert.notEqual(image,await snap(name+'47',shot,0,{orbit,ears:false}));
      assert.equal(image,await snap(null,shot,0,{orbit}));
    }
  }
}

async function checkHybrid(snap) {
  const off={hybrid:false};
  const base=await snap('Base','hero',0,off);
  const all=await snap('Studio','hero',0);
  assert.notEqual(base,all);
  const zero={};
  for(const [name,shot] of Object.entries({Steel:'wheel',Polymer:'hand',Rubber:'temple',Leather:'hand',Twill:'hero',Silk:'portrait'})) {
    zero['mix'+name]=0;
    assert.notEqual(await snap(null,shot,0),await snap(null,shot,0,{['mix'+name]:0}),name);
  }
  assert.equal(base,await snap(null,'hero',0,zero));
  await snap('Glove','hand',0,{...zero,mixLeather:100});
  assert.notEqual(all,await snap('NoSky','hero',0,{sky47:0}));
  assert.notEqual(all,await snap('Shift','hero',0,{key47:-55}));
  assert.notEqual(all,await snap('Flat','hero',0,{detail47:0}));
  for(const [name,shot] of Object.entries({Grip:'wheel',Hand:'hand',Portrait:'portrait',Temple:'temple',Full:'full'})) {
    await snap(name+'Off',shot,0,off);
    await snap(name,shot,0);
  }
  await snap('Dusk','hero',1);
  await snap('Night','hero',2);
  await snap('Motion','hero',0,{move:true,t:930});
  assert.equal(base,await snap(null,'hero',0,off));
  assert.equal(all,await snap(null,'hero',0));
}

async function checkToon(snap,temple) {
  const original=await snap(temple?'NoToon':'Original44','hero',0,{toon:false});
  const all=await snap('Studio','hero',0);
  const views=new Set([original,all]);
  for(const [i,k] of ['Skin','Hair','Fabric'].entries()){
    const weights=[0,0,0];weights[i]=100;
    views.add(await snap(k,'hero',0,{weights}));
  }
  views.add(await snap('Soft','hero',0,{weights:[78,82,88,200]}));
  assert.equal(views.size,6);
  assert(original===await snap(null,'hero',0,{weights:[0,0,0]}));
  assert(original===await snap(null,'hero',0,{toon:false}));
  await snap('Dusk','hero',1);
  await snap('Night','hero',2);
  await snap('Portrait','portrait',0);
  await snap('Full','full',0);
  await snap('Motion','hero',0,{t:930,move:true});
  await snap('NoGrade','hero',0,{on:false});
  assert(all===await snap(null,'hero',0));
  if(temple) {
    const views={Front:0,Left:-25,Right:25,Side:90,Other:-90,Half:0,Closed:0};
    for(const [name,angle] of Object.entries(views)) {
      const blink=name==='Half'?50:name==='Closed'?100:0;
      const before=await snap(name+'45',angle,0,{locks:false,scale:false,blink});
      if(await page.locator('#scale46').count()) {
        const base=await snap(name+'46',angle,0,{scale:false,blink});
        if(angle===0) assert.notEqual(base,await snap(null,angle,0,{blink}));
      }
      const after=await snap(name,angle,0,{blink});
      assert.notEqual(before,after);
      assert.equal(before,await snap(null,angle,0,{locks:false,scale:false,blink}));
    }
    // Reset the manual blink before returning to the cinematic cameras.
    await snap(null,0,0,{locks:false,scale:false,blink:0});
    await snap('Studio45','hero',0,{locks:false,scale:false});
    await snap('Portrait45','portrait',0,{locks:false,scale:false});
  }
}
