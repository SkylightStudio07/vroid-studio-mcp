// Dedicated app at model selection. Run npm ci in tools/face-bridge/render first.
import { chromium } from '../face-bridge/render/node_modules/playwright-core/index.mjs';
import { start, call } from './studio.mjs';
import { once } from 'node:events';
import { mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import assert from 'node:assert/strict';

const [folder, reference, recipe] = process.argv.slice(2);
if (!folder) throw Error('Pass a new test directory and optionally reference.png and mapping.json');
await mkdir(folder);
assert.equal((await call('state')).in_edit, false, 'Use a dedicated app at its main menu');
await call('create',{gender:'female'});
const server=start();
await once(server,'listening');
const url=server.studioUrl;
const browser=await chromium.launch({channel:'chrome',headless:true});
try {
  const page=await browser.newPage({viewport:{width:1330,height:930}});
  page.setDefaultTimeout(45000);
  page.on('pageerror',e=>console.error(e));
  const ready=async()=>{
    await page.waitForFunction(()=>!document.querySelector('#panel').disabled);
    if(await page.locator('#message.err').count()) throw Error(await page.locator('#message').innerText());
  };
  const click=async id=>{await page.locator('#'+id).click();await ready()};
  await page.goto(url);
  await ready();
  const targets=await call('texture_targets',{section:'Face'});
  const target=targets.targets.find(t=>t.group_type.endsWith('.Iris'));
  await page.selectOption('#target',target.target_id);
  await ready();
  const {layers}=await call('texture_layers',{target_id:target.target_id});
  const ids={target_id:target.target_id,layer_id:layers[0].layer_id};
  const info=()=>call('texture_layer_info',ids);
  const base=await info();
  await call('camera',{action:'frame',region:'face',angle:'front'});
  async function stable(label) {
    let last, count=0;
    const until=Date.now()+20000;
    while(Date.now()<until){
      const image=await call('screenshot',{mode:'inline'});
      count=last?.equals(image)?count+1:1;
      last=image;
      if(count===3){
        assert(await page.evaluate(async png=>{
          const img=new Image();img.src='data:image/png;base64,'+png;await img.decode();
          const c=document.createElement('canvas');c.width=img.width;c.height=img.height;
          const g=c.getContext('2d');g.drawImage(img,0,0);
          const data=new Uint32Array(g.getImageData(0,0,c.width,c.height).data.buffer);
          return data.some(v=>v!==data[0]);
        },image.toString('base64')));
        await writeFile(join(folder,label+'.png'),image);
        return image;
      }
    }
    throw Error('No stable frames');
  }
  const before=await stable('before');
  const out=join(targets.workspace_root,'qa',crypto.randomUUID());
  const file=n=>join(out,n+'.png');
  const src=await call('texture_export',{...ids,output_path:file('base')});
  const strip=[[0,0,0,512],[510,0,510,512],[1024,0,1024,512]];
  const project=(values={},args={})=>call('texture_project',{...ids,expected_revision:base.revision,
    input_path:src.texture_path,output_path:file(crypto.randomUUID()),mapping:JSON.stringify({source:strip,target:strip,...values}),...args});
  const same=await project();
  assert.equal(same.pixel_sha256,base.pixel_sha256);
  assert.equal(same.changed_pixels,0);
  await assert.rejects(project({source:strip.slice(1)}),/INVALID_PROJECTION/);
  await assert.rejects(project({target:[strip[0],strip[2],strip[1]]}),/INVALID_PROJECTION/);
  await assert.rejects(project({low:200,high:200}),/INVALID_PROJECTION/);
  await assert.rejects(project({mode:'typo'}),/INVALID_PROJECTION/);
  await assert.rejects(project({mode:'iris',second_target:strip}),/INVALID_PROJECTION/);
  await assert.rejects(project({},{expected_revision:base.revision+1}),/STALE_TEXTURE_TARGET/);
  await assert.rejects(project({},{output_path:file('base')}),/OUTPUT_EXISTS/);
  await assert.rejects(project({},{output_path:'../outside.png'}),/PATH_NOT_ALLOWED/);
  const shift=[[64,0,64,512],[574,0,574,512],[1024,0,1024,512]];
  const light=await project({target:shift,mode:'light',low:80,high:150});
  const ink=await project({target:shift,mode:'ink',low:80,high:150});
  assert(light.changed_pixels>0 && ink.changed_pixels>0 && light.pixel_sha256!==ink.pixel_sha256);
  assert.equal(light.alpha_changes+ink.alpha_changes,0);
  for(const alpha of ['over','replace']){
    const test=await project({target:shift,alpha});
    assert(test.alpha_changes>0);
    await assert.rejects(call('texture_import',{...ids,input_path:test.texture_path,expected_revision:base.revision}),/alpha must match/);
  }
  console.log('PASS identity, mapping guards, alpha guards, ink and highlight isolation');
  await page.setInputFiles('#file',reference||src.texture_path);
  await ready();
  await click('add');
  await click('flip');
  if(recipe){
    await page.setInputFiles('#load',recipe);
    await ready();
  } else {
    await page.selectOption('#mode','ink');
  }
  const dual=await page.inputValue('#mode')==='iris';
  if(dual) await page.check('#pair');
  const preview=page.waitForResponse(r=>r.url().endsWith('/preview'));
  await click('preview');
  const result=await (await preview).json();
  assert(result.changed_pixels>0 && result.alpha_changes===0);
  if(dual) assert(result.palette.length===4 && result.bounds[0]<512 && result.bounds[2]>512);
  assert.equal((await info()).pixel_sha256,base.pixel_sha256);
  await page.screenshot({path:join(folder,'preview.png'),fullPage:true});
  await click('apply');
  assert.equal((await info()).pixel_sha256,result.pixel_sha256);
  const changed=await stable('applied');
  assert(!before.equals(changed));
  const save=resolve(folder,'test.vroid');
  await call('save',{path:save});
  await click('restore');
  assert.equal((await info()).pixel_sha256,base.pixel_sha256);
  assert(before.equals(await stable('restored')));
  await call('main_menu');
  await call('open',{path:save});
  const next=(await call('texture_targets',{section:'Face'})).targets.find(t=>t.group_type.endsWith('.Iris'));
  const layer=(await call('texture_layers',{target_id:next.target_id})).layers[0];
  const check=await call('texture_layer_info',{target_id:next.target_id,layer_id:layer.layer_id});
  assert.equal(check.pixel_sha256,result.pixel_sha256);
  await call('camera',{action:'frame',region:'face',angle:'front'});
  assert(changed.equals(await stable('reopened')));
  const report={changed:result.changed_pixels,alpha:result.alpha_changes,bounds:result.bounds,base:base.pixel_sha256,candidate:result.pixel_sha256};
  await writeFile(join(folder,'report.json'),JSON.stringify(report,null,2));
  console.log('PASS preview, apply and restore',report);
  await call('main_menu');
} finally {
  await browser.close();
  server.close();
}
