import { buildSync } from 'esbuild';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { readFileSync,writeFileSync,readdirSync } from 'node:fs';
const [model,destination,mode,parent]=process.argv.slice(2);
const tilt=mode==='--tilt';
const flow=mode==='--flow';
const deck=mode==='--deck' || flow;
const lashes=mode==='--lashes';
const gold=mode==='--gold';
const anchor=mode==='--anchor' || lashes || gold;
const aperture=mode==='--aperture' || anchor;
const linework=mode==='--ink';
const hybrid=mode==='--hybrid';
const toon=mode==='--toon' || hybrid;
const cinema=mode==='--cinema' || toon;
const gear=mode==='--gear' || cinema;
const lids=gear || mode==='--lids' || deck || aperture || linework;
const iris=mode==='--iris' || lids;
const baseline=tilt || iris?'--hair':mode;
const local=path=>fileURLToPath(new URL(path,import.meta.url));
const code=buildSync({entryPoints:[local('view-demo.js')],bundle:true,write:false,minify:true}).outputFiles[0].text;
const packages=['three',...readdirSync(local('node_modules/@pixiv'),{withFileTypes:true})
  .filter(d=>d.isDirectory()&&d.name.startsWith('three-vrm')).map(d=>'@pixiv/'+d.name)];
const notices=packages.map(name=>name+'\n'+readFileSync(local('node_modules/'+name+'/LICENSE'),'utf8')).join('\n');
let html=readFileSync(local('view-demo.html'),'utf8');
function deckComparison(bytes,face,sources) {
  if(!parent) throw Error('Expected the previous ponytail VRM');
  const old=readFileSync(parent);
  if(flow) sources=['c255919cfbf1d1841d8310da6b1099f81e4ec100897da61b3dc709e353b915ec',
                    'd9f55ff34db3a3e92210d287f9526f0542b25cdf4946bb73f2056ca257b1efd2'];
  if(!sources.includes(createHash('sha256').update(old).digest('hex')))
    throw Error('Expected a verified Headset '+(flow?'33':'32')+' baseline');
  const length=old.readUInt32LE(12);
  const original=JSON.parse(old.subarray(20,20+length).toString());
  const start=28+bytes.readUInt32LE(12);
  if(!old.subarray(length+28).equals(bytes.subarray(start,start+old.length-length-28)))
    throw Error('Deck input does not preserve the original buffers');
  const restored=structuredClone(face);
  const parts=restored.meshes[2].primitives;
  const prior=original.meshes[2].primitives.slice(14,20);
  for(const [i,part] of prior.entries()) {
    const p=parts[14+i];
    if(flow) {
      for(const [k,type] of Object.entries({POSITION:'VEC3',NORMAL:'VEC3',TEXCOORD_1:'VEC2'})){
        const a=p.attributes[k],entry=restored.accessors[a];
        if(!entry || a<original.accessors.length || entry.type!==type || entry.componentType!==5126 ||
           entry.count!==original.accessors[part.attributes.POSITION].count)
          throw Error('Invalid plume stream '+k);
        if(k==='TEXCOORD_1') delete p.attributes[k];
        else p.attributes[k]=part.attributes[k];
      }
      continue;
    }
    if(p.material!==part.material || p.indices<original.accessors.length ||
       Object.values(p.attributes).some(a=>a<original.accessors.length))
      throw Error('Expected six new ponytail primitives');
    parts[14+i]=part;
  }
  const springs=[];
  if(flow) {
    for(const [i,s] of original.extensions.VRMC_springBone.springs.entries()){
      if(!['VH_Long_Wave','VH_Underflow','VH_Outer_Wave'].includes(s.name)) continue;
      for(const [j,oldJoint] of s.joints.slice(0,-1).entries()){
        const cur=restored.extensions.VRMC_springBone.springs[i].joints[j];
        const before={},after={};
        for(const k of ['stiffness','dragForce','hitRadius']){
          if(!Number.isFinite(cur[k])) throw Error('Missing spring parameter');
          before[k]=oldJoint[k];after[k]=cur[k];cur[k]=oldJoint[k];
        }
        springs.push({name:original.nodes[oldJoint.node].name,before,after});
      }
    }
  }
  restored.accessors.length=original.accessors.length;
  restored.bufferViews.length=original.bufferViews.length;
  restored.buffers=original.buffers;
  if(JSON.stringify(restored)!==JSON.stringify(original))
    throw Error('Unexpected change outside the six hair primitives');
  return flow?{parts:prior,springs}:prior;
}
function atlasComparison(bytes,face,iris=false) {
  if(!parent) throw Error('Expected the previous Headset VRM');
  const old=readFileSync(parent);
  const hash=createHash('sha256').update(old).digest('hex');
  const sources=iris
    ? ['c2069701ed0bf7fd898b58ddb276047cc0a397df8e943c22ecf12d7b4c9b8d3b',
       'c913452ae010a1584c688b9967966d8bea0148b352a75083f82ba3f1224b51d5']
    : ['d0f6225e4ad88e6e4b952e0cd643479b5d0a78adefe36439b7839f837f36c784',
       'e98c9e9b3a627e2ecb1f080354abe1d0487ff78b99b42998c6558454983b92e2'];
  if(!sources.includes(hash)) throw Error('Expected verified Headset '+(iris?'38':'35'));
  const slot=iris?1:5,mapIndex=iris?68:74,marker=iris?'_HeadsetGold39':'_HeadsetInk36';
  const size=old.readUInt32LE(12);
  const prior=JSON.parse(old.subarray(20,20+size).toString());
  const offset=bytes.readUInt32LE(12)+28;
  if(!bytes.subarray(offset,offset+old.length-size-28).equals(old.subarray(size+28)))
    throw Error('Atlas comparison requires the matching original buffer');
  const restored=structuredClone(face);
  const tex=restored.textures.pop(),image=restored.images.pop(),view=restored.bufferViews.pop();
  const png=offset+view.byteOffset;
  if(tex.source!==prior.images.length || image.bufferView!==prior.bufferViews.length ||
     view.byteOffset!==old.length-size-28 || image.mimeType!=='image/png' ||
     bytes.readUInt32BE(png+16)!==2048 || bytes.readUInt32BE(png+20)!==(iris?1024:512))
    throw Error('Unexpected atlas layout');
  const mat=restored.materials[slot];
  if(mat.name!==prior.materials[slot].name+marker) throw Error('Missing atlas marker');
  mat.name=prior.materials[slot].name;
  for(const map of [mat.pbrMetallicRoughness.baseColorTexture,
                    mat.extensions.VRMC_materials_mtoon.shadeMultiplyTexture]) {
    if(map.index!==prior.textures.length) throw Error('Unexpected atlas slot');
    map.index=mapIndex;
  }
  restored.buffers=prior.buffers;
  if(JSON.stringify(restored)!==JSON.stringify(prior)) throw Error('Unexpected edit outside atlas');
  return mapIndex;
}

function lashComparison(bytes,face) {
  const old=readFileSync(parent);
  if(!['47dabc13e4fa5344151a9026d0e1de3189b137aed514b77f1e3328a55018134e',
       '0ec6874bbf2636d173747b9b1c301c3ba06a12a88d42b207c5d69327e000cfb6']
      .includes(createHash('sha256').update(old).digest('hex'))) throw Error('Expected verified Headset 37');
  const size=old.readUInt32LE(12),prior=JSON.parse(old.subarray(20,20+size).toString());
  const bin=bytes.subarray(bytes.readUInt32LE(12)+28);
  if(!bin.subarray(0,old.length-size-28).equals(old.subarray(size+28)))
    throw Error('Expected matching Headset 37 binary prefix');
  const a=prior.meshes[0].primitives[5],b=face.meshes[0].primitives[5];
  const current=[b.attributes,...b.targets];
  for(const [i,stream] of [a.attributes,...a.targets].entries()) {
    for(const [key,index] of Object.entries(stream)) {
      const src=prior.accessors[index],dst=face.accessors[current[i][key]];
      const from=prior.bufferViews[src.bufferView],to=face.bufferViews[dst.bufferView];
      if(dst.count<=src.count || dst.type!==src.type || dst.componentType!==src.componentType ||
         !bin.subarray(from.byteOffset,from.byteOffset+from.byteLength)
          .equals(bin.subarray(to.byteOffset,to.byteOffset+from.byteLength)))
        throw Error('Modified baseline vertices in '+key);
    }
  }
  if(a.indices===b.indices) throw Error('Missing lash triangles');
  return {lashIndices:a.indices};
}

function anchorComparison(bytes,face) {
  if(!parent) throw Error('Expected the Headset 36 source VRM');
  const old=readFileSync(parent);
  const hash=createHash('sha256').update(old).digest('hex');
  if(!['905c9478abbed36f25562d4ed5ec4cc66fdb0bf0ab253865fa4636640e979716',
       '38e8995c7b0b2ec6da6ce28c0602b6a2f3fce2927da990943ea077cf4a48b340'].includes(hash))
    throw Error('Expected verified Headset 36');
  const size=old.readUInt32LE(12);
  const prior=JSON.parse(old.subarray(20,20+size).toString());
  if(!bytes.subarray(bytes.readUInt32LE(12)+28).equals(old.subarray(size+28)))
    throw Error('Anchor comparison requires identical binary data');
  const restored=structuredClone(face);
  const skin=prior.meshes[0].primitives[0];
  for(const p of restored.meshes[0].primitives) {
    for(const [index,n] of [[69,859],[70,861]]) {
      if(p.targets[index].POSITION!==n || p.targets[index].NORMAL!==n+1)
        throw Error('Unexpected orbit streams');
      p.targets[index]=skin.targets[index];
    }
  }
  if(JSON.stringify(restored)!==JSON.stringify(prior)) throw Error('Unexpected edits outside orbits');
  return [skin.attributes,...skin.targets].map(v=>[v.POSITION,v.NORMAL??null]);
}

function apertureComparison(bytes,face) {
  if(!parent) throw Error('Expected the Headset 34 source VRM');
  const old=readFileSync(parent);
  const hash=createHash('sha256').update(old).digest('hex');
  if(!['50a58d962e3212f012e04f12c51fae4a8752cc5156b8ee70f2cd37d85cfa895c',
       'bad46e852da43bf9f0684bbc6afce1174769b6a87671d86fcbebbe3edb69d99d'].includes(hash))
    throw Error('Expected Headset 34');
  const size=old.readUInt32LE(12);
  const prior=JSON.parse(old.subarray(20,20+size).toString());
  const offset=bytes.readUInt32LE(12)+28;
  if(!bytes.subarray(offset,offset+old.length-size-28).equals(old.subarray(size+28)))
    throw Error('Aperture comparison requires the matching original buffer');
  const restored=structuredClone(face);
  const count=prior.accessors.length;
  if(restored.accessors.length!==count+18 || restored.bufferViews.length!==prior.bufferViews.length+18)
    throw Error('Expected updated eye opening and six closures plus two orbit morphs');
  restored.accessors.length=count;
  restored.bufferViews.length=prior.bufferViews.length;
  restored.buffers=prior.buffers;
  const skin=prior.meshes[0].primitives[0];
  for(const p of restored.meshes[0].primitives) {
    for(const [i,j] of [-1,13,14,15,76,77,78,69,70].entries()) {
      const edit=j===-1?p.attributes:p.targets[j],src=j===-1?skin.attributes:skin.targets[j];
      if(edit.POSITION!==count+2*i || edit.NORMAL!==count+2*i+1) throw Error('Unexpected aperture streams');
      edit.POSITION=src.POSITION;
      edit.NORMAL=src.NORMAL;
    }
  }
  if(JSON.stringify(restored)!==JSON.stringify(prior)) throw Error('Unexpected edit outside eye streams');
  return [skin.attributes,...skin.targets].map(v=>[v.POSITION,v.NORMAL??null]);
}

function tiltComparison(bytes,face) {
  if(!parent) throw Error('Expected the Headset 29 source VRM');
  const old=readFileSync(parent);
  const hash=createHash('sha256').update(old).digest('hex');
  if(!['004759c3535e0c14b64c3591005e42992141c00b1f505811c46ed0a2b75b77f8',
       'ccb30690e7d71726239203151c552db403221d9fda46cde5eaab857b077b36be'].includes(hash))
    throw Error('Expected Headset 29');
  const size=old.readUInt32LE(12);
  const prior=JSON.parse(old.subarray(20,20+size).toString());
  const offset=bytes.readUInt32LE(12)+28;
  if(!bytes.subarray(offset,offset+old.length-size-28).equals(old.subarray(size+28)))
    throw Error('Tilt comparison requires the matching original buffer');
  const restored=structuredClone(face);
  const count=prior.accessors.length;
  if(restored.accessors.length!==count+4 || restored.bufferViews.length!==prior.bufferViews.length+4)
    throw Error('Expected two updated vertical morphs');
  restored.accessors.length=count;
  restored.bufferViews.length=prior.bufferViews.length;
  restored.buffers=prior.buffers;
  const skin=prior.meshes[0].primitives[0];
  for(const p of restored.meshes[0].primitives) {
    for(const [index,n] of [[74,count],[75,count+2]]) {
      if(p.targets[index].POSITION!==n || p.targets[index].NORMAL!==n+1)
        throw Error('Unexpected tilt streams');
      p.targets[index]=skin.targets[index];
    }
  }
  if(JSON.stringify(restored)!==JSON.stringify(prior)) throw Error('Unexpected edit outside view morphs');
  return [skin.attributes,...skin.targets].map(v=>[v.POSITION,v.NORMAL??null]);
}

if (['--motion','--outline','--sdf','--hair'].includes(baseline)) {
  const bytes=readFileSync(model);
  const face=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString());
  if(face.meshes[0].extras.targetNames.slice(76).join()!=='SignatureClosed,SmirkClosed,TalkWarmClosed')
    throw Error('Expected the Headset 23 portrait');
  const texture=face.materials[face.meshes[0].primitives[2].material].pbrMetallicRoughness.baseColorTexture.index;
  const resource=name=>readFileSync(local('../../engine-handoff/unity-runtime/Runtime/Resources/'+name),'utf8');
  if(hybrid && (!face.meshes[2].extras?.templeLocks || face.meshes[0].extras?.eyeScale?.ratio!==1.05))
    throw Error('Expected Headset 46C');
  const shader=resource('VertexMidface.cginc').replaceAll('float2','vec2').replaceAll('float3','vec3');
  html=readFileSync(local('motion.html'),'utf8')
    .replace('<!--clips-->',resource('HeadsetReactions.json'))
    .replace('</main>',`<script type="text/plain" id="midface" data-prior="${texture}">${shader}</script></main>`);
  if(baseline!=='--motion') {
    const tiltParent=tilt?tiltComparison(bytes,face):null;
    const sources=iris?['2aac3434dff259c1c25b4e43f328124e4918088b7eff883d251606d68b1c19e9',
                        '4aff09fe0737f7986f7137e0d246abfb748e035db4cc2bca3bdd7ee6acf9d31f']:
                       ['dbae4adc63ef214d2cbb997eeb15be8437d5c29accbd477bd9894fc2d990366a',
                        '5723d300b54f29d392a3c18af863cc3e36afc0e5d3c2f9282d7eb8eaeb0c5113'];
    const ponytail=deck?deckComparison(bytes,face,sources):null;
    if(!deck && !aperture && !gear && !linework && ((parent && mode!=='--hair' && !tilt) || (!tilt && !sources.includes(createHash('sha256').update(bytes).digest('hex')))))
      throw Error('Expected a matching Headset '+(iris?'30':'25e')+' VRM');
    const lib=resource('VertexFaceEdge.cginc').replace(/float([234])/g,'vec$1');
    const ref=JSON.parse(readFileSync(local('headset-reference-20c.json'),'utf8'));
    const lines=[['cheek','볼과 턱선',1.05,'#533239'],['chin','턱끝',.95,'#603b39'],
      ['bridge','코',0,'#985552'],['lip','입술',0,'#884445']];
    const controls=lines.map(([id,label,width,color])=>
      `<div><label>${label}<input type="range" id="${id}Width" min="0" max="3" step=".05" value="${width}"><output id="${id}Value"></output></label>
       <input type="color" aria-label="${label} 색상" id="${id}Color" value="${color}"></div>`).join('');
    html=html.replaceAll('표정 모션','얼굴 외곽선').replace('HEADSET　 /　24','HEADSET　 /　26')
      .replace('<button data-angle="16,4">',[10,12,14,-14,32,45].map(a=>`<button data-angle="${a},0">${a}°</button>`).join('')+
        `<button id="art" data-view='${JSON.stringify([ref.focus,ref.views.y16,ref.size])}'>원화 구도</button>$&`)
      .replace('</style>',`#lineControls{margin-top:14px}#lineControls div{display:flex;align-items:center;gap:3px}
        #lineControls input[type=range]{width:70px}#lineControls output{min-width:4ch}
        input[type=color]{width:32px;height:35px;border:none;background:none;cursor:pointer}
        canvas{height:clamp(300px,calc(100dvh - 365px),850px)}</style>`)
      .replace('<p>드래그로',`<fieldset id="lineControls"><select id="edge" aria-label="얼굴 외곽선">
        <option value="ink">26 · 경계선</option><option value="stock">25e · MToon</option>
        <option value="bare">얼굴 외곽선 끔</option></select>
        <label>턱 선압<input type="range" id="pressure" min="0" max="100" value="20"><output id="pressureValue"></output></label>
        ${controls}<button id="resetEdge">초기화</button></fieldset>
        <script type="text/plain" id="edgeShader">${lib}</script>
        <p>14°에서 볼 안쪽을 비교하세요. 코와 입술은 측면이나 입을 벌렸을 때 드러나는 경계만 조절합니다.</p><p>드래그로`);
    if(baseline==='--sdf' || baseline==='--hair') {
      const sdf=resource('VertexFaceSdf.cginc').replace(/float([234])/g,'vec$1').replaceAll('lerp(','mix(');
      html=html.replaceAll('얼굴 외곽선</','얼굴 음영</').replace('HEADSET　 /　26','HEADSET　 /　27')
        .replace('<label>조명<input type="range" min="-100" max="100" value="45" id="lamp"></label>','')
        .replace('<fieldset id="lineControls">',`<fieldset id="shadeControls">
          <label><input type="checkbox" checked id="sdf">27 · 얼굴 음영</label>
          <label>광원<input type="range" id="lamp" min="-180" max="180" value="24"><output id="degrees"></output></label>
          <button data-key="-78">왼쪽</button><button data-key="0">정면</button><button data-key="78">오른쪽</button><button data-key="140">역광</button>
          <label>강도<input type="range" id="strength" min="0" max="100" value="100"></label>
          <label>경계 흐림<input type="range" id="soft" min="5" max="80" value="21"></label>
          <button id="resetShade">음영 초기화</button></fieldset>
          <script type="text/plain" id="sdfShader">${sdf}</script>
          <fieldset id="lineControls">`)
        .replace('14°에서 볼 안쪽을 비교하세요.','얼굴 음영을 끄면 같은 조명의 26차와 비교할 수 있어요.')
        .replace('</style>',`#shadeControls{margin-top:12px}#shadeControls input[type=range]{width:86px}
          #degrees{min-width:5ch}canvas{height:clamp(300px,calc(100dvh - 425px),850px)}</style>`);
    }
    if(baseline==='--hair') {
      const hair=resource('VertexHeadsetHair.cginc').replace(/float([234])/g,'vec$1').replaceAll('lerp(','mix(');
      html=html.replace('얼굴 음영</title>','헤어 셰이더</title>').replace('얼굴 음영</h1>','헤어 셰이더</h1>')
        .replace('HEADSET　 /　27','HEADSET　 /　28')
        .replace('<fieldset id="shadeControls">',`<fieldset id="hairControls">
          <label><input type="checkbox" checked id="hair">28 · 헤어 셰이더</label>
          <label>적용량<input type="range" id="pigment" min="0" max="100" value="95"></label>
          <label>빛띠 폭<input type="range" id="band" min="10" max="105" value="49"><output id="bandValue"></output></label>
          <label>광택<input type="range" id="shine" min="0" max="100" value="94"></label>
          <button id="resetHair">헤어 초기화</button></fieldset>
          <script type="text/plain" id="hairShader">${hair}</script>
          <fieldset id="shadeControls">`)
        .replace('얼굴 음영을 끄면 같은 조명의 26차와 비교할 수 있어요.','헤어 셰이더를 끄면 같은 조명의 27차와 비교할 수 있어요.')
        .replace('<button id="art"', '<button data-angle="145,0">포니테일</button><button data-angle="180,0">후면</button><button id="artHair">원화 헤어</button><button id="art"')
        .replace('</style>',`#hairControls{margin-top:12px}#hairControls input{max-width:90px}
          #bandValue{min-width:7ch}#controls{gap:6px}#controls button{padding:7px 9px}
          #jawControls{margin-top:12px}#jawControls small{color:#b7b9c9}
          canvas{height:clamp(300px,calc(100dvh - 475px),850px)}</style>`);
      if(iris) {
        const slider=(id,title,min,max,value)=>`<label>${title}<input id="${id}" type="range" min="${min}" max="${max}" value="${value}"><output for="${id}"></output></label>`;
        html=html.replace('HEADSET　 /　28','HEADSET　 /　31')
          .replace('헤어 셰이더</title>','금빛 홍채</title>').replace('헤어 셰이더</h1>','금빛 홍채</h1>')
          .replace('<hr><fieldset id="controls"',`<fieldset id="irisControls">
            <label><input type="checkbox" id="iris" checked>31 · 금빛 홍채</label>
            ${slider('aimX','좌우 시선',-6,6,0)}${slider('aimY','상하 시선',-4,4,0)}${slider('blink','눈 감기',0,100,0)}
            <button id="eyes">눈 확대</button><button id="resetIris">눈 초기화</button>
            <div>${slider('ring','테두리',0,180,100)}${slider('amber','금빛',0,140,86)}
            ${slider('spark','반사광',0,100,95)}${slider('glide','반사광 이동',0,100,86)}</div>
            </fieldset><script type="text/plain" id="irisShader">${resource('VertexHeadsetIris.cginc')}</script>$&`)
          .replace('<button data-angle="86,0">','<button data-angle="0,23">위 23°</button><button data-angle="0,-30">아래 30°</button>$&')
          .replace('헤어 셰이더를 끄면 같은 조명의 27차와 비교할 수 있어요.',
            '금빛 홍채를 끄면 같은 시선과 조명에서 30차 눈동자를 볼 수 있어요.')
          .replace('</style>',`#irisControls{margin-top:12px}#irisControls label:first-child{color:#ffdb93}
            #irisControls input{max-width:96px}#irisControls output{min-width:4ch;text-align:right}
            #irisControls div{display:flex;flex-wrap:wrap;gap:8px;flex-basis:100%}</style>`);
        if(lids) {
          const shader=resource('VertexHeadsetLids.cginc').replace(/float([234])/g,'vec$1').replaceAll('lerp(','mix(');
          html=html.replace('HEADSET　 /　31','HEADSET　 /　32')
            .replace('<button data-angle="0,23">','<button data-angle="-32,0">사선 −32°</button>$&')
            .replace('금빛 홍채</title>','눈가 음영</title>').replace('금빛 홍채</h1>','눈가 음영</h1>')
            .replace('<fieldset id="irisControls">',`<fieldset id="lidControls">
              <label><input type="checkbox" id="lids" checked>32 · 눈가 음영</label>
              ${slider('cast','윗눈꺼풀 그림자',0,100,95)}${slider('tint','흰자 색감',0,100,95)}
              ${slider('lash','속눈썹',0,100,90)}${slider('fold','눈가 피부',0,100,95)}
              ${slider('tip','눈앞머리',0,100,90)}<button id="resetLids">눈가 초기화</button>
              </fieldset><script type="text/plain" id="lidShader">${shader}</script>$&`)
            .replace('금빛 홍채를 끄면 같은 시선과 조명에서 30차 눈동자를 볼 수 있어요.',
              '눈가 음영을 끄면 같은 시선과 조명에서 31차와 비교할 수 있어요.')
            .replace('</style>',`#lidControls{margin-top:12px}#lidControls label:first-child{color:#ffdb93}
              #lidControls input{max-width:80px}#lidControls output{min-width:4ch;text-align:right}</style>`);
          if(gear) {
            if(face.meshes[3]?.name!=='HeadsetWrench' || face.skins[3]?.joints[0]!==26 ||
               !face.materials[1].name.includes('_HeadsetGold39')) throw Error('Expected Headset 40');
            html=html.replace('HEADSET　 /　32','HEADSET　 /　40')
              .replace('눈가 음영</title>','정비 렌치</title>').replace('눈가 음영</h1>','정비 렌치</h1>')
              .replace('눈가 음영을 끄면 같은 시선과 조명에서 31차와 비교할 수 있어요.',
                '렌치를 끄면 39차 자세로 돌아갑니다. 조절 나사를 움직여 턱의 이동과 나사 회전을 확인하세요.')
              .replace('<div class="stage">',`<fieldset id="gearControls">
                <label><input id="wrench" type="checkbox" checked>40 · 렌치</label>
                <button data-gear="bust">상반신</button><button data-gear="hand">손 확대</button>
                <button data-gear="wheel">조절 나사</button><button data-gear="full">전신</button>
                ${[-90,-35,0,35,90,180].map(n=>`<button data-orbit="${n}">${n===0?'정면':n===180?'후면':n+'°'}</button>`).join('')}
                <label><input id="isolate" type="checkbox">렌치만</label>
                <label>조절 나사<input id="travel" type="range" min="0" max="7" step=".1" value="0"><output id="millimeters"></output></label>
                </fieldset><script id="gripPose" type="application/json">${resource('HeadsetGrip.json')}</script>$&`)
              .replace('</style>',`#gearControls{margin:12px 0}#gearControls label:first-child{color:#74dafa}
                #millimeters{min-width:62px}canvas{height:clamp(390px,63dvh,930px)}</style>`);
          }
          if(gear && face.materials[1].name.includes('_Axis40b')) {
            html=html.replace('HEADSET　 /　40','HEADSET　 /　40b')
              .replaceAll('정비 렌치<','시선 정렬<')
              .replace('<fieldset id="gearControls">',`$&
                <label><input id="axis" type="checkbox" checked>40b · 시선 정렬</label>
                <button data-gear="eyes">눈 비교</button>`)
              .replace('렌치를 끄면 39차 자세로 돌아갑니다. 조절 나사를 움직여 턱의 이동과 나사 회전을 확인하세요.',
                '시선 정렬을 끄면 같은 각도에서 40차 눈으로 돌아갑니다. 눈 비교를 누르면 정면으로 돌아옵니다.');
          }
          if(gear && face.meshes[2].extras?.innerLocks) {
            html=html.replace('HEADSET　 /　40b','HEADSET　 /　41')
              .replaceAll('시선 정렬<','헤드셋 옆머리<').replace('40b · 헤드셋 옆머리','40b · 시선 정렬')
              .replace('<fieldset id="gearControls">',`$&
                <label><input id="innerLocks" type="checkbox" checked>41 · 안쪽 머리층</label>
                <button data-gear="temple">헤드셋 확대</button>
                <button data-orbit="-125">뒤 사선 −125°</button>
                <button data-orbit="125">뒤 사선 125°</button>`)
              .replace('시선 정렬을 끄면 같은 각도에서 40차 눈으로 돌아갑니다. 눈 비교를 누르면 정면으로 돌아옵니다.',
                '안쪽 머리층을 끄면 같은 구도에서 40b와 비교할 수 있습니다. 헤드셋 확대 후 측면과 뒤 사선도 확인해 보세요.');
          }
          if(cinema) {
            if(!face.meshes[2].extras?.innerLocks) throw Error('Expected Headset 41');
            const core=resource('VertexCinema.cginc').replace(/float([234])/g,'vec$1').replaceAll('lerp(','mix(');
            const panel=readFileSync(local('cinema.html'),'utf8');
            const start=html.indexOf('<fieldset id="gearControls">');
            const end=html.indexOf('<div class="stage">',start);
            const gearPanel=html.slice(start,end);
            html=(html.slice(0,start)+panel+html.slice(end))
              .replace('HEADSET　 /　41','VERTEX　 /　42')
              .replaceAll('엔지니어　헤드셋 옆머리','엔지니어　시네마틱')
              .replace('<fieldset id="lidControls">','<details id="studioSettings"><summary>모델 · 조명 · 표정 세부 설정</summary>'+gearPanel+'$&')
              .replace('<details><summary>Open','</details>$&')
              .replace('</main>',`<script id="cinemaShader" type="text/plain">${core}</script>$&`);
            if(!html.includes('id="studioSettings"')) throw Error('Missing cinema settings');
            if(toon && !face.meshes[0].extras?.openingParent) throw Error('Expected Headset 44');
            if(face.meshes[0].extras?.openingParent) {
              html=html.replace('VERTEX　 /　42','VERTEX　 /　44')
                .replaceAll('엔지니어　시네마틱','엔지니어　홍채와 눈매')
                .replace('<button data-shot="hero">',`<label><input id="honey" type="checkbox" checked>홍채 명암</label>
                  <label><input id="open44" type="checkbox" checked>눈 세로 개방</label>
                  <button data-gear="eyes">눈 확대</button>$&`);
              if(toon) {
                const lib=resource('VertexToon.cginc').replaceAll('float3','vec3').replaceAll('lerp(','mix(');
                html=html.replace('VERTEX　 /　44','VERTEX　 /　45')
                  .replaceAll('엔지니어　홍채와 눈매','엔지니어　툰 셰이더')
                  .replace('<fieldset id="cinema">',`<fieldset id="toon45">
                    <label><input type="checkbox" id="apply45" checked>45 · 툰 셰이더</label>
                    ${slider('skin45','피부',0,100,78)}${slider('hair45','머리',0,100,82)}
                    ${slider('fabric45','의상',0,100,88)}${slider('soft45','경계 부드러움',40,200,100)}
                    <button id="restore45">초기화</button>
                    </fieldset><script type="text/plain" id="toonCode">${lib}</script>$&`)
                  .replace('</style>',`#toon45{display:flex;align-items:center;gap:8px 18px;flex-wrap:wrap;padding:9px 14px;background:#1b2835;border-radius:10px}
                    #toon45 label:first-child{color:#ffdda1}#toon45 label{display:flex;align-items:center;gap:6px}
                    #toon45 input{max-width:90px;accent-color:#7fdada}#toon45 output{min-width:4ch}
                    #canvas{height:clamp(340px,calc(100dvh - 330px),1020px)}</style>`);
                if(face.meshes[2].extras?.templeLocks) {
                  html=html.replace('VERTEX　 /　45','VERTEX　 /　46')
                    .replaceAll('엔지니어　툰 셰이더','엔지니어　옆머리')
                    .replace('<button data-gear="eyes">눈 확대</button>','')
                    .replace('<label><input type="checkbox" id="apply45"',`<label><input type="checkbox" id="templeLocks" checked>46 · 눈가 옆머리</label>
                      <button data-gear="eyes">정면 확대</button>
                      <button data-orbit="-25">−25°</button><button data-orbit="25">+25°</button>$&`);
                  const scale=face.meshes[0].extras.eyeScale;
                  if(scale) html=html.replace('VERTEX　 /　46',scale.ratio===1.05?'VERTEX　 /　46C':'VERTEX　 /　46B')
                    .replaceAll('엔지니어　옆머리','엔지니어　옆머리와 눈 크기')
                    .replace('<label><input id="open44" type="checkbox" checked>눈 세로 개방</label>','')
                    .replace('<label><input type="checkbox" id="templeLocks"',`<label><input type="checkbox" id="scale46" checked>눈 크기 ${Math.round(scale.ratio*100)}%</label>$&`);
                  if(hybrid) {
                    const shared=resource('VertexHybrid.cginc').replace(/float([234])/g,'vec$1')
                      .replaceAll('rsqrt','inversesqrt').replaceAll('lerp','mix').replaceAll('atan2','atan')
                      .replaceAll('ddx','dFdx').replaceAll('ddy','dFdy');
                    const maps=readFileSync(local('../../engine-handoff/unity-runtime/Runtime/Resources/VertexHybridMaps.bytes'),'base64');
                    const ears=!!face.meshes[2].extras.auricleParent;
                    html=html.replace('VERTEX　 /　46C',ears?'VERTEX　 /　48':'VERTEX　 /　47')
                      .replace(/<title>.*?<\/title>/,ears?'<title>엔지니어 48 · 귀와 옆머리</title>':'<title>엔지니어 47 · 재질과 반사광</title>')
                      .replaceAll('엔지니어　옆머리와 눈 크기',ears?'엔지니어　귀와 옆머리':'엔지니어　재질과 반사광')
                      .replace('<fieldset id="toon45">',()=>`
                        <script type="text/plain" id="surfaceData">${maps}</script>
                        <script type="text/plain" id="shader47">${shared}</script>
                        <script type="application/json" id="profiles47">${resource('VertexHybridProfiles.json')}</script>
                        <fieldset id="hybrid47">
                          <label><input type="checkbox" id="on47" checked>재질 반사</label>
                          ${ears?'<label><input type="checkbox" id="auricles" checked>48 · 귀와 옆머리</label>':''}
                          <button data-gear="earL">왼쪽 귀</button><button data-gear="earR">오른쪽 귀</button>
                          ${slider('key47','광원 방향',-120,120,30)}${slider('sky47','환경광',0,100,85)}
                          ${slider('detail47','표면 결',0,100,100)}
                          <button data-gear="wheel">금속 확대</button><button data-gear="hand">장갑</button>
                          <button id="reset47">초기화</button>
                          <div>${slider('mixSteel','금속',0,100,95)}${slider('mixPolymer','플라스틱',0,100,84)}
                          ${slider('mixRubber','고무',0,100,82)}${slider('mixLeather','가죽',0,100,85)}
                          ${slider('mixTwill','원단',0,100,84)}${slider('mixSilk','헤어',0,100,64)}</div>
                        </fieldset>
                        <details><summary>눈 · 옆머리 · 툰 셰이더</summary><fieldset id="toon45">`)
                      .replace('<fieldset id="cinema">','</details>$&')
                      .replace('</style>',`#hybrid47,#hybrid47 div,#hybrid47 label{display:flex;align-items:center;flex-wrap:wrap;gap:6px 16px}
                        #hybrid47{border:1px solid #405360;background:#1a2935;padding:12px 16px;border-radius:12px;margin-bottom:10px}
                        #hybrid47 div{width:100%;border-top:1px solid #344553;padding-top:9px}
                        #hybrid47 label{gap:5px;font-size:14px}#hybrid47>label:first-child{color:#ffda95}
                        #hybrid47 input{max-width:82px;accent-color:#7fdada}#hybrid47 output{min-width:4ch;color:#92dedd}
                        #canvas{height:clamp(340px,calc(100dvh - 356px),1020px)}</style>`);
                  }
                }
              }
            } else if(face.materials.some(m=>m.extras?.rubyParent)) {
              html=html.replace('VERTEX　 /　42','VERTEX　 /　43')
                .replaceAll('엔지니어　시네마틱','엔지니어　적갈색 아이라인')
                .replace('<button data-shot="hero">',`<label><input id="ruby" type="checkbox" checked>43 · 아이라인</label>
                  <button data-gear="eyes">눈 확대</button>$&`);
            }
          }
          if(linework) {
            const prior=atlasComparison(bytes,face);
            html=html.replace('HEADSET　 /　32','HEADSET　 /　36').replace('눈가 음영</title>','아이라인</title>')
              .replace('눈가 음영</h1>','아이라인</h1>')
              .replace('눈가 음영을 끄면 같은 시선과 조명에서 31차와 비교할 수 있어요.',
                '아이라인을 끄면 같은 시선과 조명에서 35차와 비교할 수 있어요.')
              .replace('<div class="stage">',`<fieldset>
                <label><input id="linework" type="checkbox" data-prior="${prior}" checked>36 · 아이라인</label>
                </fieldset>$&`);
          }
          if(aperture) {
            const prior=gold ? {irisIndex:atlasComparison(bytes,face,true)} : lashes ? lashComparison(bytes,face) : anchor ? anchorComparison(bytes,face) : apertureComparison(bytes,face);
            html=html.replace('HEADSET　 /　32','HEADSET　 /　35').replaceAll('엔지니어　눈가 음영','엔지니어　눈매')
              .replace('눈가 음영을 끄면 같은 시선과 조명에서 31차와 비교할 수 있어요.',
                '눈매 보정을 끄면 같은 표정과 시선에서 34차 눈매를 볼 수 있어요.')
              .replace('<div class="stage">',`<fieldset>
                <label><input id="aperture" type="checkbox" checked>35 · 눈매 보정</label>
                <script id="parent" type="application/json">${JSON.stringify(prior)}</script>
                </fieldset>$&`);
          }
          if(anchor) {
            html=html.replace('HEADSET　 /　35','HEADSET　 /　37')
              .replace('눈가 음영</title>','눈매 안정화</title>').replace('눈매</h1>','눈매 안정화</h1>')
              .replace('눈매 보정을 끄면 같은 표정과 시선에서 34차 눈매를 볼 수 있어요.',
                '사선에서 눈매 안정화를 끄면 36차와 비교할 수 있어요. 정면과 완전히 감은 눈은 같습니다.')
              .replace('id="aperture"', 'id="aperture" data-anchor="true"')
              .replace('35 · 눈매 보정</label>',`37 · 눈매 안정화</label>
                <button data-angle="-50,0">−50°</button><button data-angle="-32,0">−32°</button>
                <button data-angle="0,0">정면</button><button data-angle="32,0">+32°</button>
                <button data-angle="50,0">+50°</button>`);
          }
          if(gold) {
            html=html.replace('HEADSET　 /　37','HEADSET　 /　39')
              .replace('사선에서 눈매 안정화를 끄면 36차와 비교할 수 있어요. 정면과 완전히 감은 눈은 같습니다.',
                '홍채와 동공을 끄면 38차와 비교할 수 있어요. 실시간 조명을 끄면 VRM에 담긴 기본 색이 보입니다.')
              .replaceAll('눈매 안정화','홍채와 동공').replace('37 · 홍채와 동공','39 · 홍채와 동공')
              .replace('31 · 금빛 홍채','홍채 실시간 조명')
              .replace('data-anchor="true"', 'data-anchor="true" data-gold="true"');
          }
          if(lashes) {
            html=html.replace('HEADSET　 /　37','HEADSET　 /　38')
              .replace('사선에서 눈매 안정화를 끄면 36차와 비교할 수 있어요. 정면과 완전히 감은 눈은 같습니다.',
                '윗눈꺼풀과 속눈썹을 끄면 같은 각도에서 37차와 비교할 수 있어요.')
              .replace('37 · 눈매 안정화','38 · 윗눈꺼풀과 속눈썹')
              .replaceAll('눈매 안정화','윗눈꺼풀과 속눈썹')
              .replace('data-anchor="true"', 'data-anchor="true" data-lashes="true"');
          }
          if(deck) {
            html=html.replace('HEADSET　 /　32','HEADSET　 /　33').replaceAll('엔지니어　눈가 음영','엔지니어　포니테일')
              .replace('눈가 음영</title>','포니테일</title>').replace('눈가 음영</h1>','포니테일</h1>')
              .replace('<div class="stage">',`<fieldset id="deckControls">
                <label><input id="deck" type="checkbox" checked>33 · HairDeck</label>
                <button id="sway" aria-pressed="false">고개 흔들기</button>
                ${[0,45,90,135,180,-135,-90,-45].map(n=>`<button data-tail="${n}">${n===0?'정면':n===180?'후면':n+'°'}</button>`).join('')}
                <script id="deckData" type="application/json">${JSON.stringify(ponytail)}</script>
                </fieldset>$&`)
              .replace('</style>',`#deckControls{margin:10px 0}#deckControls label{color:#ffdb93}
                canvas{height:clamp(390px,62dvh,890px)}</style>`)
              .replace('눈가 음영을 끄면 같은 시선과 조명에서 31차와 비교할 수 있어요.',
                'HairDeck을 끄면 32차 포니테일과 비교할 수 있어요. 고개 흔들기를 끄면 정지 자세로 돌아와요.');
            if(flow) {
              html=html.replace('HEADSET　 /　33','HEADSET　 /　34')
                .replace('33 · HairDeck</label>',`34 · 포니테일</label>
                  <label><input type="checkbox" id="flowLight" checked>빛띠와 음영</label>
                  <label>겹침 그림자<input type="range" id="flowShadow" min="0" max="100" value="88"></label>`)
                .replace('HairDeck을 끄면 32차 포니테일과 비교할 수 있어요.',
                  '34 · 포니테일을 끄면 33차의 형태와 물리 설정으로 돌아가요. 빛띠와 음영만 따로 끌 수도 있어요.');
            }
          }
        }
      } else if(tilt) {
        html=html.replace('HEADSET　 /　28','HEADSET　 /　30')
          .replace('헤어 셰이더</title>','위아래 턱선</title>').replace('헤어 셰이더</h1>','위아래 턱선</h1>')
          .replace('id="midface"','id="midface" data-geometry="true"')
          .replace('<hr><fieldset id="controls"',`<script type="application/json" id="parent">${JSON.stringify(tiltParent)}</script>
            <fieldset id="tiltControls">
            <label><input id="sculpt" type="checkbox" checked>30 · 턱선 보정</label>
            <button data-angle="0,23">위 23°</button><button data-angle="32,23">위 사선</button>
            <button data-angle="0,-15">아래 15°</button><button data-angle="0,-25">아래 25°</button>
            <button data-angle="0,-30">아래 30°</button><button data-angle="32,-25">아래 사선</button>
            <button data-angle="0,-35">아래 35°</button></fieldset>$&`)
          .replace('헤어 셰이더를 끄면 같은 조명의 27차와 비교할 수 있어요.',
            '시점 보정을 켜고 턱선 보정을 끄면 29차와 비교할 수 있어요. 정면에서는 두 버전이 같습니다.')
          .replace('</style>',`#tiltControls{margin-top:12px}#tiltControls label{color:#ffda99}</style>`);
      } else if(parent) {
        const jaw=JSON.parse(readFileSync(parent,'utf8'));
        const count=face.accessors[face.meshes[0].primitives[2].attributes.POSITION].count;
        const valid=rows=>Array.isArray(rows) && rows.length>0 && rows.length<=count &&
          rows.every(v=>Array.isArray(v) && v.length===4 && v.every(Number.isFinite) &&
            Number.isInteger(v[0]) && v[0]>=0 && v[0]<count) &&
          new Set(rows.map(v=>v[0])).size===rows.length;
        const fit=jaw.stage===29;
        if(jaw.sha256!==createHash('sha256').update(bytes).digest('hex') || !valid(jaw.positions) ||
           (jaw.stage!==undefined && !fit) ||
           (fit && (!valid(jaw.previous) || !valid(jaw.normals) || jaw.normals.length!==jaw.positions.length ||
             jaw.normals.some(([id,x,y,z],i)=>id!==jaw.positions[i][0] || Math.abs(Math.hypot(x,y,z)-1)>.00001))))
          throw Error('Invalid jaw comparison or mismatched VRM');
        if(fit) {
          html=html.replace('HEADSET　 /　28','HEADSET　 /　29')
            .replace('헤어 셰이더</title>','볼과 턱선</title>').replace('헤어 셰이더</h1>','볼과 턱선</h1>')
            .replace('<button id="artHair">',`<button data-angle="-32,0">−32°</button>
              <button data-angle="80,0">80°</button><button data-angle="0,23">위 23°</button>
              <button data-angle="0,-15">아래 15°</button><button data-angle="0,-30">아래 30°</button>
              <button data-angle="32,-25">아래 사선</button>$&`)
            .replace('<hr><fieldset id="controls"',`<fieldset id="jawControls" aria-label="얼굴선 버전">
              <label><input type="radio" name="fit" value="25e">25e 원본</label>
              <label><input type="radio" name="fit" value="28">28 곡면 정리</label>
              <label><input type="radio" name="fit" value="29" checked>29 원화 맞춤</label>
              <label>보정량<input id="jawAmount" type="range" min="0" max="100" value="100"><output id="jawValue"></output></label>
              </fieldset>
              <script type="application/json" id="jawData">${JSON.stringify({positions:jaw.positions,previous:jaw.previous,normals:jaw.normals})}</script>
              $&`)
            .replace('</style>',`#jawControls{justify-content:center}#jawControls label:has(:checked){color:#ffda99}
              #jawControls input{accent-color:#ffcf83}#jawValue{min-width:5ch}</style>`);
        } else {
          html=html.replace('<fieldset id="shadeControls">',`<fieldset id="jawControls">
            <label><input id="jaw" type="checkbox">볼·턱선 보정 시안</label>
            <label>보정량<input id="jawAmount" type="range" min="0" max="100" value="100"><output id="jawValue"></output></label>
            <small>기본은 25e 원본입니다. 45°에서 턱끝 양쪽을 비교해 보세요.</small></fieldset>
            <script type="application/json" id="jawData">${JSON.stringify(jaw.positions)}</script>
            <fieldset id="shadeControls">`);
        }
      }
    }
  } else if(parent) {
    const old=readFileSync(parent);
    const len=old.readUInt32LE(12);
    const previous=JSON.parse(old.subarray(20,20+len).toString());
    const source=old.subarray(28+len);
    const prior=previous.meshes[0].primitives[0];
    const current=face.meshes[0].primitives[0];
    const low=previous.meshes[0].extras.targetNames.indexOf('VertexViewLow');
    const start=28+bytes.readUInt32LE(12);
    const hash=createHash('sha256').update(old).digest('hex');
    const upper=['dbae4adc63ef214d2cbb997eeb15be8437d5c29accbd477bd9894fc2d990366a',
                 '5723d300b54f29d392a3c18af863cc3e36afc0e5d3c2f9282d7eb8eaeb0c5113'].includes(hash);
    const neon=['e4b438bb41394496a7653293e2fb758e82ada81865b055604111abb5a38dcc12',
                'caa0e580e42fe5eb5344a1c7e015dfacfdc5a489ceb36cffb4249cc5f49b9517'].includes(hash);
    const edge=['7d313837ce55a4e1719776d7c3e88ca0429127fe529b60bbfb1e52801d8f028e',
                'e670e3e3fdc3444a941fc55a480b852224739dfc50e37b84a2ad2b0fd0b816d6'].includes(hash);
    const curve=['fb86b590b25e0cb1957fc5adc8feec6a3a6415b9c74a71571194dd19fcbe6285',
                 'f302601a0cbe3db33afd86f099e80f762d23627eae14360af7408a1a73a40891'].includes(hash);
    const cheek=upper || neon || edge || curve || ['69c0318a0809231fa651eb2616f8542167c2f402b07ae9628c7b7ec44d976771',
                 '5d6a66169e2263bb3294f52a9340e9a04d24714f62ce9c98555d030f9c8db972'].includes(hash);
    const jaw=['1246f156f177ace0b6f6a05b48fc93b602e99071955a9d99346465c1ec1b5fc5',
               'a00fa2f36badf665280bb9b884242d2561630872a6217aad5d68536a328b8a26'].includes(hash);
    if(!(cheek || jaw)
       || !bytes.subarray(start,start+source.length).equals(source)
       || JSON.stringify(previous.meshes[0].extras)!==JSON.stringify(face.meshes[0].extras)
       || current.targets.length!==prior.targets.length || low<0
       || current.attributes.POSITION===prior.attributes.POSITION
       || (jaw && current.targets[low].POSITION===prior.targets[low].POSITION)
       || prior.targets.some((t,i)=>t.NORMAL!==current.targets[i].NORMAL ||
          ((cheek || i!==low) && t.POSITION!==current.targets[i].POSITION)))
      throw Error('Expected matching Headset parent and expressions');
    const indices=[prior.attributes,...prior.targets].map(v=>[v.POSITION,v.NORMAL??null]);
    html=html.replace('HEADSET　 /　24','HEADSET　 /　25')
      .replaceAll('표정 모션','턱선 비교')
      .replace('id="midface"','id="midface" data-geometry="true"')
      .replace('</main>',`<script type="application/json" id="parent">${JSON.stringify(indices)}</script></main>`)
      .replace('<button data-angle="0,0">','<label><input type="checkbox" id="sculpt" checked>25차 턱선</label>$&')
      .replace('<label><input type="checkbox" id="active"',
        '<button data-angle="0,-15">아래 15°</button><button data-angle="0,-30">아래 30°</button><button data-angle="32,-25">아래 사선</button>$&')
      .replace('드래그로','25차 턱선을 끄면 같은 각도에서 24차로 돌아갑니다. 드래그로');
    if(cheek) {
      const [before,after]=[previous,face].map(doc=>doc.meshes[1].primitives[0].attributes.POSITION);
      if(before===after) throw Error('Missing cheek seam update');
      if(upper || neon) html=html.replace('<button data-angle="0,0">',
        '<label>네온 강도<input id="blend" type="range" min="0" max="100" value="100"><output id="mix">100%</output></label>$&');
      if(upper) html=html.replace('네온 강도','윗볼 강도')
        .replace('<button data-angle="86,0">','<button data-angle="32,0">32°</button><button data-angle="45,0">45°</button>$&');
      const [stage,label,base]=upper?['25f','25f 윗볼','25e']:
        neon?['25e','25e 네온 턱선','25d']:
        edge?['25d','25d 턱선','25c']:
        curve?['25c','25c 둥근 턱선','25b']:['25b','25b 볼 윤곽','25차'];
      html=html.replace('id="parent"',`id="parent" data-body="${before},${after}"`)
        .replace('HEADSET　 /　25','HEADSET　 /　'+stage)
        .replaceAll('25차 턱선',label)
        .replace('24차로 돌아갑니다',base+'로 돌아갑니다')
        .replace('<button data-angle="16,4">','<button data-angle="10,0">10°</button><button data-angle="-10,0">−10°</button>$&');
    }
  }
} else if (baseline) {
  const parts=path=>{
    const bytes=readFileSync(path), end=20+bytes.readUInt32LE(12);
    return [JSON.parse(bytes.subarray(20,end).toString()), bytes.subarray(end+8)];
  };
  const [previous,src]=parts(baseline), [next,dst]=parts(model);
  const hash=createHash('sha256').update(readFileSync(baseline)).digest('hex');
  const lift=['9ab2086872bcf2678c04ef5e6fb6ca2261a4da75d13092e411446e142386333c',
    '40a26960122c8b8737e3cea8f2018d7f67b9355bb77b6614b28041d090adc736'].includes(hash);
  const extra=structuredClone(next.meshes[0].extras);
  if(lift && extra.targetNames.splice(76).join()!=='SignatureClosed,SmirkClosed,TalkWarmClosed')
    throw Error('Expected paired expressions');
  if(!src.equals(dst.subarray(0,src.length)) ||
     JSON.stringify(previous.meshes[0].extras)!==JSON.stringify(extra))
    throw Error('Expected the parent of this portrait');
  const {attributes,targets}=previous.meshes[0].primitives[0];
  const indices=[attributes,...targets].map(v=>[v.POSITION,v.NORMAL??null]);
  if(indices.length!==77 || !indices.flat().every(i=>i===null||Number.isInteger(i)))
    throw Error('Invalid face layout');
  const jaw=targets.every(t=>t.NORMAL!==undefined);
  const smile=['97284e8fec13a26dc0f0afdf35c68dee1bff9b14245164c8f23336b539832ea3',
    '585131c12cfd87fc1367649fe96b2dc456fd89ded095b3077b266624c5f90087'].includes(hash);
  const midface=['fabdaa0d8a19f429511b2d2331f08f5af0ea79d4debcc46f3e73c19925a718f3',
    '75a858a16a36c7e62651d89d46ce607db17f9e883af6f728885adaf5ff437557'].includes(hash);
  const contour=['4170c38d4727c3225f022eaa7b21dcbfcddf259d4283636a2e300322747abf95',
    'c649e945eb91b18a7ad714e07494eeb3ec9cbda978c4863776dd5c7586c49b34']
    .includes(hash);
  const label=lift?'23차 눈과 볼':smile?'22차 입매':midface?'21차 코와 볼':contour?'볼과 턱끝 수정':jaw?'턱선 수정':'20차 얼굴';
  const parent=lift?'22차':smile?'21차':midface?'20c':contour?'20b':jaw?'20차':'19차';
  if(smile || lift) {
    html=html.replace('</select>','<option value="Smirk">한쪽 웃음</option><option value="ih">이 발음</option><option value="ou">우 발음</option><option value="ee">에 발음</option><option value="oh">오 발음</option></select><label>표정 강도<input type="range" min="0" max="100" value="100" id="intensity"></label>')
      .replace('사선에서 시점 보정을 켜고 끄면 먼 쪽 눈과 턱선의 차이를 볼 수 있습니다.', '대표 표정이나 한쪽 웃음을 고르고 표정 강도를 조절해 보세요.');
  }
  if(lift) {
    html=html.replace('</select>','<option value="relaxed">은은한 웃음</option></select><label>눈 감기<input type="range" min="0" max="100" value="0" id="closure"></label>')
      .replace('대표 표정이나 한쪽 웃음을 고르고 표정 강도를 조절해 보세요.', '23차에서 대표 표정, 한쪽 웃음, 대화의 눈 감기를 조절할 수 있습니다.');
  }
  if(midface || smile || lift) {
    const material=previous.meshes[0].primitives[2].material;
    const texture=doc=>doc.materials[material].pbrMetallicRoughness.baseColorTexture.index;
    if(!lift && texture(previous)===texture(next)) throw Error('Expected a new face texture');
    const lib=readFileSync(local('../../engine-handoff/unity-runtime/Runtime/Resources/VertexMidface.cginc'),'utf8')
      .replaceAll('float2','vec2').replaceAll('float3','vec3');
    html=html.replace('</fieldset>','<label><input id="nose" type="checkbox" checked>코 그림자 반응</label><label>조명<input type="range" min="-100" max="100" value="45" id="lamp"></label></fieldset>')
      .replace('</main>',`<script type="text/plain" id="midface" data-geometry="${smile || lift}" data-prior="${texture(previous)}">${lib}</script></main>`);
  }
  if(contour || midface || smile || lift) html=html.replace('<button data-angle="34,0">',
    '<button data-angle="16,4">사선 16°</button><button data-angle="-16,4">반대쪽</button>$&');
  html=html.replaceAll('19　시점별 얼굴',lift?'23　눈과 볼의 움직임':smile?'22　입매와 미소':midface?'21　코와 볼 음영':contour?'20c　볼과 턱끝':jaw?'20b　턱선 비교':'20　얼굴 조형')
    .replace('<fieldset id="controls" disabled>', `$&<label><input id="sculpt" type="checkbox" checked>${label}</label>`)
    .replace('<!--parent-->',JSON.stringify(indices))
    .replace('드래그로',`${label}${smile?'를':'을'} 끄면 같은 각도에서 ${parent}로 돌아갑니다. 드래그로`);
}
writeFileSync(destination,html.replace('<!--notices-->',()=>notices.replaceAll('&','&amp;').replaceAll('<','&lt;'))
  .replace('<!--script-->',()=>code.replace(/<\/script/gi,'<\\/script'))
  .replace('<!--model-->',()=>readFileSync(model).toString('base64')),{flag:'wx'});
