import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {weights} from './view-fit.mjs';

const [html,out,mode]=process.argv.slice(2);
const lashes=mode==='--lashes',gold=mode==='--gold';
const version=gold?39:lashes?38:37;
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1200,height:1100}});
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  const save=(name,data)=>writeFileSync(out+'/'+name+'.png',Buffer.from(data,'base64'),{flag:'wx'});
  async function open(w,h) {
    await p.goto(pathToFileURL(html).href);
    await p.waitForSelector('#controls:enabled',{timeout:60000});
    await p.addStyleTag({content:`canvas{width:${w}px!important;height:${h}px!important}`});
    await p.waitForFunction(w=>document.querySelector('canvas').width===w,w);
    await p.evaluate(({lashes,gold})=>{
      const el=id=>document.getElementById(id);
      if(el('aperture')?.dataset.anchor!=='true' || !!el('aperture').dataset.lashes!==lashes ||
        !!el('aperture').dataset.gold!==gold) throw Error('Expected anchor viewer');
      window.stable=on=>{
        const control=el('aperture');
        control.checked=on;
        let prev='',count=0;
        for(let j=0;j<16;j++){
          control.dispatchEvent(new Event('input',{bubbles:true}));
          const frame=el('canvas').toDataURL();
          count=frame===prev?count+1:1;
          if(count===3 && frame.length>50000) return frame.split(',')[1];
          prev=frame;
        }
        throw Error('Unstable frame');
      };
    },{lashes,gold});
    assert.deepEqual(errors,[]);
  }
  await open(850,800);
  const art=await p.evaluate(()=>{
    document.getElementById('art').click();
    return [window.stable(false),window.stable(true)];
  });
  assert(art[0]!==art[1]);
  save('Art'+(version-1),art[0]);save('Art'+version,art[1]);
  if(gold) {
    const baked=await p.evaluate(()=>{
      const el=id=>document.getElementById(id);
      const draw=()=>window.stable(true);
      const live=draw();
      for(const name of ['ring','spark','glide','amber']) {
        const slider=el(name),value=slider.value;
        slider.value=0;
        slider.dispatchEvent(new Event('input',{bubbles:true}));
        if(draw()===live) throw Error('Unresponsive '+name);
        slider.value=value;
        slider.dispatchEvent(new Event('input',{bubbles:true}));
        if(draw()!==live) throw Error('Restore '+name);
      }
      el('iris').click();
      const a=window.stable(false),b=draw();
      if(a===b || b===live) throw Error('Missing static iris comparison');
      el('iris').click();
      if(draw()!==live) throw Error('Iris light reset');
      return b;
    });
    save('Baked39',baked);
  }
  await open(1280,1280);
  const cases={
    Compare:[[-32,0],[32,0]],
    Sweep:[[-50,0],[-16,4],[0,0],[16,4],[50,0],[78,0]],
    Blink:[[32,0,0],[32,0,37],[32,0,65],[32,0,100]],
    Gaze:[[-32,0,0,-6],[-32,0,0,6],[32,0,0,-6],[32,0,0,6]],
    Tilt:[[0,23],[0,-30],[35,20],[35,-20]],
    Control:[[32,0,0,0,false],[-32,0,100]]
  };
  for(const [name,rows] of Object.entries(cases)) {
    const poses=rows.map(([yaw,pitch,blink=0,gaze=0,fit=true])=>({
      yaw,pitch,blink,gaze,fit,
      change:gold ? blink<100 : lashes || fit && weights(yaw,pitch,blink/100).slice(0,2).some(v=>v>0)
    }));
    const data=await p.evaluate(({poses,version})=>{
      const el=id=>document.getElementById(id);
      const canvas=el('canvas'),button=document.querySelector('button[data-angle]');
      const sheet=document.createElement('canvas'),g=sheet.getContext('2d');
      const w=700,h=208;
      sheet.width=w*2;sheet.height=poses.length*(h+26);
      g.fillStyle='#171a23';g.fillRect(0,0,sheet.width,sheet.height);
      g.font='15px system-ui';
      for(const [i,pose] of poses.entries()){
        const {yaw,pitch,blink,gaze,fit,change}=pose;
        el('active').checked=fit;
        for(const [id,value] of [['blink',blink],['aimX',gaze]]){
          el(id).value=value;el(id).dispatchEvent(new Event('input',{bubbles:true}));
        }
        button.dataset.angle=yaw+','+pitch;
        button.click();
        const frames=[];
        for(const on of [false,true]){
          frames.push(window.stable(on));
          const x=(i%2)*w,y=(Math.floor(i/2)+Number(on)*poses.length/2)*(h+26);
          g.drawImage(canvas,640-w/2,718-h/2,w,h,x,y,w,h);
          g.fillStyle=on?'#92e1cc':'#ffdfb0';
          const detail=(blink?'   감기 '+blink+'%':'')+(gaze?'   시선 '+gaze+'°':'')+(fit?'':'   시점 보정 끔');
          g.fillText((on?version:version-1)+'     '+el('angle').textContent+detail,x+14,y+h+18);
        }
        if((frames[0]!==frames[1])!==change || window.stable(false)!==frames[0])
          throw Error('Unexpected orbit comparison '+name+' '+JSON.stringify(pose));
      }
      return sheet.toDataURL().split(',')[1];
    },{poses,version});
    save(name,data);
    assert.deepEqual(errors,[]);
    console.log(name,poses.length,'passed');
  }
} finally {await browser.close()}
