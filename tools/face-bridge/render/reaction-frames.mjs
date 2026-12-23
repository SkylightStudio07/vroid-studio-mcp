import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {mkdirSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const [html,out]=process.argv.slice(2);
if(!html || !out) throw Error('Expected Live.html and a new frames directory');
const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
try{
 const p=await b.newPage({viewport:{width:1240,height:1100},reducedMotion:'reduce'});
 p.on('pageerror',e=>console.log(e.message));
 await p.goto(pathToFileURL(html).href);
 await p.waitForSelector('#controls:enabled',{timeout:45000});
 await p.addStyleTag({content:'canvas{width:1200px!important;height:900px!important}'});
 await p.waitForFunction(()=>document.querySelector('canvas').width===1200);
 const clips=JSON.parse(await p.locator('#motionData').textContent()).clips;

 mkdirSync(out);
 let frame=0;
 for(let i=0;i<3;i++){
   await p.click('[data-clip="'+i+'"]');
   if(i)await p.click('[data-angle="'+(i===1?'-16,4':'0,0')+'"]');
   for(let j=0;j<Math.round(clips[i].duration*30);j++){
    const img=await p.evaluate(ms=>{
      const seek=document.getElementById('seek');
      seek.value=ms;seek.dispatchEvent(new Event('input'));
      return document.getElementById('canvas').toDataURL('image/png').split(',')[1];
    },Math.round(j*1000/30));
    assert(img.length>40000);
    writeFileSync(out+'/'+String(frame++).padStart(4,'0')+'.png',Buffer.from(img,'base64'),{flag:'wx'});
   }
   console.log(i,frame);
 }
} finally {await b.close()}
