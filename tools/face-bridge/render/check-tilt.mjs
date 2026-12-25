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
      el('sculpt').checked=stage===30;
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
  const art=await p.evaluate(()=>{
    document.getElementById('art').click();
    return [window.stable(29),window.stable(30)];
  });
  save('ArtBefore',art[0]);
  save('Art30',art[1]);
  await p.addStyleTag({content:'canvas{width:1080px!important;height:1080px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===1080);
  const sheets={
    Angles:['0,23','0,-15','0,-30','32,-25'],
    Detail:['0,23','32,23','0,-30','32,-25'],
    Underside:['0,-15','0,-25','0,-30','0,-35'],
    Level:['0,0','14,0','32,0','45,0']
  };
  for(const [name,views] of Object.entries(sheets)) {
    const png=await p.evaluate(({name,views})=>{
      const el=id=>document.getElementById(id);
      const close=['Detail','Underside'].includes(name);
      const w=close?490:366,h=close?278:366;
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      sheet.width=w*views.length;sheet.height=(h+32)*2;
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='17px system-ui';
      for(const [i,view] of views.entries()) {
        document.querySelector('[data-angle="'+view+'"]').click();
        const frames=[];
        for(const [row,version] of [29,30].entries()) {
          frames.push(window.stable(version));
          const x=w*i,y=(h+32)*row;
          if(close) ctx.drawImage(el('canvas'),295,615,w,h,x,y,w,h);
          else ctx.drawImage(el('canvas'),155,108,770,770,x,y,w,h);
          ctx.fillText(version+'     /     '+view.split(',').join('°   ')+'°',x+13,y+h+22);
        }
        if((frames[0]===frames[1])!==(name==='Level')) throw Error('Unexpected effect '+view);
        if(window.stable(29)!==frames[0]) throw Error('Restore '+view);
        if(i===2 && name==='Angles') {
          el('active').checked=false;
          if(window.stable(30)!==window.stable(29)) throw Error('View correction disabled');
          el('active').checked=true;
          if(window.stable(30)!==frames[1]) throw Error('View correction restore');
        }
      }
      return sheet.toDataURL().split(',')[1];
    },{name,views});
    assert.deepEqual(errors,[]);
    save(name,png);
    console.log(name+' passed');
  }
} finally {await browser.close()}
