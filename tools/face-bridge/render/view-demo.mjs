import { buildSync } from 'esbuild';
import { fileURLToPath } from 'node:url';
import { readFileSync,writeFileSync,readdirSync } from 'node:fs';
const [model,destination,baseline]=process.argv.slice(2);
const local=path=>fileURLToPath(new URL(path,import.meta.url));
const code=buildSync({entryPoints:[local('view-demo.js')],bundle:true,write:false,minify:true}).outputFiles[0].text;
const packages=['three',...readdirSync(local('node_modules/@pixiv'),{withFileTypes:true})
  .filter(d=>d.isDirectory()&&d.name.startsWith('three-vrm')).map(d=>'@pixiv/'+d.name)];
const notices=packages.map(name=>name+'\n'+readFileSync(local('node_modules/'+name+'/LICENSE'),'utf8')).join('\n');
let html=readFileSync(local('view-demo.html'),'utf8');
if (baseline) {
  const parts=path=>{
    const bytes=readFileSync(path), end=20+bytes.readUInt32LE(12);
    return [JSON.parse(bytes.subarray(20,end).toString()), bytes.subarray(end+8)];
  };
  const [previous,src]=parts(baseline), [next,dst]=parts(model);
  if(!src.equals(dst.subarray(0,src.length)) ||
     JSON.stringify(previous.meshes[0].extras)!==JSON.stringify(next.meshes[0].extras))
    throw Error('Expected the parent of this portrait');
  const {attributes,targets}=previous.meshes[0].primitives[0];
  const indices=[attributes,...targets].map(v=>[v.POSITION,v.NORMAL??null]);
  if(indices.length!==77 || !indices.flat().every(i=>i===null||Number.isInteger(i)))
    throw Error('Invalid face layout');
  const jaw=targets.every(t=>t.NORMAL!==undefined);
  const label=jaw?'턱선 수정':'20차 얼굴';
  html=html.replaceAll('19　시점별 얼굴',jaw?'20b　턱선 비교':'20　얼굴 조형')
    .replace('<fieldset id="controls" disabled>', `$&<label><input id="sculpt" type="checkbox" checked>${label}</label>`)
    .replace('<!--parent-->',JSON.stringify(indices))
    .replace('드래그로',`${label}을 끄면 같은 각도에서 ${jaw?'20':'19'}차로 돌아갑니다. 드래그로`);
}
writeFileSync(destination,html.replace('<!--notices-->',()=>notices.replaceAll('&','&amp;').replaceAll('<','&lt;'))
  .replace('<!--script-->',()=>code.replace(/<\/script/gi,'<\\/script'))
  .replace('<!--model-->',()=>readFileSync(model).toString('base64')),{flag:'wx'});
