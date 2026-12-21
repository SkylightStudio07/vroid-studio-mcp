// Run against a dedicated app at its menu with a stock VRoid brush hair test project.
import { chromium } from '../face-bridge/render/node_modules/playwright-core/index.mjs';
import { start, call } from './studio.mjs';
import { once } from 'node:events';
import { mkdir, writeFile, readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import assert from 'node:assert/strict';

const [folder,model,ref,profile] = process.argv.slice(2);
const cfg=JSON.parse(await readFile(profile,'utf8'));
await mkdir(folder);
assert.equal((await call('state')).in_edit,false);
await call('open',{path:resolve(model)});
const hair=await call('hair_appearance');
await call('hair_texture_prepare',{material_id:hair.materials[0].material_id,expected_revision:hair.revision});
const server=start();
await once(server,'listening');
const browser=await chromium.launch({channel:'chrome',headless:true});
const targetFor=(targets,mode)=>targets.find(t=>mode==='lash'?t.group_type.endsWith('.Eyeline'):t.keys?.includes('MainTexture'));
async function idsFor(mode){
  const t=targetFor((await call('texture_targets')).targets,mode);
  const id=t.target_id;
  const layers=(await call('texture_layers',{target_id:id})).layers;
  return {target_id:id,layer_id:layers[0].layer_id};
}
const hashes={};
try{
  const page=await browser.newPage({viewport:{width:1330,height:930}});
  page.setDefaultTimeout(45000);
  page.on('pageerror',e=>console.error(e));
  const ready=async()=>{
    await page.waitForFunction(()=>!document.querySelector('#panel').disabled);
    if(await page.locator('#message.err').count())throw Error(await page.locator('#message').innerText());
  };
  const click=async id=>{await page.locator('#'+id).click();await ready()};
  await page.goto(server.studioUrl);
  await ready();
  await page.setInputFiles('#file',ref);
  await ready();
  for(const mode of ['lash','hair']){
    const ids=await idsFor(mode);
    const info=()=>call('texture_layer_info',ids);
    const orig=await info();
    await page.selectOption('#target',ids.target_id);
    await ready();
    const [x,y,r,b]=mode==='lash'?cfg.art:cfg.hair;
    const recipe={mode,source:[[x,y,x,b],[r,y,r,b]],alpha:mode==='lash'?'over':'preserve',
      target:mode==='lash'?[[543,48,543,220],[923,48,923,220]]:[[0,0,0,orig.height],[orig.width,0,orig.width,orig.height]],
      feather:0,opacity:mode==='lash'?.85:.48,warmth:-7,shine:-5};
    const file=join(folder,mode+'.json');
    await writeFile(file,JSON.stringify(recipe,null,2));
    await page.setInputFiles('#load',file);
    await ready();
    const result=page.waitForResponse(r=>r.url().endsWith('/preview'));
    await click('preview');
    const j=await (await result).json();
    assert(j.changed_pixels>0 && (mode==='lash'?j.alpha_changes>0 && j.bounds[0]>=543:j.alpha_changes===0));
    assert.equal((await info()).pixel_sha256,orig.pixel_sha256);
    await page.screenshot({path:join(folder,mode+'.png'),fullPage:true});
    await click('apply');
    assert.equal((await info()).pixel_sha256,j.pixel_sha256);
    await click('restore');
    assert.equal((await info()).pixel_sha256,orig.pixel_sha256);
    await click('preview');await click('apply');
    assert.equal((await info()).pixel_sha256,j.pixel_sha256);
    hashes[mode]=j.pixel_sha256;
    console.log('PASS',mode,j.changed_pixels,j.alpha_changes);
  }
  const save=resolve(folder,'portrait.vroid');
  await call('save',{path:save});
  await call('main_menu');
  await call('open',{path:save});
  for(const mode of ['lash','hair']){
    const layer=await call('texture_layer_info',await idsFor(mode));
    assert.equal(layer.pixel_sha256,hashes[mode]);
  }
  console.log('PASS both layers after save and reopen');
  await call('main_menu');
}finally{await browser.close();server.close()}
