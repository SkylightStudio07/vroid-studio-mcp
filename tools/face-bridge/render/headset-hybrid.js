import * as T from 'three';

const el=id=>document.getElementById(id);

function maps() {
  const data=Uint8Array.from(atob(el('surfaceData').textContent),c=>c.charCodeAt(0));
  let offset=0;
  const take=(width,height)=>{
    const pixels=data.subarray(offset,offset+width*height*4);
    offset+=width*height*4;
    return {width,height,data:pixels};
  };
  const textures=Array.from({length:7},(_,i)=>{
    const sky=i===6, base=take(sky?256:128,128);
    const map=new T.DataTexture(base.data,base.width,base.height);
    map.wrapS=T.RepeatWrapping;
    map.wrapT=sky?T.ClampToEdgeWrapping:T.RepeatWrapping;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.magFilter=T.LinearFilter;
    map.generateMipmaps=!sky;
    if(sky) {
      map.mipmaps=[base];
      for(let level=1;level<=8;level++) map.mipmaps.push(take(256>>level,Math.max(1,128>>level)));
    }
    map.needsUpdate=true;
    return map;
  });
  if(offset!==data.length) throw Error('Unexpected map payload');
  return textures;
}

export function bindHybrid(vrm,render) {
  const panel=el('hybrid47');
  if(!panel) return ()=>{};
  const {profiles}=JSON.parse(el('profiles47').textContent);
  const textures=maps(), key=new T.Vector3(), world=new T.Matrix3();
  const controls=profiles.map(p=>el('mix'+p.name));
  const power=profiles.map(()=>({value:0})), sky={value:0}, detail={value:0};
  const rules=profiles.map(p=>new RegExp(p.prefix)), counts=profiles.map(()=>0);
  const code=el('shader47').textContent;
  for(const m of vrm.materials) {
    const i=rules.findIndex(rx=>rx.test(m.name));
    if(i<0 || m.isOutline) continue;
    counts[i]++;
    const mask=m.name.includes('_Body_00_SKIN')?1:m.name.startsWith('FaceBridge_23_')?2:0;
    const previous=m.onBeforeCompile.bind(m);
    m.onBeforeCompile=(program,renderer)=>{
      previous(program,renderer);
      Object.assign(program.uniforms,{
        surfaceKey:{value:key},surfaceWorld:{value:world},surfacePower:power[i],
        surfaceSky:sky,surfaceDetail:detail,surfaceMap:{value:textures[i]},studioMap:{value:textures[6]}
      });
      const hook='gl_FragColor = vec4( col, diffuseColor.a );';
      const k=program.fragmentShader.lastIndexOf(hook);
      if(k<0) throw Error('Unexpected MToon output '+m.name);
      program.fragmentShader=`
        uniform mat3 surfaceWorld;
        uniform vec3 surfaceKey;
        uniform float surfacePower,surfaceSky,surfaceDetail;
        uniform sampler2D surfaceMap,studioMap;
        #define HYBRID_WORLD(v) (surfaceWorld*v)
        #define HYBRID_SKY(uv,lod) textureLod(studioMap,uv,lod).rgb
        ${code}
      `+program.fragmentShader.slice(0,k)+`
        if(surfacePower>0.) {
          vec4 tile=texture2D(surfaceMap,mapUv*${profiles[i].repeat.toFixed(1)});
          tile.rg=mix(vec2(.5),tile.rg,surfaceDetail);
          vec4 sheen=hybridLight(normal,-vViewPosition,vec3(0.,0.,1.),surfaceKey,mapUv,diffuseColor.rgb,
            tile,${i}.,surfacePower,surfaceSky,${mask}.);
          col=col*(1.-sheen.a)+sheen.rgb;
        }
      `+program.fragmentShader.slice(k);
    };
    m.customProgramCacheKey=()=>'headset47-'+m.uuid;
  }
  if(counts.some(n=>!n)) throw Error('Missing material profiles '+counts);
  panel.oninput=render;
  el('reset47').onclick=()=>{
    for(const e of panel.querySelectorAll('input')) {
      if(e.type==='checkbox') e.checked=e.defaultChecked;
      else e.value=e.defaultValue;
    }
    render();
  };
  return camera=>{
    const az=el('key47').valueAsNumber*Math.PI/180;
    key.set(Math.sin(az),.61,Math.cos(az)).transformDirection(camera.matrixWorldInverse);
    world.setFromMatrix4(camera.matrixWorld);
    sky.value=el('sky47').valueAsNumber/100;
    detail.value=el('detail47').valueAsNumber/100;
    for(const [i,c] of controls.entries())
      power[i].value=el('on47').checked?profiles[i].strength*c.valueAsNumber/100:0;
    for(const s of panel.querySelectorAll('input[type=range]'))
      s.labels[0].querySelector('output').textContent=s.value+(s.id==='key47'?'°':'%');
  };
}
