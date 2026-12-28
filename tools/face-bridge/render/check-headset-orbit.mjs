import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [parent,html,dir]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const errors=[];
  const page=await browser.newPage({viewport:{width:1240,height:1080}});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  const angles=[0,-45,45,-70,70,-90,90,-125,125,180];
  for(const [i,file] of [parent,html].entries()){
    await page.goto(pathToFileURL(file).href);
    await page.waitForSelector('#controls:enabled',{timeout:60000});
    await page.addStyleTag({content:'canvas{width:900px!important;height:540px!important}'});
    await page.waitForFunction(()=>document.querySelector('canvas').height===540);
    for(const yaw of angles) {
      const images=await page.evaluate(({yaw,i})=>{
        const input=document.getElementById('innerLocks');
        if(!!input!==!!i) throw Error('Expected 40b and 41 in order');
        const angle=document.querySelector('[data-orbit]'),canvas=document.querySelector('canvas');
        angle.dataset.orbit=yaw;
        const draw=on=>{
          if(input) input.checked=on;
          let prev='',count=0;
          for(let j=0;j<12;j++){
            angle.click();
            const frame=canvas.toDataURL();
            count=frame===prev?count+1:1;
            if(count===3 && frame.length>30000) return frame;
            prev=frame;
          }
          throw Error('Unstable view '+yaw);
        };
        document.querySelector('[data-gear="eyes"]').click();
        const old=draw(false),frames={Parent:old};
        if(input){
          frames.Current=draw(true);
          if(draw(false)!==old) throw Error('Failed to restore hair');
          if(yaw===90 || yaw===125 || yaw===-90 || yaw===-125) {
            document.querySelector('[data-gear="temple"]').click();
            frames.Detail=draw(true);
            frames.Prior=draw(false);
          }
        }
        return frames;
      },{yaw,i});
      for(const [name,frame] of Object.entries(images)){
        const prefix=i && name==='Parent'?'Restored':name;
        writeFileSync(dir+'/'+prefix+yaw+'.png',Buffer.from(frame.split(',')[1],'base64'),{flag:'wx'});
      }
      assert.deepEqual(errors,[]);
      console.log(i,yaw);
    }
  }
} finally {await browser.close()}
