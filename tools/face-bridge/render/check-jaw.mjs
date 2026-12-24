import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',headless:true,
  args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:960,height:1100}});
  p.on('pageerror',e=>console.error(e.message));
  await p.goto(pathToFileURL(html).href);
  await p.waitForSelector('#controls:enabled',{timeout:45000});
  await p.addStyleTag({content:'canvas{width:800px!important;height:800px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===800);
  assert.equal(await p.locator('#seek').inputValue(),'0');
  assert.equal(await p.locator('#angle').textContent(),'0°  /  0°');
  const cheek=await p.locator('#parent').getAttribute('data-body')!==null;
  const stage=(await p.locator('header strong').textContent()).split('/').pop().trim();
  const base={'25':'24','25b':'25','25c':'25b','25d':'25c','25e':'25d','25f':'25e'}[stage];
  assert.ok(base && cheek===(stage!=='25'));
  const groups={
    ...(cheek?{Cheek:[[0,0],[-10,0],[10,0],[0,0,0,1250]]}:{}),
    Front:[[0,0],[-32,0],[32,0],[85,0]],
    Below:[[0,23],[0,-15],[0,-30],[32,-25]],
    Motion:[[0,0,0,1600],[0,-20,1,1700],[32,-25,2,1900],[0,0,2,2100]]
  };
  for(const [name,views] of Object.entries(groups)) {
    const sheet=await p.evaluate(({views,stage,base})=>{
      const el=id=>document.getElementById(id),button=document.querySelector('button[data-angle]');
      const table=document.createElement('canvas');
      table.width=1760; table.height=884;
      const ctx=table.getContext('2d');
      ctx.fillStyle='#151922';ctx.fillRect(0,0,table.width,table.height);
      ctx.font='18px Arial';ctx.fillStyle='#fff';
      for(const [i,[yaw,pitch,clip=0,ms=0]] of views.entries()) {
        document.querySelector('[data-clip="'+clip+'"]').click();
        el('seek').value=ms;
        el('seek').dispatchEvent(new Event('input'));
        button.dataset.angle=yaw+','+pitch;
        const stable=()=>{
          let last='',count=0;
          for(let j=0;j<24&&count<3;j++) {
            button.click();
            const frame=el('canvas').toDataURL();
            count=last===frame?count+1:1;
            last=frame;
          }
          if(count!==3 || last.length<40000)throw Error('Unstable render');
          return last;
        };
        const after=stable();
        if(el('blend') && !i) {
          const mix=value=>{
            el('blend').value=value;
            el('blend').dispatchEvent(new Event('input'));
            return stable();
          };
          const parent=mix(0),half=mix(50);
          el('sculpt').click();
          if(stable()!==parent || half===parent || half===after) throw Error('Blend mismatch');
          el('sculpt').click();
          if(mix(100)!==after) throw Error('Failed blend restore');
        }
        for(const row of [0,1]) {
          el('sculpt').click();
          const frame=stable();
          if((frame===after)!==Boolean(row))throw Error('Failed A/B restore');
          const x=i*440,y=row*442;
          ctx.drawImage(el('canvas'),180,215,440,403,x,y,440,403);
          const label=row?stage:base;
          ctx.fillText(label+'    /    yaw '+yaw+'°    pitch '+pitch+'°'+(ms?'    '+ms+' ms':''),x+12,y+429);
        }
      }
      return table.toDataURL().split(',')[1];
    },{views,stage,base});
    writeFileSync(out+'/'+name+'.png',Buffer.from(sheet,'base64'),{flag:'wx'});
    console.log(name,'passed');
  }
} finally {await browser.close()}
