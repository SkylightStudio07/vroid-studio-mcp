import * as T from 'three';

function group(name) {
  if(/_(Face|Body)_00_SKIN/.test(name)) return 0;
  if(/_HAIR|^FaceBridge_(0[1-6]|1[5-7])_/.test(name)) return 1;
  if(/_CLOTH|^FaceBridge_(21|22|24|26|27|28|29|30|34|35|46|47)_/.test(name)) return 2;
  return -1;
}

export function bindToon(vrm,render) {
  const el=id=>document.getElementById(id);
  const panel=el('toon45');
  if(!panel) return ()=>{};
  const key=new T.Vector3(),controls=new T.Vector4(),counts=[0,0,0];
  const shader=el('toonCode').textContent;
  for(const m of vrm.materials) {
    const slot=group(m.name);
    if(slot<0 || m.isOutline) continue;
    counts[slot]++;
    const previous=m.onBeforeCompile.bind(m);
    m.onBeforeCompile=(program,renderer)=>{
      previous(program,renderer);
      program.uniforms.toonKey={value:key};
      program.uniforms.toonPower={value:controls};
      const hook='gl_FragColor = vec4( col, diffuseColor.a );';
      const i=program.fragmentShader.lastIndexOf(hook);
      if(i<0) throw Error('Missing MToon output '+m.name);
      program.fragmentShader='uniform vec3 toonKey;uniform vec4 toonPower;\n'+shader+'\n'+
        program.fragmentShader.slice(0,i)+`
        if(toonPower[${slot}]>0.) {
          vec3 gain=vertexToon(normal,toonKey,${slot}.,toonPower.w);
          col*=pow(mix(vec3(1.),gain,toonPower[${slot}]),vec3(2.2));
        }
        `+program.fragmentShader.slice(i);
    };
    m.customProgramCacheKey=()=>'headset45-'+m.uuid;
  }
  if(counts.some(n=>!n)) throw Error('Missing Headset toon materials');
  const sliders=['skin45','hair45','fabric45','soft45'].map(el);
  panel.oninput=render;
  el('restore45').onclick=()=>{
    for(const f of sliders) f.value=f.defaultValue;
    el('apply45').checked=true;
    render();
  };
  return (camera,sun)=>{
    key.copy(sun.position).transformDirection(camera.matrixWorldInverse);
    const active=el('apply45').checked;
    sliders.forEach((s,i)=>{
      controls.setComponent(i,active||i===3?s.valueAsNumber/100:0);
      s.labels[0].querySelector('output').textContent=s.value+'%';
    });
  };
}
