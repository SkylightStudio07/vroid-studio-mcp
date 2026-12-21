import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const [folder,ref,render] = process.argv.slice(2);
const config=JSON.parse(readFileSync(join(folder,'analysis.json'),'utf8'));
const browser=await chromium.launch({channel:'chrome',headless:true});
try {
  const page=await browser.newPage();
  await page.addScriptTag({path:fileURLToPath(new URL('../../texture-studio/portrait.js',import.meta.url))});
  await page.evaluate(()=>{
    window.pixels=async base64=>{
      const img=new Image();
      img.src='data:image/png;base64,'+base64;
      await img.decode();
      if(img.width*img.height>16777216)throw Error('Input too large');
      const c=document.createElement('canvas');c.width=img.width;c.height=img.height;
      const g=c.getContext('2d');g.drawImage(img,0,0);
      return g.getImageData(0,0,c.width,c.height);
    };
  });
  const data=path=>readFileSync(path).toString('base64');
  const study=await page.evaluate(async ({config,ref,render})=>{
    const source=await window.pixels(ref),before=await window.pixels(render);
    const warmth=config.warmth??0,exposure=config.exposure??0;
    const palette=Portrait.palette(source,config.hair).map(([r,g,b])=>
      [r+warmth+exposure,g+exposure,b-warmth+exposure].map(v=>Math.min(255,Math.max(0,v))));
    return {art:Portrait.trace(source,config.art),base:Portrait.trace(before,config.base),palette};
  },{config,ref:data(ref),render:data(render)});
  writeFileSync(join(folder,'trace.json'),JSON.stringify(study,null,2),{flag:'wx'});
  for(const [i,strength] of config.strengths.entries()){
    const out=await page.evaluate(async ({config,study,image,strength})=>{
      const raw=await window.pixels(image);
      const mapped=Portrait.hair(raw,[0,0,raw.width,raw.height],study.palette,strength,config.shine);
      const c=document.createElement('canvas');c.width=raw.width;c.height=raw.height;
      c.getContext('2d').putImageData(mapped,0,0);
      return c.toDataURL().split(',')[1];
    },{config,study,strength,image:data(join(folder,'hair'+i+'.png'))});
    writeFileSync(join(folder,'paint'+i+'.png'),Buffer.from(out,'base64'),{flag:'wx'});
  }
} finally {await browser.close()}
