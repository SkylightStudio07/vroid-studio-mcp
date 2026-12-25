import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1100,height:1100}});
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  const save=(name,data)=>writeFileSync(out+'/'+name+'.png',Buffer.from(data,'base64'),{flag:'wx'});
  await p.goto(pathToFileURL(html).href);
  await p.waitForFunction(()=>document.querySelector('#controls:enabled') ||
    document.getElementById('loading')?.textContent.startsWith('WebGL'),null,{timeout:45000});
  assert.deepEqual(errors,[]);
  await p.addStyleTag({content:'canvas{width:850px!important;height:800px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===850);
  await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    window.set=(id,value)=>{
      el(id).value=value;
      el(id).dispatchEvent(new Event('input',{bubbles:true}));
    };
    window.stable=stage=>{
      document.querySelector('input[name=fit][value="'+stage+'"]').checked=true;
      let last='',count=0;
      for(let i=0;i<12;i++) {
        window.set('lamp',24);
        const frame=el('canvas').toDataURL();
        count=frame===last?count+1:1;
        if(count===3 && frame.length>50000) return frame.split(',')[1];
        last=frame;
      }
      throw Error('Unstable frame');
    };
  });
  const stages=['25e','28','29'];
  const faces=await p.evaluate(stages=>{
    if(document.querySelector('input[name=fit]:checked').value!=='29') throw Error('Default stage');
    document.getElementById('art').click();
    const images=stages.map(window.stable);
    window.set('jawAmount',0);
    if(window.stable('29')!==images[0]) throw Error('Zero strength');
    window.set('jawAmount',50);
    if(images.includes(window.stable('29'))) throw Error('Inactive blend');
    window.set('jawAmount',100);
    if(window.stable('29')!==images[2]) throw Error('Restore');
    return images;
  },stages);
  assert.equal(new Set(faces).size,3);
  assert.deepEqual(errors,[]);
  faces.forEach((frame,i)=>save('Art'+stages[i],frame));
  await p.addStyleTag({content:'canvas{width:960px!important;height:960px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===960);
  const sheets={
    Sweep:['0,0','14,0','45,0','80,0'],
    Tilt:['0,23','0,-15','0,-30','32,-25'],
    Jaw:['-32,0','0,0','32,0','45,0']
  };
  for(const [name,angles] of Object.entries(sheets)) {
    const shot=await p.evaluate(({angles,name,stages})=>{
      const canvas=document.querySelector('#canvas');
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      const close=name==='Jaw',w=close?462:360,h=close?272:360;
      sheet.width=w*angles.length;sheet.height=(h+32)*stages.length;
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      for(const [col,angle] of angles.entries()) {
        document.querySelector('[data-angle="'+angle+'"]').click();
        const images=[];
        for(const [row,stage] of stages.entries()) {
          images.push(window.stable(stage));
          const x=col*w,y=row*(h+32);
          const [yaw,pitch]=angle.split(',');
          if(close) ctx.drawImage(canvas,249,500,w,h,x,y,w,h);
          else ctx.drawImage(canvas,138,100,684,684,x,y,w,h);
          ctx.fillText(stage+'     /     '+yaw+'°   '+pitch+'°',x+14,y+h+22);
        }
        if(new Set(images).size!==3 || window.stable('25e')!==images[0]) throw Error('Stage switch '+angle);
      }
      return sheet.toDataURL().split(',')[1];
    },{angles,name,stages});
    assert.deepEqual(errors,[]);
    save(name,shot);
    console.log(name+' passed');
  }
} finally {await browser.close()}
