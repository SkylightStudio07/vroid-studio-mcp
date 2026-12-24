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
  p.on('console',e=>{
    if(e.type()==='error') errors.push(e.text());
    if(e.text().startsWith('Split rows')) console.log(e.text());
  });
  await p.goto(pathToFileURL(html).href);
  await p.waitForSelector('#controls:enabled',{timeout:45000});
  await p.addStyleTag({content:'canvas{width:800px!important;height:800px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===800);
  for(const [name,views] of Object.entries({
    Sweep:[[10,0],[12,0],[14,0],[-14,0]],
    Pose:[[0,0],[32,0],[45,0,1,1700],[86,0,2,1900]]
  })) {
    const data=await p.evaluate(({views,name})=>{
      const el=id=>document.getElementById(id);
      const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d');
      const close=name==='Sweep',w=close?300:430,h=close?226:325;
      sheet.width=w*views.length;sheet.height=3*(h+32);
      ctx.fillStyle='#171a23';ctx.fillRect(0,0,sheet.width,sheet.height);
      ctx.fillStyle='#ffdfb0';ctx.font='16px system-ui';
      function change(id,value) {
        el(id).value=value;el(id).dispatchEvent(new Event('input',{bubbles:true}));
      }
      function stable(mode) {
        let last='',count=0;
        for(let j=0;j<12;j++) {
          change('edge',mode);
          const frame=el('canvas').toDataURL();
          count=frame===last?count+1:1;
          if(count===3 && frame.length>50000) return frame;
          last=frame;
        }
        throw Error('Unstable '+mode);
      }
      for(const [i,[yaw,pitch,clip=0,ms=0]] of views.entries()) {
        document.querySelector('[data-clip="'+clip+'"]').click();
        change('seek',ms);
        document.querySelector('[data-angle="'+yaw+','+pitch+'"]').click();
        const frames=[],pixels=[];
        for(const [row,mode] of ['stock','bare','ink'].entries()) {
          frames.push(stable(mode));
          const x=w*i,y=(h+32)*row;
          if(close) ctx.drawImage(el('canvas'),yaw>0?188:462,347,150,113,x,y,w,h);
          else ctx.drawImage(el('canvas'),185,277,w,h,x,y,w,h);
          if(close) pixels.push(ctx.getImageData(x,y,w,h).data);
          ctx.fillText(['25e  ·  MToon','25e  ·  선 끔','26  ·  경계선'][row]+'     /     '+yaw+'°',x+13,y+h+22);
        }
        if(new Set(frames).size!==3 || stable('stock')!==frames[0]) throw Error('Mode restore '+yaw);
        if(close && Math.abs(yaw)===14) {
          // A second dark run inside the cheek is the 25e inverted-hull defect.
          const splits=layer=>{
            let count=0,visible=0;
            for(let y=115;y<163;y++) {
              let last=-1;
              for(let x=80;x<185;x++) {
                const offset=4*(y*w+(yaw>0?x:w-1-x));
                if(Math.abs(pixels[1][offset]-pixels[layer][offset])<25) continue;
                if(last>=0 && x-last>=4) {count++;break}
                last=x;
              }
              if(last>=0) visible++;
            }
            if(layer===2 && visible<36) throw Error('Missing outer contour '+yaw+' '+visible);
            return count;
          };
          const before=splits(0),after=splits(2);
          if(before<8 || after>1) throw Error('Cheek split rows '+yaw+' '+before+' / '+after);
          console.info('Split rows',yaw,before,after);
        }
        if(!i || yaw===86) {
          const regions=close?['cheek']:yaw===86?['bridge','lip']:['chin'];
          for(const id of regions) {
            change(id+'Width',3);
            const bold=stable('ink');
            change(id+'Color','#00ff00');
            if(bold===frames[2] || stable('ink')===bold) throw Error('Inactive '+id);
            el('resetEdge').click();
            if(stable('ink')!==frames[2]) throw Error('Reset '+id);
          }
        }
      }
      return sheet.toDataURL().split(',')[1];
    },{views,name});
    assert.deepEqual(errors,[]);
    writeFileSync(out+'/'+name+'.png',Buffer.from(data,'base64'),{flag:'wx'});
    console.log(name+' passed');
  }
  await p.addStyleTag({content:'canvas{width:850px!important}'});
  await p.waitForFunction(()=>document.querySelector('canvas').width===850);
  const matched=await p.evaluate(()=>{
    const el=id=>document.getElementById(id);
    document.querySelector('[data-clip="0"]').click();
    return ['stock','bare','ink','pressure'].map(mode=>{
      if(mode==='pressure') {
        el('pressure').value=100;
        mode='ink';
      }
      el('edge').value=mode;
      let last='',count=0;
      for(let j=0;j<12 && count<3;j++) {
        el('art').click();
        const frame=el('canvas').toDataURL();
        count=frame===last?count+1:1;
        last=frame;
      }
      if(count!==3 || last.length<50000) throw Error('Unstable reference');
      return last.split(',')[1];
    });
  });
  assert.deepEqual(errors,[]);
  assert.equal(new Set(matched).size,4);
  for(const [i,name] of ['Stock','Bare','Ink','Pressure'].entries())
    writeFileSync(out+'/Art'+name+'.png',Buffer.from(matched[i],'base64'),{flag:'wx'});
} finally {await browser.close()}
