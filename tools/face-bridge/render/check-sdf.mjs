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
  await p.waitForSelector('#controls:enabled',{timeout:45000});
  await p.addStyleTag({content:'canvas{width:800px!important;height:800px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===800);
  await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    window.set=(id,value)=>{
      el(id).value=value;
      el(id).dispatchEvent(new Event('input',{bubbles:true}));
    };
    window.stable=(active,key)=>{
      el('sdf').checked=active;
      let last='',count=0;
      for(let i=0;i<12;i++) {
        window.set('lamp',key);
        const frame=el('canvas').toDataURL();
        count=frame===last?count+1:1;
        if(count===3 && frame.length>50000) return frame.split(',')[1];
        last=frame;
      }
      throw Error('Unstable frame');
    };
  });
  for(const [name,views] of Object.entries({
    Sweep:[[0,24],[0,-78],[0,78],[0,140]],
    Pose:[[14,-45],[-14,45],[45,60,1,1700],[86,-78,2,1900]]
  })) {
    const data=await p.evaluate(({views,name})=>{
      const el=id=>document.getElementById(id);
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      const w=430,h=325;
      sheet.width=w*views.length;sheet.height=2*(h+32);
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      for(const [i,[yaw,key,clip=0,ms=0]] of views.entries()) {
        document.querySelector('[data-clip="'+clip+'"]').click();
        window.set('seek',ms);
        document.querySelector('[data-angle="'+yaw+',0"]').click();
        const frames=[];
        for(const row of [0,1]) {
          frames.push(window.stable(!!row,key));
          const x=w*i,y=(h+32)*row;
          ctx.drawImage(el('canvas'),185,277,w,h,x,y,w,h);
          ctx.fillText((26+row)+'    /    시점 '+yaw+'°     광원 '+key+'°',x+13,y+h+22);
          if(row && name==='Sweep' && Math.abs(key)===78) {
            const green=dx=>ctx.getImageData(x+215+dx,y+172,1,1).data[1];
            const delta=green(82)-green(-82);
            if(Math.sign(key)*delta<14) throw Error('Light reversal '+key+' '+delta);
          }
        }
        if(frames[0]===frames[1] || window.stable(false,key)!==frames[0]) throw Error('A/B '+yaw);
        window.set('strength',0);
        if(window.stable(true,key)!==frames[0]) throw Error('Zero strength');
        window.set('strength',100);
        window.set('soft',75);
        if(Math.abs(key)===78 && !yaw && window.stable(true,key)===frames[1]) throw Error('Softness');
        el('resetShade').click();
        if(window.stable(true,key)!==frames[1]) throw Error('Reset');
      }
      return sheet.toDataURL().split(',')[1];
    },{views,name});
    assert.deepEqual(errors,[]);
    save(name,data);
    console.log(name+' passed');
  }
  await p.addStyleTag({content:'canvas{width:850px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===850);
  const art=await p.evaluate(()=>{
    document.querySelector('[data-clip="0"]').click();
    window.set('seek',0);
    document.getElementById('art').click();
    return [window.stable(false,24),window.stable(true,24),window.stable(true,-60)];
  });
  assert.deepEqual(errors,[]);
  assert.equal(new Set(art).size,3);
  ['ArtBefore','ArtAfter','ArtSide'].forEach((name,i)=>save(name,art[i]));
} finally {await browser.close()}
