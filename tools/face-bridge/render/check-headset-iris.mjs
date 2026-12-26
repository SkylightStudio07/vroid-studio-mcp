import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1100,height:1100}});
  const errors=[];
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  p.on('console',e=>{if(e.type()==='error') {errors.push(e.text());console.error(e.text())}});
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
    window.stable=(stage,key=24)=>{
      el('iris').checked=stage===31;
      let last='',count=0;
      for(let i=0;i<24;i++) {
        window.set('lamp',key);
        const frame=el('canvas').toDataURL();
        count=frame===last?count+1:1;
        if(count===3 && frame.length>50000) return frame.split(',')[1];
        last=frame;
      }
      throw Error('Unstable frame at '+[stage,key,el('aimX').value,el('aimY').value,el('seek').value,last.length].join('/'));
    };
  });
  const art=await p.evaluate(()=>{
    document.getElementById('art').click();
    return [window.stable(30),window.stable(31)];
  });
  assert.notEqual(art[0],art[1]);
  assert.deepEqual(errors,[]);
  save('ArtBefore',art[0]);
  save('Art31',art[1]);
  await p.addStyleTag({content:'canvas{width:1080px!important;height:1080px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===1080);
  for(const kind of ['Gaze','Eyes','Light','Tilt']) {
    const shot=await p.evaluate(kind=>{
      const el=id=>document.getElementById(id);
      const set=window.set,stable=window.stable;
      el('resetIris').click();
      el('eyes').click();
      const pair=kind==='Eyes',turn=kind==='Tilt';
      const w=pair?1080:turn?360:448,h=pair?328:turn?360:280;
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      sheet.width=pair?w:w*4;sheet.height=2*(h+32);
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      for(let i=0;i<(pair?1:4);i++) {
        const key=kind==='Light'?[-78,24,78,140][i]:24;
        const aim=kind==='Gaze'?[[-6,0],[6,0],[0,4],[0,-4]][i]:[0,0];
        const angle=['0,0','32,0','0,23','0,-30'][i];
        if(turn) document.querySelector('[data-angle="'+angle+'"]').click();
        set('aimX',aim[0]);set('aimY',aim[1]);
        const frames=[];
        for(const [row,stage] of [30,31].entries()){
          frames.push(stable(stage,key));
          const x=i*w,y=row*(h+32);
          if(turn) ctx.drawImage(el('canvas'),200,233,680,680,x,y,w,h);
          else ctx.drawImage(el('canvas'),pair?0:568,540-h/2,w,h,x,y,w,h);
          const tag=pair?'정면':turn?angle.split(',').join('°   ')+'°':
            kind==='Light'?'광원 '+key+'°':'시선 '+aim.join('°   ')+'°';
          ctx.fillText(stage+'     /     '+tag,x+14,y+h+22);
        }
        if(frames[0]===frames[1] || stable(30,key)!==frames[0]) throw Error('Switch '+kind);
      }
      return sheet.toDataURL().split(',')[1];
    },kind);
    assert.deepEqual(errors,[]);
    save(kind,shot);
    console.log(kind+' passed');
  }
  await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    el('resetIris').click();el('eyes').click();
    const original=window.stable(31);
    for(const id of ['amber','ring','spark','glide']) {
      window.set(id,0);
      if(original===window.stable(31)) throw Error('Inactive '+id);
      el('resetIris').click();
      if(original!==window.stable(31)) throw Error('Reset '+id);
    }
    for(const angle of ['0,0','32,0','0,23','0,-30']){
      document.querySelector('[data-angle="'+angle+'"]').click();
      window.set('blink',100);
      if(window.stable(30)!==window.stable(31)) throw Error('Iris leak at '+angle);
    }
    el('resetIris').click();
    el('eyes').click();
    for(const [i,clip] of JSON.parse(el('motionData').textContent).clips.entries()){
      document.querySelector('[data-clip="'+i+'"]').click();
      for(const ms of [clip.marks[1]*1000,clip.marks[2]*1000]){
        window.set('seek',Math.round(ms));
        if(window.stable(30)===window.stable(31)) throw Error('Motion '+clip.expression);
      }
      const full=clip.blink.findIndex((v,n)=>n%2===1 && v===1);
      if(full<1) throw Error('Missing blink '+clip.expression);
      window.set('seek',Math.round(clip.blink[full-1]*1000));
      if(window.stable(30)!==window.stable(31)) throw Error('Blink '+clip.expression);
    }
  });
  assert.deepEqual(errors,[]);
  console.log('Controls and closure passed');
} finally {await browser.close()}
