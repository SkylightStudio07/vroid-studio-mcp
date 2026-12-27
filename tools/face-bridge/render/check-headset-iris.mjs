import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out,mode]=process.argv.slice(2);
const aperture=mode==='--aperture';
const ink=mode==='--ink';
const lids=mode==='--lids' || aperture || ink;
assert(!mode || lids);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1100,height:1100}});
  const errors=[];
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  p.on('console',e=>{if(e.type()==='error') {errors.push(e.text());console.error(e.text())}});
  const save=(name,data)=>writeFileSync(out+'/'+name+'.png',Buffer.from(data,'base64'),{flag:'wx'});
  async function open(width,height) {
    await p.goto(pathToFileURL(html).href);
    await p.waitForFunction(()=>document.querySelector('#controls:enabled') ||
      document.getElementById('loading')?.textContent.startsWith('WebGL'),null,{timeout:45000});
    assert.deepEqual(errors,[]);
    await p.addStyleTag({content:`canvas{width:${width}px!important;height:${height}px!important}`});
    await p.waitForFunction(w=>document.querySelector('canvas').width===w,width);
    await p.evaluate(lids=>{
      const el=id=>document.getElementById(id);
      if(!!el('lids')!==lids) throw Error('Wrong viewer mode');
      const aperture=!!el('aperture');
      const ink=!!el('linework');
      window.stages=ink?[35,36]:aperture?[34,35]:lids?[31,32]:[30,31];
      window.set=(id,value)=>{
        el(id).value=value;
        el(id).dispatchEvent(new Event('input',{bubbles:true}));
      };
      window.same=async(a,b)=>{
        if(a===b || !aperture) return a===b;
        // Different morph buffers can round a few subpixels differently on the GPU.
        async function pixels(data) {
          const image=new Image();
          image.src='data:image/png;base64,'+data;
          await image.decode();
          const canvas=document.createElement('canvas');
          canvas.width=image.width;canvas.height=image.height;
          const ctx=canvas.getContext('2d');
          ctx.drawImage(image,0,0);
          return ctx.getImageData(0,0,image.width,image.height).data;
        }
        const x=await pixels(a),y=await pixels(b);
        if(x.length!==y.length) return false;
        let count=0;
        for(let i=0;i<x.length;i+=4) {
          const error=Math.max(Math.abs(x[i]-y[i]),Math.abs(x[i+1]-y[i+1]),
            Math.abs(x[i+2]-y[i+2]),Math.abs(x[i+3]-y[i+3]));
          if(error>1 || (error && ++count>32)) return false;
        }
        return true;
      };
      window.stable=(stage,key=24)=>{
        el('iris').checked=stage>=31;
        if(ink) el('linework').checked=stage===36;
        else if(aperture) el('aperture').checked=stage===35;
        else if(lids) el('lids').checked=stage===32;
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
    },lids);
  }
  await open(850,800);
  assert.equal(await p.evaluate(()=>!!document.getElementById('aperture')),aperture);
  assert.equal(await p.evaluate(()=>!!document.getElementById('linework')),ink);
  const art=await p.evaluate(()=>{
    document.getElementById('art').click();
    return window.stages.map(n=>window.stable(n));
  });
  assert.notEqual(art[0],art[1]);
  assert.deepEqual(errors,[]);
  save(ink?'Art35':aperture?'Art34':'ArtBefore',art[0]);
  save(ink?'Art36':aperture?'Art35':lids?'Art32':'Art31',art[1]);
  await p.addStyleTag({content:'canvas{width:1080px!important;height:1080px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===1080);
  const sheets=['Eyes','Gaze','Light','Tilt'];
  if(lids) sheets.push('Blink','Side');
  for(const kind of sheets) {
    const shot=await p.evaluate(async kind=>{
      const el=id=>document.getElementById(id);
      const set=window.set,stable=window.stable;
      el('resetIris').click();
      el('eyes').click();
      const pair=kind==='Eyes',turn=kind==='Tilt' || kind==='Side';
      const w=pair?1080:turn?360:448,h=pair?328:turn?360:280;
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      sheet.width=pair?w:w*4;sheet.height=2*(h+32);
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      for(let i=0;i<(pair?1:4);i++) {
        const key=kind==='Light'?[-78,24,78,140][i]:24;
        const aim=kind==='Gaze'?[[-6,0],[6,0],[0,4],[0,-4]][i]:[0,0];
        const angle=(kind==='Side'?['-32,0','-16,4','16,4','32,0']:['0,0','32,0','0,23','0,-30'])[i];
        const blink=kind==='Blink'?[0,37,65,100][i]:0;
        if(kind==='Blink') set('blink',blink);
        if(turn) document.querySelector('[data-angle="'+angle+'"]').click();
        set('aimX',aim[0]);set('aimY',aim[1]);
        const frames=[];
        for(const [row,stage] of window.stages.entries()){
          frames.push(stable(stage,key));
          const x=i*w,y=row*(h+32);
          if(turn) ctx.drawImage(el('canvas'),200,233,680,680,x,y,w,h);
          else ctx.drawImage(el('canvas'),pair?0:568,540-h/2,w,h,x,y,w,h);
          const tag=pair?'정면':turn?angle.split(',').join('°   ')+'°':
            kind==='Blink'?'감기 '+blink+'%':kind==='Light'?'광원 '+key+'°':'시선 '+aim.join('°   ')+'°';
          ctx.fillText(stage+'     /     '+tag,x+14,y+h+22);
        }
        const restored=stable(window.stages[0],key);
        if((blink===100 && !el('linework') ? !await window.same(...frames) : frames[0]===frames[1]) || !await window.same(restored,frames[0])) {
          window.failure=[frames[0],restored,frames[1]];
          throw Error('Switch '+kind+' '+i);
        }
      }
      return sheet.toDataURL().split(',')[1];
    },kind);
    assert.deepEqual(errors,[]);
    save(kind,shot);
    console.log(kind+' passed');
  }
  // Reopen the saved viewer before checking the interactive controls.
  await open(1080,1080);
  await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    el('resetIris').click();el('eyes').click();
    const [,after]=window.stages;
    const original=window.stable(after);
    const controls=['amber','ring','spark','glide'];
    if(el('lids')) controls.push('cast','tint','lash','fold','tip');
    for(const id of controls) {
      window.set(id,0);
      if(original===window.stable(after)) throw Error('Inactive '+id);
      el('resetIris').click();
      el('resetLids')?.click();
      if(original!==window.stable(after)) throw Error('Reset '+id);
    }
  });
  await open(1080,1080);
  await p.evaluate(async()=>{
    const el=id=>document.getElementById(id);
    const [before,after]=window.stages;
    for(const angle of ['0,0','32,0','0,23','0,-30']){
      document.querySelector('[data-angle="'+angle+'"]').click();
      window.set('blink',100);
      const first=window.stable(before),second=window.stable(after);
      if((await window.same(first,second))===!!el('linework')) {
        window.failure=[first,second];
        throw Error('Eye leak at '+angle);
      }
    }
    el('resetIris').click();
    el('eyes').click();
    for(const [i,clip] of JSON.parse(el('motionData').textContent).clips.entries()){
      document.querySelector('[data-clip="'+i+'"]').click();
      for(const ms of [clip.marks[1]*1000,clip.marks[2]*1000]){
        window.set('seek',Math.round(ms));
        if(window.stable(before)===window.stable(after)) throw Error('Motion '+clip.expression);
      }
      const full=clip.blink.findIndex((v,n)=>n%2===1 && v===1);
      if(full<1) throw Error('Missing blink '+clip.expression);
      window.set('seek',Math.round(clip.blink[full-1]*1000));
      if((await window.same(window.stable(before),window.stable(after)))===!!el('linework')) throw Error('Blink '+clip.expression);
    }
  });
  assert.deepEqual(errors,[]);
  console.log('Controls and closure passed');
} catch(e) {
  const frames=await browser.contexts()[0]?.pages()[0]?.evaluate(()=>window.failure);
  frames?.forEach((data,i)=>writeFileSync(out+'/Failed'+i+'.png',Buffer.from(data,'base64')));
  throw e;
} finally {await browser.close()}
