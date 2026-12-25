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
      el('hair').checked=active;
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
  const shots=await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    const frames={};
    function pose(yaw) {
      document.querySelector('[data-angle="'+yaw+',0"]').click();
    }
    function sheet(name,views) {
      const target=document.createElement('canvas'),ctx=target.getContext('2d');
      const w=384,h=392;
      target.width=w*views.length;target.height=2*(h+32);
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,target.width,target.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      for(const [i,[yaw,key]] of views.entries()) {
        pose(yaw);
        const ab=[];
        for(const row of [0,1]) {
          ab.push(window.stable(!!row,key));
          const x=w*i,y=(h+32)*row;
          const size=yaw>=145?800:576;
          ctx.drawImage(el('canvas'),400-size/2,yaw>=145?0:24,size,size,x,y,w,h);
          ctx.fillText((27+row)+'    /    시점 '+yaw+'°     광원 '+key+'°',x+13,y+h+22);
        }
        if(ab[0]===ab[1] || window.stable(false,key)!==ab[0]) throw Error('A/B '+yaw);
        if(!i) {
          window.set('pigment',0);
          if(window.stable(true,key)!==ab[0]) throw Error('Zero strength');
          el('resetHair').click();
          for(const [control,value] of [['band',86],['shine',0]]) {
            window.set(control,value);
            if(window.stable(true,key)===ab[1]) throw Error('Inactive '+control);
            el('resetHair').click();
            if(window.stable(true,key)!==ab[1]) throw Error('Reset');
          }
        }
      }
      frames[name]=target.toDataURL().split(',')[1];
    }
    sheet('Sweep',[[0,24],[45,24],[86,24],[145,24]]);
    sheet('Lights',[[14,-78],[14,78],[14,140],[180,140]]);
    el('artHair').click();
    frames.ArtBefore=window.stable(false,24);
    frames.ArtAfter=window.stable(true,24);
    frames.ArtSide=window.stable(true,-78);
    return frames;
  });
  assert.deepEqual(errors,[]);
  for(const [name,data] of Object.entries(shots)) save(name,data);
  console.log('Hair checks passed');
  await p.addStyleTag({content:'canvas{width:850px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===850);
  const faces=await p.evaluate(()=>{
    document.getElementById('art').click();
    return [window.stable(false,24),window.stable(true,24)];
  });
  assert.deepEqual(errors,[]);
  assert.notEqual(faces[0],faces[1]);
  save('FaceBefore',faces[0]);
  save('FaceAfter',faces[1]);
  if(await p.locator('#jaw').count()) {
    await p.addStyleTag({content:'canvas{width:1100px!important;height:1100px!important}'});
    await p.waitForFunction(()=>document.querySelector('canvas').width===1100);
    const comparison=await p.evaluate(()=>{
      const el=id=>document.getElementById(id);
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      const w=548,h=265;
      sheet.width=w*3;sheet.height=(h+34)*3;
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='17px system-ui';
      for(const [i,yaw] of [0,14,45].entries()) {
        document.querySelector('[data-angle="'+yaw+',0"]').click();
        const frames=[];
        for(const [row,title] of ['25e · 선 끔','25e · 26차 경계선','볼·턱선 보정 시안 · 26차 경계선'].entries()) {
          el('edge').value=row?'ink':'bare';
          el('jaw').checked=row===2;
          frames.push(window.stable(true,24));
          const x=w*i,y=(h+34)*row;
          ctx.drawImage(el('canvas'),276,621,w,h,x,y,w,h);
          ctx.fillText(yaw+'°     /     '+title,x+14,y+h+23);
        }
        if(new Set(frames).size!==3) throw Error('Jaw modes '+yaw);
        window.set('jawAmount',0);
        if(window.stable(true,24)!==frames[1]) throw Error('Jaw zero');
        window.set('jawAmount',100);
        el('jaw').checked=false;
        if(window.stable(true,24)!==frames[1]) throw Error('Jaw restore');
      }
      return sheet.toDataURL().split(',')[1];
    });
    assert.deepEqual(errors,[]);
    save('Jaw',comparison);
    console.log('Jaw checks passed');
  }
} finally {await browser.close()}
