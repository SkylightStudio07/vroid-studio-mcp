import {chromium} from 'playwright-core';
import {readFileSync,writeFileSync} from 'node:fs';

const [out,mode]=process.argv.slice(2);
if(!out) throw Error('Expected a new PNG path');
if(mode && mode!=='--ruby') throw Error('Unknown lash atlas');
const svg=readFileSync(new URL(mode?'headset-ruby.svg':'headset-ink.svg',import.meta.url));
const browser=await chromium.launch({channel:'chrome'});
try {
  const page=await browser.newPage();
  const png=await page.evaluate(async src=>{
    const artwork=new Image();
    artwork.src='data:image/svg+xml;base64,'+src;
    await artwork.decode();
    if(artwork.width!==2048 || artwork.height!==512) throw Error('Invalid eyelash atlas dimensions');
    const canvas=document.createElement('canvas');
    canvas.width=2048;canvas.height=512;
    canvas.getContext('2d').drawImage(artwork,0,0);
    return canvas.toDataURL().split(',')[1];
  },svg.toString('base64'));
  writeFileSync(out,Buffer.from(png,'base64'),{flag:'wx'});
} finally {await browser.close()}
