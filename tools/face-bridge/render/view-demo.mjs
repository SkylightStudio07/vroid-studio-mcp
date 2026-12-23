import { buildSync } from 'esbuild';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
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
  const hash=createHash('sha256').update(readFileSync(baseline)).digest('hex');
  const midface=['fabdaa0d8a19f429511b2d2331f08f5af0ea79d4debcc46f3e73c19925a718f3',
    '75a858a16a36c7e62651d89d46ce607db17f9e883af6f728885adaf5ff437557'].includes(hash);
  const contour=['4170c38d4727c3225f022eaa7b21dcbfcddf259d4283636a2e300322747abf95',
    'c649e945eb91b18a7ad714e07494eeb3ec9cbda978c4863776dd5c7586c49b34']
    .includes(hash);
  const label=midface?'21차 코와 볼':contour?'볼과 턱끝 수정':jaw?'턱선 수정':'20차 얼굴';
  const parent=midface?'20c':contour?'20b':jaw?'20차':'19차';
  if(midface) {
    const material=previous.meshes[0].primitives[2].material;
    const texture=doc=>doc.materials[material].pbrMetallicRoughness.baseColorTexture.index;
    if(texture(previous)===texture(next)) throw Error('Expected a new face texture');
    const lib=readFileSync(local('../../engine-handoff/unity-runtime/Runtime/Resources/VertexMidface.cginc'),'utf8')
      .replaceAll('float2','vec2').replaceAll('float3','vec3');
    html=html.replace('</fieldset>','<label><input id="nose" type="checkbox" checked>코 그림자 반응</label><label>조명<input type="range" min="-100" max="100" value="45" id="lamp"></label></fieldset>')
      .replace('</main>',`<script type="text/plain" id="midface" data-prior="${texture(previous)}">${lib}</script></main>`);
  }
  if(contour || midface) html=html.replace('<button data-angle="34,0">',
    '<button data-angle="16,4">사선 16°</button><button data-angle="-16,4">반대쪽</button>$&');
  html=html.replaceAll('19　시점별 얼굴',midface?'21　코와 볼 음영':contour?'20c　볼과 턱끝':jaw?'20b　턱선 비교':'20　얼굴 조형')
    .replace('<fieldset id="controls" disabled>', `$&<label><input id="sculpt" type="checkbox" checked>${label}</label>`)
    .replace('<!--parent-->',JSON.stringify(indices))
    .replace('드래그로',`${label}을 끄면 같은 각도에서 ${parent}로 돌아갑니다. 드래그로`);
}
writeFileSync(destination,html.replace('<!--notices-->',()=>notices.replaceAll('&','&amp;').replaceAll('<','&lt;'))
  .replace('<!--script-->',()=>code.replace(/<\/script/gi,'<\\/script'))
  .replace('<!--model-->',()=>readFileSync(model).toString('base64')),{flag:'wx'});
