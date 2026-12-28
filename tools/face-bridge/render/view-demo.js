import { bindCinema } from './headset-cinema.js';
import { bindToon } from './headset-toon.js';
import { bindHybrid } from './headset-hybrid.js';
import { bindGear } from './headset-gear.js';
import { pose, paired } from './lift-pose.mjs';
import { reactionPlayer } from './reaction-player.js';
import * as T from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';
import { bindViewFit } from './view-fit.mjs';
import { bindEdge } from './face-edge.js';
import { bindHeadsetHair } from './headset-hair.js';
import { bindAxis, bindHeadsetIris } from './headset-iris.js';
import { bindHeadsetDeck } from './headset-deck.js';
import { bindHeadsetLids } from './headset-lids.js';

const el=id=>document.getElementById(id);
function bindJawPreview(vrm,redraw) {
  const data=JSON.parse(el('jawData').textContent);
  const fit=!Array.isArray(data);
  const streams=new Map();
  function register(attr,current,previous,normal=false) {
    if(streams.has(attr)) return;
    if(attr.isInterleavedBufferAttribute || attr.itemSize!==3) throw Error('Unexpected face stream');
    const original=attr.array.slice();
    function patch(rows,limit) {
      if(!rows) return original;
      const target=original.slice();
      for(const [i,x,y,z] of rows) {
        if(i>=attr.count || Math.hypot(x-attr.getX(i),y-attr.getY(i),z-attr.getZ(i))>limit)
          throw Error('Jaw preview exceeds displacement limit');
        target.set([x,y,z],3*i);
      }
      return target;
    }
    streams.set(attr,{original,28:patch(previous,.001201),29:patch(current,normal?2:.0026)});
  }
  vrm.scene.traverse(obj=>{
    if(obj.morphTargetDictionary?.VertexViewOrbitPlus===undefined) return;
    const {position,normal}=obj.geometry.attributes;
    register(position,data.positions,fit?data.previous:data);
    if(fit) register(normal,data.normals,undefined,true);
  });
  if(!streams.size) throw Error('Missing jaw preview streams');
  let last;
  el('jawControls').oninput=redraw;
  return ()=>{
    const amount=el('jawAmount');
    const version=fit?el('jawControls').querySelector('input:checked').value:el('jaw').checked?'28':'25e';
    amount.disabled=version==='25e';
    const weight=amount.disabled?0:amount.valueAsNumber/100;
    el('jawValue').textContent=amount.disabled?'25e':amount.value+'%';
    const key=version+'/'+weight;
    if(last===key) return;
    for(const [attr,variants] of streams) {
      const {original}=variants,target=variants[version];
      if(!weight || target===original) attr.array.set(original);
      else if(weight===1) attr.array.set(target);
      else for(let i=0;i<original.length;i++) attr.array[i]=original[i]+weight*(target[i]-original[i]);
      attr.needsUpdate=true;
    }
    last=key;
  };
}

async function midface(vrm,parser,geometry) {
  const source=el('midface');
  const previous=await parser.getDependency('texture',Number(source.dataset.prior));
  const materials=vrm.materials.filter(m=>m.name.includes('_Face_00_SKIN') && m.map);
  if(!materials.length) throw Error('Missing face material');
  previous.colorSpace=materials[0].map.colorSpace;
  previous.needsUpdate=true;
  const control={value:new T.Vector4()};
  const sdf=el('sdfShader');
  const key={value:new T.Vector4()},strength={value:0};
  const inject=`
    uniform vec4 noseControl;
    ${source.textContent}
    vec3 midfaceColor(sampler2D skinMap, vec2 coord, vec3 original) {
      vec2 p=coord*1024.-vec2(512.,680.);
      float blend=noseControl.w*(1.-smoothstep(.76,1.,length(p/vec2(35.,33.))));
      if(blend<=0.) return original;
      vec3 a=texture2DLodEXT(skinMap,vec2(478./1024.,coord.y),0.).rgb;
      vec3 b=texture2DLodEXT(skinMap,vec2(546./1024.,coord.y),0.).rgb;
      vec3 base=mix(a,b,clamp(.5+p.x/68.,0.,1.));
      return mix(original,clamp(base+1.73*nosePigment(p,noseControl.xyz),0.,1.),blend);
    }`;
  const switches=materials.map(m=>{
    const map=m.map,shade=m.shadeMultiplyTexture;
    const compile=m.onBeforeCompile.bind(m);
    m.onBeforeCompile=(program,renderer)=>{
      compile(program,renderer);
      const lit='diffuseColor *= sampledDiffuseColor;';
      const dark='texture2D( shadeMultiplyTexture, shadeMultiplyTextureUv ).rgb';
      if(!program.fragmentShader.includes(lit) || !program.fragmentShader.includes(dark))
        throw Error('Unexpected MToon shader');
      program.uniforms.noseControl=control;
      program.fragmentShader=inject+'\n'+program.fragmentShader
        .replace(lit,'sampledDiffuseColor.rgb=midfaceColor(map,mapUv,sampledDiffuseColor.rgb); '+lit)
        .replace(dark,'midfaceColor(shadeMultiplyTexture,shadeMultiplyTextureUv,'+dark+')');
      if(sdf && !m.isOutline) {
        const hook='gl_FragColor = vec4( col, diffuseColor.a );';
        const i=program.fragmentShader.lastIndexOf(hook);
        if(i<0) throw Error('Unexpected MToon face output');
        program.uniforms.sdfKey=key;
        program.uniforms.sdfStrength=strength;
        program.fragmentShader=`
          uniform vec4 sdfKey;
          uniform float sdfStrength;
          ${sdf.textContent}
        `+program.fragmentShader.slice(0,i)+`
          if(sdfStrength>0.) {
            vec3 basePigment=sRGBTransferOETF(sampledDiffuseColor).rgb;
            vec3 tone=portraitSdf(mapUv,basePigment,sdfKey);
            col=mix(col,sRGBTransferEOTF(vec4(tone,1.)).rgb,sdfStrength);
          }
        `+program.fragmentShader.slice(i);
      }
    };
    m.customProgramCacheKey=()=>'headset21-'+m.uuid;
    return enabled=>{
      m.map=enabled?map:previous;
      m.shadeMultiplyTexture=enabled?shade:previous;
    };
  });
  const head=vrm.humanoid.getRawBoneNode('head');
  return (camera,sun)=>{
    const active=el('sculpt')?.checked??true;
    el('nose').disabled=!active && !geometry;
    for(const toggle of switches) toggle(active);
    const inverse=head.getWorldQuaternion(new T.Quaternion()).invert();
    const view=camera.getWorldDirection(new T.Vector3()).negate().applyQuaternion(inverse);
    const light=sun.position.clone().normalize().applyQuaternion(inverse);
    if(sdf) {
      key.value.set(light.x,light.y,light.z,el('soft').valueAsNumber/1000);
      strength.value=el('sdf').checked?el('strength').valueAsNumber/100:0;
    }
    const amount=!el('nose').disabled && el('nose').checked?T.MathUtils.smoothstep(view.z,.16,.60):0;
    control.value.set(-view.x,-light.x,light.y,amount);
  };
}
async function comparison(vrm,parser) {
  const ink=el('linework');
  if(ink) {
    const skin=await midface(vrm,parser,false);
    const old=await parser.getDependency('texture',Number(ink.dataset.prior));
    const mats=vrm.materials.filter(m=>!m.isOutline && m.name.includes('_FaceEyeline_'));
    if(mats.length!==1) throw Error('Missing Headset lashes');
    const [m]=mats,map=m.map,shade=m.shadeMultiplyTexture;
    old.colorSpace=map.colorSpace;
    old.needsUpdate=true;
    return (camera,sun)=>{
      skin(camera,sun);
      m.map=ink.checked?map:old;
      m.shadeMultiplyTexture=ink.checked?shade:old;
    };
  }
  const control=el('aperture')??el('sculpt');
  if (el('motionData') && !control) return midface(vrm,parser,false);
  if (!control) return ()=>{};
  const geometry=el('midface')?.dataset.geometry==='true';
  const skin=el('midface')?await midface(vrm,parser,geometry):null;
  if (skin && !geometry && !el('aperture')) return skin;
  const indices=JSON.parse(el('parent').textContent);
  if(indices.irisIndex!==undefined) {
    const prior=await parser.getDependency('texture',indices.irisIndex);
    const m=vrm.materials.find(m=>!m.isOutline && m.name.includes('_HeadsetGold39'));
    if(!m) throw Error('Missing gold iris material');
    const {map,shadeMultiplyTexture}=m;
    prior.colorSpace=map.colorSpace;
    prior.needsUpdate=true;
    return (camera,sun)=>{
      skin(camera,sun);
      m.map=control.checked?map:prior;
      m.shadeMultiplyTexture=control.checked?shadeMultiplyTexture:prior;
    };
  }
  if(indices.lashIndices!==undefined) {
    const old=await parser.getDependency('accessor',indices.lashIndices);
    const eyes=[];
    vrm.scene.traverse(obj=>{
      if(obj.isMesh && obj.material.name?.includes('_FaceEyeline_')) eyes.push(obj.geometry);
    });
    if(eyes.length!==1) throw Error('Expected one skinned lash surface');
    const [eye]=eyes,current=eye.index;
    return (camera,sun)=>{
      skin(camera,sun);
      const target=control.checked?current:old;
      if(eye.index!==target) eye.setIndex(target);
    };
  }
  const attributes=await Promise.all(indices.map(pair=>Promise.all(pair.map(i=>
    i===null?null:parser.getDependency('accessor',i)))));
  const body=el('parent').dataset.body;
  const [oldBody,newBody]=body?await Promise.all(body.split(',').map(i=>
    parser.getDependency('accessor',Number(i)))):[];
  let foundBody=false;
  const pairs=[];
  vrm.scene.traverse(obj=>{
    if (!obj.isMesh) return;
    const current=obj.geometry;
    if(newBody && current.attributes.position===newBody) {
      const prior=current.clone();
      prior.setAttribute('position',oldBody);
      prior.computeBoundingSphere();
      pairs.push({obj,current,prior});
      foundBody=true;
      return;
    }
    if (obj.morphTargetDictionary?.VertexViewOrbitPlus===undefined) return;
    const prior=current.clone();
    for (const [i,key] of ['position','normal'].entries()) {
      if (current.attributes[key].count!==attributes[0][i].count) throw Error('Face layout mismatch');
      prior.setAttribute(key,attributes[0][i]);
      // Match GLTFLoader's fallback for missing target streams in the parent.
      prior.morphAttributes[key]=attributes.slice(1).map(pair=>pair[i]??attributes[0][i]);
    }
    for(const key of ['position','normal']) {
      const n=prior.morphAttributes[key].length;
      prior.morphAttributes[key].push(...current.morphAttributes[key].slice(n));
    }
    prior.computeBoundingSphere();
    pairs.push({obj,current,prior});
  });
  if (!pairs.length || (body && !foundBody)) throw Error('Missing comparison geometry');
  const blend=el('blend');
  const streams=new Map();
  if(blend) for(const {current,prior} of pairs) {
    const attr=current.attributes.position;
    if(streams.has(attr)) continue;
    const old=prior.attributes.position;
    if(attr.isInterleavedBufferAttribute || old.isInterleavedBufferAttribute || attr.count!==old.count)
      throw Error('Unsupported blend layout');
    streams.set(attr,{a:old.array,b:attr.array.slice()});
  }
  let last=1;
  return (camera,sun)=>{
    skin?.(camera,sun);
    const on=control.checked;
    if(blend) {
      blend.disabled=!on;
      const t=blend.valueAsNumber/100;
      el('mix').value=on?blend.value+'%':'0%';
      if(on && t!==last) {
        for(const [attr,{a,b}] of streams) {
          if(t===0 || t===1) attr.array.set(t===0?a:b);
          else for(let i=0;i<b.length;i++) attr.array[i]=a[i]+(b[i]-a[i])*t;
          attr.needsUpdate=true;
        }
        last=t;
      }
    }
    for (const {obj,current,prior} of pairs) obj.geometry=on?current:prior;
  };
}
async function bindOpening(vrm,parser) {
  const scale=el('scale46');
  const toggle=scale||el('open44');
  if(!toggle) return ()=>{};
  const extras=parser.json.meshes[0].extras;
  const parent=scale?extras.eyeScale.parent:extras.openingParent;
  const streams=await Promise.all(parent.map(s=>Promise.all(
    [s.POSITION,s.NORMAL].map(i=>parser.getDependency('accessor',i)))));
  const pairs=[];
  vrm.scene.traverse(obj=>{
    if(!obj.isMesh || ![obj.material].flat().some(m=>/(_Face_00_SKIN|_EyeWhite_|_FaceEyeline_)/.test(m.name)
        || (scale && m.name.includes('_EyeIris_')))) return;
    const current=obj.geometry,old=current.clone();
    for(const [i,k] of ['position','normal'].entries()) {
      if(old.attributes[k].count!==streams[0][i].count || old.morphAttributes[k].length!==streams.length-1)
        throw Error('Unexpected Headset opening streams');
      old.setAttribute(k,streams[0][i]);
      old.morphAttributes[k]=streams.slice(1).map(pair=>pair[i]);
    }
    old.computeBoundingSphere();
    pairs.push({obj,current,old});
  });
  if(pairs.length!==(scale?4:3)) throw Error('Unexpected Headset opening surfaces');
  return ()=>{
    for(const {obj,current,old} of pairs) obj.geometry=toggle.checked?current:old;
  };
}
async function bindRuby(vrm,parser) {
  const toggle=el('ruby');
  if(!toggle) return ()=>{};
  const parent=parser.json.materials.find(m=>m.extras?.rubyParent).extras.rubyParent;
  const meshes=[];
  vrm.scene.traverse(o=>{
    if(o.isMesh && o.material.name?.includes('_Ruby43')) meshes.push(o);
  });
  if(meshes.length!==1) throw Error('Expected one Ruby lash surface');
  const [eye]=meshes,{geometry,material}=eye;
  const {map,shadeMultiplyTexture}=material;
  const old=await parser.getDependency('texture',parent.texture);
  old.colorSpace=map.colorSpace;
  old.needsUpdate=true;
  const prior=geometry.clone();
  const [position,uv,...targets]=await Promise.all([parent.position,parent.uv,...parent.targets]
    .map(i=>parser.getDependency('accessor',i)));
  if(position.count!==geometry.attributes.position.count || targets.length!==geometry.morphAttributes.position.length)
    throw Error('Invalid prior lash geometry');
  prior.setAttribute('position',position);
  prior.setAttribute('uv',uv);
  prior.morphAttributes.position=targets;
  return ()=>{
    eye.geometry=toggle.checked?geometry:prior;
    material.map=toggle.checked?map:old;
    material.shadeMultiplyTexture=toggle.checked?shadeMultiplyTexture:old;
  };
}
async function bindAuricles(vrm,parser) {
  const toggle=el('auricles');
  if(!toggle) return ()=>{};
  const pairs=[];
  for(const part of parser.json.meshes[2].extras.auricleParent) {
    const name=parser.json.materials[part.material].name;
    const before=new T.BufferGeometry();
    const attrs={position:'POSITION',normal:'NORMAL',uv:'TEXCOORD_0',skinIndex:'JOINTS_0',skinWeight:'WEIGHTS_0'};
    for(const [key,source] of Object.entries(attrs))
      before.setAttribute(key,await parser.getDependency('accessor',part.attributes[source]));
    before.setIndex(await parser.getDependency('accessor',part.indices));
    before.computeBoundingSphere();
    const n=pairs.length;
    vrm.scene.traverse(o=>{
      if(o.isMesh && [o.material].flat().some(m=>m.name===name)) {
        before.groups=o.geometry.groups.map(g=>({...g,count:before.index.count}));
        pairs.push([o,o.geometry,before]);
      }
    });
    if(n===pairs.length) throw Error('Missing ear surface '+name);
  }
  return ()=>{ for(const [o,after,before] of pairs) o.geometry=toggle.checked?after:before; };
}
async function start() {
  const renderer=new T.WebGLRenderer({canvas:el('canvas'), antialias:true});
  renderer.setPixelRatio(Math.min(2,devicePixelRatio));
  const loader=new GLTFLoader();
  loader.register(parser=>new VRMLoaderPlugin(parser));
  const data=Uint8Array.from(atob(el('model').textContent),c=>c.charCodeAt(0));
  el('model').remove();
  const {userData:{vrm},parser}=await loader.parseAsync(data.buffer,'');
  const compare=await comparison(vrm,parser);
  const axis=await bindAxis(vrm,parser);
  const ruby=await bindRuby(vrm,parser);
  const opening=await bindOpening(vrm,parser);
  const auricles=await bindAuricles(vrm,parser);
  const fit=bindViewFit(vrm);
  const scene=new T.Scene();
  scene.background=new T.Color(0xf2efe9);
  const sun=new T.DirectionalLight(0xfff7ed,2.1);
  sun.position.set(.45,1,1);
  scene.add(vrm.scene, sun, new T.HemisphereLight(0xfff9ff,0xced7ff,1.8));
  for (const [side,sign] of [['left',1],['right',-1]])
    vrm.humanoid.getNormalizedBoneNode(side+'UpperArm').rotation.z=-sign*1.18;
  vrm.humanoid.update();
  for (const material of vrm.materials ?? []) material.update?.(0);
  const camera=new T.OrthographicCamera(-1,1,1,-1,.01,10);
  const orbit=new OrbitControls(camera,el('canvas'));
  orbit.enablePan=false;
  orbit.minZoom=el('gearControls') ? .12 : el('deck') ? .20 : .35;
  orbit.maxZoom=el('gearControls')?6:3.5;
  orbit.minPolarAngle=.28;
  orbit.maxPolarAngle=Math.PI-.28;
  orbit.target.set(0,1.487,.042);
  const cinema=el('cinema')?bindCinema(renderer,scene,render):null;
  const gear=el('gearControls')?bindGear(vrm,parser.json):null;
  const deck=el('deck')?await bindHeadsetDeck(vrm,parser,render):null;
  const player=el('motionData')?reactionPlayer(vrm,render):null;
  const edge=el('edge')?bindEdge(vrm,scene,renderer,render):null;
  const hair=el('hair')?bindHeadsetHair(vrm,render):null;
  const lids=el('lids')?bindHeadsetLids(vrm,render):null;
  const iris=el('iris')?bindHeadsetIris(vrm,render,lids):null;
  const jaw=el('jawData')?bindJawPreview(vrm,render):null;
  const toon=bindToon(vrm,render);
  const hybrid=bindHybrid(vrm,render);
  const referenceData=edge && JSON.parse(el('art').dataset.view);
  const artCamera=edge && camera.clone();
  let reference=false,shot='hero';
  const travelling=cinema?camera.clone():null;
  function trackingCamera() {
    const seek=el('seek');
    const t=2*Math.PI*Number(seek.value)/Number(seek.max);
    const focus=orbit.target.clone();
    const push=(1-Math.cos(t))*.5;
    const yaw=Math.sin(t)*(shot==='portrait'?.105:.18);
    const offset=camera.position.clone().sub(focus);
    offset.applyAxisAngle(new T.Vector3(0,1,0),yaw);
    travelling.copy(camera);
    travelling.position.copy(focus).add(offset);
    if(shot!=='full') {
      const lift=push*(shot==='work'?.06:shot==='hero'?.052:.008);
      focus.y+=lift;
      travelling.position.y+=lift;
      travelling.zoom*=1+push*(shot==='hero'?.18:.12);
    }
    travelling.lookAt(focus);
    travelling.updateProjectionMatrix();
    travelling.updateMatrixWorld();
    return travelling;
  }
  function render(){
    let view=camera;
    if(reference) {
      const [focus,[yaw,pitch,,,scale,fx,fy,,roll],size]=referenceData;
      const [w,h,cx,cy]=reference==='hair'?[1350,1350,fx+200,fy+400]:[...size,fx,fy];
      const ratio=camera.right/camera.top,half=Math.max(h,w/ratio)*.5;
      const x=w*.5-cx,y=cy-h*.5;
      view=artCamera;
      view.left=(x-half*ratio)/scale;view.right=(x+half*ratio)/scale;
      view.top=(y+half)/scale;view.bottom=(y-half)/scale;
      view.updateProjectionMatrix();
      const target=new T.Vector3(...focus);
      view.position.setFromSphericalCoords(2,(90-pitch)*Math.PI/180,yaw*Math.PI/180).add(target);
      view.lookAt(target);view.rotateZ(-roll*Math.PI/180);
    }
    if(el('sdf')) {
      const angle=el('lamp').valueAsNumber;
      el('degrees').textContent=angle+'°';
      // Keep the original key at the default setting for pixel comparisons.
      sun.position.set(.45,1,1).applyAxisAngle(new T.Vector3(0,1,0),
        angle===24?0:T.MathUtils.degToRad(angle)-Math.atan(.45));
    } else if(el('lamp')) sun.position.x=Number(el('lamp').value)/100;
    vrm.expressionManager.resetValues();
    if(player) player.apply();
    else {
      const weight=el('intensity')?Number(el('intensity').value)/100:1;
      const name=el('face').value, slider=el('closure');
      if(slider) slider.disabled=!el('sculpt').checked || !paired.includes(name);
      const blink=slider && !slider.disabled ? Number(slider.value)/100 : 0;
      if(name) pose(vrm.expressionManager,name,weight,blink,name==='TalkWarm' ? .48 : 0);
    }
    if(cinema && !reference && el('move42').checked) view=trackingCamera();
    auricles();
    gear?.();
    deck?.pose();
    compare(view,sun);
    axis();
    ruby();
    opening();
    vrm.expressionManager.update();
    if (!player && vrm.lookAt) {
      vrm.lookAt.yaw=Number(el('gaze').value);
      vrm.lookAt.update(0);
    }
    vrm.scene.updateMatrixWorld(true);
    if(el('active').checked) fit.update(view);
    else fit.release();
    el('angle').textContent=reference?'원화 구도 · 16°':Math.round(orbit.getAzimuthalAngle()*180/Math.PI)+'°  /  '+
      Math.round(90-orbit.getPolarAngle()*180/Math.PI)+'°';
    jaw?.();
    iris?.(view,sun);
    hair?.(view,sun);
    edge?.(view);
    toon(view,sun);
    hybrid(view);
    if(cinema) cinema(view);
    else renderer.render(scene,view);
  }
  let focus='bust';
  function equipment(mode,yaw=12,pitch=3){
    if(cinema && !['hero','work','portrait','full'].includes(mode)) el('move42').checked=false;
    focus=mode;
    const presets={
      earL:[-.091,1.608,.005,.113],earR:[.091,1.608,.005,.113],
      hero:[.051,1.421,.067,.329],portrait:[.017,1.499,.058,.186],work:[.142,1.333,.057,.459],
      temple:[0,1.505,0,.15],eyes:[0,1.498,.042,.103],bust:[.058,1.337,.10,.397],hand:[.310,1.341,.277,.161],
      wheel:[.343,1.394,.253,.072],full:[0,.855,0,.925]
    };
    const [x,y,z,r]=presets[mode];
    reference=false;
    orbit.target.set(x,y,z);
    camera.position.setFromSphericalCoords(2,(90-pitch)*Math.PI/180,yaw*Math.PI/180).add(orbit.target);
    camera.zoom=.168/r;
    camera.updateProjectionMatrix();
    orbit.update();
    render();
  }
  function place(yaw,pitch,zoom){
    if(cinema) el('move42').checked=false;
    reference=false;
    if(gear) {el('isolate').checked=false;orbit.target.set(0,1.487,.042);}
    if(deck) orbit.target.z=zoom==='tail'?-.015:.042;
    if(hair) orbit.target.y=yaw===145?1.22:yaw===180?1.43:1.526;
    camera.position.setFromSphericalCoords(2,(90-pitch)*Math.PI/180,yaw*Math.PI/180).add(orbit.target);
    camera.zoom=hair?(yaw===145?.30:yaw===180?.49:.81):1;
    if(zoom==='tail') {
      orbit.target.y=camera.position.y=1.202;
      camera.zoom=.315;
    } else if(zoom) {
      orbit.target.y=camera.position.y=1.499;
      camera.zoom=zoom;
    }
    camera.updateProjectionMatrix();
    orbit.update();
    render();
  }
  function resize(){
    const w=el('canvas').clientWidth,h=el('canvas').clientHeight;
    const scale=Math.max(.168,.16*h/w);
    camera.top=scale; camera.bottom=-scale;
    camera.right=scale*w/h; camera.left=-camera.right;
    camera.updateProjectionMatrix();
    renderer.setSize(w,h,false);
    render();
  }
  if(el('closure')) {
    el('face').value='Signature';
    el('closure').oninput=render;
    place(16,4);
  } else if(gear) {
    el('gearControls').oninput=e=>{
      if(e.target.id==='isolate' && e.target.checked) {
        el('wrench').checked=true;
        equipment('hand');
      }
      if(!el('wrench').checked) {
        el('isolate').checked=false;
        if(e.target.id==='wrench') equipment('bust');
      }
      render();
    };
    for(const b of document.querySelectorAll('[data-orbit]')) b.onclick=()=>equipment(focus,Number(b.dataset.orbit),0);
    for(const b of document.querySelectorAll('[data-gear]')) b.onclick=()=>{
      if(b.dataset.gear==='wheel' || b.dataset.gear==='hand') el('wrench').checked=true;
      else el('isolate').checked=false;
      if(b.dataset.gear==='temple') equipment('temple',78,0);
      else if(b.dataset.gear==='earL') equipment('earL',-28,4);
      else if(b.dataset.gear==='earR') equipment('earR',28,4);
      else if(b.dataset.gear==='eyes') equipment('eyes',0,0);
      else equipment(b.dataset.gear);
    };
    if(cinema) {
      orbit.addEventListener('start',()=>{el('move42').checked=false;render()});
      const shots={hero:[16,4],portrait:[-17,1],work:[-35,-7],full:[12,0]};
      for(const b of document.querySelectorAll('[data-shot]')) b.onclick=()=>{
        el('isolate').checked=false;
        shot=b.dataset.shot;
        equipment(shot,...shots[shot]);
      };
      if(el('auricles')) equipment('earL',-28,4);
      else if(!el('hybrid47') && (el('templeLocks') || (!el('toon45') && (el('ruby') || el('open44'))))) equipment('eyes',0,0);
      else equipment('hero',...shots.hero);
    } else if(el('innerLocks')) equipment('temple',78,0);
    else if(el('axis')) equipment('eyes',0,0);
    else equipment('bust');
  } else if(deck) place(145,0,'tail');
  else if(el('aperture')?.dataset.anchor==='true') place(32,0);
  else if(iris) place(0,0,1.32);
  else if(el('tiltControls')) place(0,-30);
  else if(edge) place(14,0);
  else if(player && el('sculpt')) place(0,0);
  else if(player) place(10,3);
  else place(34,0);
  resize();
  new ResizeObserver(resize).observe(el('canvas'));
  orbit.addEventListener('change',()=>{reference=false;render()});
  if(edge) el('art').onclick=()=>{if(gear) el('isolate').checked=false;reference=true;render()};
  if(hair) el('artHair').onclick=()=>{reference='hair';render()};
  for(const e of document.querySelectorAll('button[data-tail]'))
    e.onclick=()=>place(Number(e.dataset.tail),0,'tail');
  if(iris) el('eyes').onclick=()=>place(0,0,1.88);
  for (const e of document.querySelectorAll('button[data-angle]'))
    e.onclick=()=>place(...e.dataset.angle.split(',').map(Number));
  for(const id of ['gaze','active','face','blend','aperture','linework']) if(el(id)) el(id).oninput=render;
  if(el('sculpt')) el('sculpt').oninput=render;
  if(el('intensity')) el('intensity').oninput=render;
  if(el('nose')) el('nose').oninput=el('lamp').oninput=render;
  if(el('sdf')) {
    el('lamp').oninput=null;
    el('shadeControls').oninput=render;
    for(const button of document.querySelectorAll('[data-key]'))
      button.onclick=()=>{el('lamp').value=button.dataset.key;render()};
    el('resetShade').onclick=()=>{
      for(const input of el('shadeControls').querySelectorAll('input')) input.value=input.defaultValue;
      el('sdf').checked=true;
      render();
    };
  }
  el('loading').remove();
  el('controls').disabled=false;
  player?.start();
}
start().catch(e=>{el('loading').textContent='WebGL · '+e.message; console.error(e)});
