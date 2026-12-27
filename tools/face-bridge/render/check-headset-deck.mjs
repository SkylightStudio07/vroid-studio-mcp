import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,out,mode]=process.argv.slice(2);
const flow=mode==='--flow', previous=flow?33:32;
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const p=await browser.newPage({viewport:{width:1200,height:1150}});
  const errors=[];
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  p.on('console',e=>{if(e.type()==='error') {errors.push(e.text());console.error(e.text())}});
  const save=(name,data)=>writeFileSync(out+'/'+name+'.png',Buffer.from(data,'base64'),{flag:'wx'});
  await p.goto(pathToFileURL(html).href);
  await p.waitForFunction(()=>document.querySelector('#controls:enabled') ||
    document.getElementById('loading')?.textContent.startsWith('WebGL'),null,{timeout:45000});
  assert.deepEqual(errors,[]);
  const size=async(w,h)=>{
    await p.addStyleTag({content:`canvas{width:${w}px!important;height:${h}px!important}`});
    await p.waitForFunction(w=>document.querySelector('canvas').width===w,w);
  };
  await size(740,860);
  await p.evaluate(previous=>{
    window.previous=previous;
    if(!!document.getElementById('flowLight')!==(previous===33)) throw Error('Unexpected viewer mode');
    const el=id=>document.getElementById(id);
    window.stable=after=>{
      el('deck').checked=after;
      let last='',count=0;
      for(let i=0;i<24;i++){
        el('deck').dispatchEvent(new Event('input'));
        const frame=el('canvas').toDataURL();
        count=frame===last?count+1:1;
        if(count===3 && frame.length>50000) return frame.split(',')[1];
        last=frame;
      }
      throw Error('Unstable frame');
    };
    window.sheet=(cols,rows)=>{
      const sheet=document.createElement('canvas');
      sheet.width=cols*360;
      sheet.height=rows*450;
      const ctx=sheet.getContext('2d');
      ctx.fillStyle='#1c1d26';
      ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.font='bold 16px sans-serif';
      ctx.fillStyle='#f4d295';
      window.add=(label,x,y)=>{
        ctx.fillText(label,360*x+14,450*y+22);
        ctx.drawImage(el('canvas'),360*x+1,450*y+31,358,416);
        return sheet.toDataURL().split(',')[1];
      };
    };
  },previous);
  for(const [name,angles] of [['Rear',[180,135,-135,90]],['Front',[0,45,-45,-90]]]){
    await p.evaluate(()=>window.sheet(4,2));
    for(const [i,angle] of angles.entries()){
      const [before,after,sheet,reset]=await p.evaluate(([i,angle])=>{
        document.querySelector('[data-tail="'+angle+'"]').click();
        const before=window.stable(false);
        window.add(window.previous+'    /    '+angle+'°',i,0);
        const after=window.stable(true);
        const sheet=window.add((window.previous+1)+'    /    '+angle+'°',i,1);
        return [before,after,sheet,window.stable(false)===before];
      },[i,angle]);
      assert(before!==after && reset,'switch or reset failed at '+angle);
      if(angle===180) {save('Back'+previous,before);save('Back'+(previous+1),after)}
      if(i===3) save(name,sheet);
    }
  }
  if(flow) {
    const [plain,light]=await p.evaluate(()=>{
      const el=id=>document.getElementById(id);
      const change=(id,x)=>{
        el(id).value=x;
        el(id).dispatchEvent(new Event('input'));
      };
      document.querySelector('[data-tail="180"]').click();
      const original=window.stable(true);
      el('flowLight').click();
      const plain=window.stable(true);
      el('flowLight').click();
      if(plain===original || window.stable(true)!==original) throw Error('Shader reset');
      change('flowShadow',0);
      if(original===window.stable(true)) throw Error('Inactive cavity');
      change('flowShadow',88);
      if(original!==window.stable(true)) throw Error('Cavity reset');
      window.sheet(3,2);
      let light;
      for(const [i,key] of [-78,24,140].entries()) {
        change('lamp',key);
        el('flowLight').click();
        window.stable(true);
        window.add('34   /   Base    '+key+'°',i,0);
        el('flowLight').click();
        window.stable(true);
        light=window.add('34   /   Light    '+key+'°',i,1);
      }
      change('lamp',24);
      return [plain,light];
    });
    save('Geometry',plain);
    save('Light',light);
  }
  await p.clock.install({time:new Date('2026-01-01T00:00:00Z')});
  await p.clock.pauseAt(new Date('2026-01-01T00:00:02Z'));
  const rest=await p.evaluate(()=>{
    document.querySelector('[data-tail="180"]').click();
    const rest=window.stable(true);
    document.getElementById('sway').click();
    return rest;
  });
  await p.clock.runFor(864);
  const moved=await p.evaluate(()=>window.stable(true));
  assert(moved!==rest);
  save('Sway',moved);
  const reset=await p.evaluate(()=>{
    const button=document.getElementById('sway');
    button.click();
    if(button.getAttribute('aria-pressed')!=='false') throw Error('Stop failed');
    return window.stable(true);
  });
  if(flow) {
    const baseline=await p.evaluate(()=>{
      const rest=window.stable(false);
      if(!document.getElementById('flowLight').disabled) throw Error('Inactive controls enabled');
      document.getElementById('sway').click();
      return rest;
    });
    await p.clock.runFor(864);
    const motion=await p.evaluate(()=>window.stable(false));
    assert(motion!==baseline && motion!==moved);
    save('Sway33',motion);
    await p.evaluate(()=>{
      window.stable(true);
      if(document.getElementById('sway').getAttribute('aria-pressed')!=='false')
        throw Error('Spring settings changed during motion');
    });
  }
  await p.clock.resume();
  if(reset!==rest){
    // Allow at most four single-level rounding differences across separate GPU passes.
    const delta=await p.evaluate(async images=>{
      const c=document.createElement('canvas'), ctx=c.getContext('2d');
      const bytes=[];
      for(const src of images){
        const im=new Image();
        im.src='data:image/png;base64,'+src;
        await im.decode();
        c.width=im.width;c.height=im.height;
        ctx.drawImage(im,0,0);
        bytes.push(ctx.getImageData(0,0,c.width,c.height).data);
      }
      return bytes[0].reduce((sum,x,i)=>sum+Math.abs(x-bytes[1][i]),0);
    },[rest,reset]);
    console.log('reset channel error sum',delta);
    assert(delta<=4);
  }
  await size(850,800);
  const art=await p.evaluate(()=>{
    document.getElementById('art').click();
    return [window.stable(false),window.stable(true)];
  });
  save('Reference'+previous,art[0]);save('Art'+(previous+1),art[1]);
  assert.deepEqual(errors,[]);
  console.log(flow?'HEADSET_FLOW_PASS':'HEADSET_DECK_PASS');
}finally{await browser.close()}
