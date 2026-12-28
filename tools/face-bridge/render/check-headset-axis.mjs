import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [html,dir]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const page=await browser.newPage({viewport:{width:1240,height:1400}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text())});
  await page.goto(pathToFileURL(html).href);
  await page.waitForSelector('#controls:enabled',{timeout:60000});
  await page.addStyleTag({content:'canvas{width:1100px!important;height:1270px!important}'});
  await page.waitForFunction(()=>document.querySelector('canvas').height===1270);
  await page.evaluate(()=>{
    const el=id=>document.getElementById(id),canvas=el('canvas');
    const tile=document.createElement('canvas'),g=tile.getContext('2d');
    tile.width=1100;tile.height=300;
    const update=(id,value)=>{
      const field=el(id);
      if(field.type==='checkbox') field.checked=value;
      else field.value=value;
      field.dispatchEvent(new Event('input',{bubbles:true}));
    };
    document.querySelector('[data-gear="eyes"]').click();
    window.capture=([yaw,gaze=0,blink=0,lit=true])=>{
      update('aimX',gaze);
      update('blink',blink);
      update('iris',lit);
      document.querySelector('[data-orbit="'+yaw+'"]').click();
      const frames=[];
      for(const on of [false,true,false]){
        let prev='',count=0;
        for(let i=0;i<12;i++){
          update('axis',on);
          g.drawImage(canvas,0,485,1100,300,0,0,1100,300);
          const frame=tile.toDataURL();
          count=prev===frame?count+1:1;
          if(count===3 && frame.length>30000){frames.push(frame);break}
          prev=frame;
        }
      }
      if(frames.length!==3 || frames[0]!==frames[2] || (frames[0]===frames[1])!==(blink===100))
        throw Error('Unstable eye comparison '+[yaw,gaze,blink,lit]);
      return frames.slice(0,2);
    };
  });
  for(const [name,poses] of Object.entries({
    Axis:[[0]],Oblique:[[-35],[35]],Gaze:[[0,-6],[0,6]],Closure:[[0,0,50],[0,0,0,false],[0,0,100]]
  })){
    const result=await page.evaluate(async poses=>{
      const sheet=document.createElement('canvas'),g=sheet.getContext('2d');
      const w=poses.length===1?1100:660,h=w*300/1100;
      sheet.width=w*(poses.length===1?1:2);
      sheet.height=(h+30)*(poses.length===1?2:poses.length);
      g.fillStyle='#191a25';g.fillRect(0,0,sheet.width,sheet.height);
      g.font='15px system-ui';
      for(const [i,pose] of poses.entries()){
        const frames=window.capture(pose);
        for(const [j,src] of frames.entries()){
          const img=new Image();img.src=src;await img.decode();
          const x=poses.length===1?0:w*j,y=(poses.length===1?j:i)*(h+30);
          g.drawImage(img,x,y,w,h);
          g.fillStyle=j?'#90edda':'#f6d197';
          const [yaw,gaze,blink,lit]=pose;
          const note=gaze?'시선 '+gaze+'°':blink?'눈 감기 '+blink+'%':lit===false?'기본 텍스처':yaw?yaw+'°':'정면';
          g.fillText((j?'40b   수정 후':'40     수정 전')+'     /     '+note,x+16,y+h+20);
        }
      }
      return sheet.toDataURL().split(',')[1];
    },poses);
    assert.deepEqual(errors,[]);
    writeFileSync(dir+'/'+name+'.png',Buffer.from(result,'base64'),{flag:'wx'});
    console.log(name,'passed');
  }
} finally {await browser.close()}
